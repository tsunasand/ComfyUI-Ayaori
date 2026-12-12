import os
import json
import re
import folder_paths
import comfy.samplers
from . import preset_matching
from . import preset_sets
from . import profile_config
from ..shared import safe_paths
from . import prompt_source
from ..shared import safe_json
from . import pipe as pipe_schema
from . import paths as paths
from . import family_sources
from . import model_structure
from . import sampling_kind
from .paths import (
    get_sidecar_json_path,
    get_full_ckpt_path,
    get_model_internal_name,
)
from ..shared.text import strip_comments
from ..shared.lora import (LORA_MODE_RUNTIME, extract_loras, parse_lora_text, split_trigger_text,
                           trigger_word_units)
from .model_family import FamilyRegistryError, node_families, node_user_root, structure_of


def _sampling_status(model_cfg, clip_skip, method, zsnr, shift, flux_max_shift, flux_base_shift):
    """The status's Clip Skip part and its sampling line, by the model's kind of sampling.

    The kind and `clip_only` are what Ayaori Profile Selector read from the file (the Config's
    `model.detected.sampling`), so the run and the window show the same settings. `clip_skip` only counts
    for a text encoder that is CLIP only; an unknown kind (or none) shows everything. Returns
    `(clip part, line)`, the line being None for `other`.
    """
    found = (model_cfg.get("detected") or {}).get("sampling")
    found = found if isinstance(found, dict) else {}
    kind = found.get("kind") if found.get("kind") in sampling_kind.KINDS else "unknown"
    clip_part = f" | Clip Skip: {clip_skip}" if (found.get("clip_only") or kind == "unknown") else ""
    discrete = f"Sampling: {method} | zsnr: {zsnr}"
    flux = f"Max Shift: {flux_max_shift} | Base Shift: {flux_base_shift}"
    line = {"discrete": discrete, "flow": f"Shift: {shift}", "cascade": f"Shift: {shift}", "flux": flux,
            "other": None}.get(kind, f"{discrete} | Shift: {shift} | {flux}")
    return clip_part, line


def _pipe_detected(detected):
    """AYAORI_PIPE's `models.primary.detected`: the class and variant, and `sampling` as
    `{kind, defaults}` when the Selector read it."""
    out = {"architecture": detected.get("architecture"), "variant": detected.get("variant")}
    sampling = detected.get("sampling")
    if isinstance(sampling, dict):
        out["sampling"] = {"kind": sampling.get("kind"), "defaults": dict(sampling.get("defaults") or {})}
    return out


def _undetermined_fields(value):
    """The "Model sampling" fields named in the Selector's hidden `sampling_undetermined`
    widget, in the section's order without repeats. Spaces and names of other fields are ignored."""
    names = {part.strip() for part in str(value or "").split(",")}
    return [field for field in profile_config.MODEL_SAMPLING_FIELDS if field in names]


_DETECTED_METHODS = ("eps", "v_prediction", "lcm", "x0")


def _detected_value_ok(field, value):
    import math
    if field == "model_sampling_method":
        return value in _DETECTED_METHODS
    if field == "zsnr":
        return isinstance(value, bool)
    if field == "clip_skip":
        return isinstance(value, int) and not isinstance(value, bool)
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        # An integer too large for a float cannot be a shift either
        return False


def _detected_sampling(value):
    """The kind of sampling the Selector's load detected, kept in the hidden
    `sampling_detected` widget as JSON `{"kind", "clip_only", "defaults"}`. The run uses it and never
    detects. Empty is unknown; a value that cannot be read is None (the run stops)."""
    from .sampling_kind import KINDS
    text = str(value or "").strip()
    if not text:
        return {"kind": "unknown", "clip_only": None, "defaults": {}}
    try:
        found = json.loads(text, parse_constant=lambda name: float("nan"))
    except (ValueError, RecursionError):
        # A deeply nested value makes the parser give up with RecursionError
        return None
    if not isinstance(found, dict) or set(found) != {"kind", "clip_only", "defaults"}:
        return None
    defaults = found["defaults"]
    if (found["kind"] not in KINDS or not (found["clip_only"] is None or isinstance(found["clip_only"], bool))
            or not isinstance(defaults, dict)):
        return None
    for field, field_value in defaults.items():
        if field not in profile_config.MODEL_SAMPLING_FIELDS or not _detected_value_ok(field, field_value):
            return None
    return {"kind": found["kind"], "clip_only": found["clip_only"], "defaults": dict(defaults)}


class AyaoriControlCenter:
    @classmethod
    def INPUT_TYPES(s):
        return {
            "required": {
                # The old required ckpt_name pin is replaced by the
                # profile config, with no compatibility placeholder: the
                # Manager no longer knows how to find a profile on its own, so
                # accepting a bare name would only let it run on defaults.
                "ayaori_profile_config": ("AYAORI_PROFILE_CONFIG",),
                "display_info": ("STRING", {"multiline": True, "default": "Run to load profile info..."}),
                # positive_quality_tag, negative_quality_tag and memo used to
                # be duplicated here and merged with the profile. They now come
                # from the config only.
                # use_delimiter と delimiter は削除した。区切りは Config の prompt.delimiter。
                # ノード上の並びのため、スイッチを quality_tag_position の前に置く。
                "input_prompt_type": ("BOOLEAN", {"default": False, "label_on": "Use Server Prompt", "label_off": "Use Positive",
                                                  # 画面の表示名。入力キーと値は変えない
                                                  "display_name": "Prompt Source"}),
                "quality_tag_position": (["Prefix", "Suffix"], {"default": "Prefix"}),
                # add_quality_tag_to_prompt_pipe は削除した。section構文への
                # 移行で機能を失い、受け取るだけで使っていなかった。
                "display_status": ("STRING", {"multiline": False, "default": "Ready"}),
                "display_lora_words": ("STRING", {"multiline": True, "default": ""}),
            },
            "optional": {
                "server_prompt": ("PROMPT_DICT",),
                "positive_prompt": ("STRING", {"forceInput": True, "multiline": True}),
                "negative_prompt": ("STRING", {"forceInput": True, "multiline": True}),
                "positive_embeddings": ("STRING", {"forceInput": True}),
                "negative_embeddings": ("STRING", {"forceInput": True}),
            },
            "hidden": {
                # The PROMPT scan is gone with the basename matching it fed.
                # UNIQUE_ID stays: it is what pins the pipe_id.
                "unique_id": "UNIQUE_ID",
                # PROMPT is back, but only this node's own inputs
                # are read from it - to see which prompt inputs are connected.
                "prompt": "PROMPT",
            }
        }

    # No LORA_STACK or LoRA text output. The LoRAs of the profile and the
    # Server travel in ayaori_pipe to Ayaori LoRA Loader only. A general LoRA
    # output could be wired into an external stacker, which then adds the
    # trigger words of these LoRAs to its own, and a trigger word toggle
    # downstream passes all of them unfiltered because it does not know them.
    RETURN_TYPES = ("AYAORI_PIPE", "PROMPT_PIPE")
    RETURN_NAMES = ("ayaori_pipe", "prompt_pipe")
    FUNCTION = "manage_presets"
    CATEGORY = "Ayaori/Profile"
    OUTPUT_NODE = True

    def manage_presets(self, ayaori_profile_config, display_info,
                       input_prompt_type, quality_tag_position,
                       display_status="Ready", display_lora_words="",
                       server_prompt=None,
                       positive_prompt="", negative_prompt="",
                       positive_embeddings="", negative_embeddings="",
                       unique_id=None, prompt=None):

        # Everything profile-shaped arrives on one wire. The
        # Manager does not open the sidecar, does not fall back to
        # presets.json, and does not walk the hidden PROMPT looking for a
        # Selector whose checkpoint basename resembles its own - all three
        # could disagree with what the Selector actually holds.
        config = profile_config.validate_config(ayaori_profile_config)
        model_cfg = config["model"]
        base_preset = config["sampling"]["presets"]["base"]
        opt_preset = config["sampling"]["presets"]["options"].get("opt_1", base_preset)
        model_sampling = config["sampling"]["model"]

        ckpt_path = model_cfg["selected_path"]

        # Values come from the config and nowhere else.
        res_steps = base_preset["steps"]
        res_cfg = base_preset["cfg"]
        res_denoise = base_preset["denoise"]
        res_sampler = base_preset["sampler_name"]
        res_scheduler = base_preset["scheduler"]
        res_opt_steps = opt_preset["steps"]
        res_opt_cfg = opt_preset["cfg"]
        res_opt_denoise = opt_preset["denoise"]
        res_opt_sampler = opt_preset["sampler_name"]
        res_opt_scheduler = opt_preset["scheduler"]
        res_clip_skip = model_sampling["clip_skip"]
        res_sampling = model_sampling["method"]
        res_zsnr = model_sampling["zsnr"]
        res_shift = model_sampling["shift"]
        res_flux_max_shift = model_sampling["flux_max_shift"]
        res_flux_base_shift = model_sampling["flux_base_shift"]
        res_target_resolutions = list(config["resolutions"]["targets"])
        res_pos_tag = config["prompt"]["positive_quality_tag"]
        res_neg_tag = config["prompt"]["negative_quality_tag"]
        res_lora_text = config["loras"]["definition_text"]
        res_lora_trigger_words = config["loras"]["trigger_words"]
        # config["metadata"]["memo"] is intentionally not read here. The memo is
        # an editing note that lived on a duplicate Manager widget; with that
        # widget gone the Manager has nothing to do with it.
        status = "Loaded from AYAORI_PROFILE_CONFIG"

        # Server の構造 error と空 prompt は Server 自身がジョブを停止するため、
        # Manager へ届く server_prompt は常に正常な出力である。
        # Manager は構造 error の状態を扱わない。

        server_positive_used = False
        server_negative_used = False

        # The source follows the connections, not the switch alone.
        # Without a hidden PROMPT holding this node (a direct call), the Server
        # counts as connected when its dict is there and positive always does,
        # so the switch decides as it did before the connections were read.
        own = prompt.get(str(unique_id)) if isinstance(prompt, dict) and unique_id is not None else None
        if isinstance(own, dict):
            source = prompt_source.from_prompt_inputs(own.get("inputs"))
        else:
            source = prompt_source.decide(isinstance(server_prompt, dict), True, input_prompt_type)

        if source == prompt_source.SERVER and isinstance(server_prompt, dict):
            positive_prompt = server_prompt.get("prompt_server_all", "")
            server_positive_used = True
            # Negative は server_prompt の Negative Prompt 枠で無条件に上書き。
            # ただしフェールセーフとして、Negative 枠が空の場合は Manager の
            # negative_prompt 入力をそのまま使用する。
            server_neg = server_prompt.get("prompt_server_negative", "")
            if (server_neg or "").strip():
                negative_prompt = server_neg
                server_negative_used = True

        res_pos_tag = strip_comments(res_pos_tag)
        res_neg_tag = strip_comments(res_neg_tag)
        # Server 由来の本文へコメント除去を適用しない。
        # コメント記法は通常本文として保持する仕様であり、Runtime は既にその形で
        # 整形済みである。ここで strip_comments を通すと、Runtime が 1 行へ結合した
        # 本文が先頭の `//` 以降ごと失われる。Server を経由しない Manager 独立入力
        # については v1 の挙動を変更しない。
        if not server_positive_used:
            positive_prompt = strip_comments(positive_prompt)
        if not server_negative_used:
            negative_prompt = strip_comments(negative_prompt)

        sep = profile_config.prompt_delimiter(config)

        # LoRA blocks written in this node's own positive input work like those
        # in the Server's prompt: they leave the text and go on the LoRA stack
        # for the Ayaori LoRA Loader. Left in the text they would reach the
        # text encoder as words, apply nothing, and still read as applied LoRAs
        # in the saved parameters. Only the prompt actually used gives LoRAs:
        # with the Server as the source this input is not used.
        positive_lora_stack = []
        if not server_positive_used and isinstance(positive_prompt, str) and positive_prompt:
            try:
                available_loras = folder_paths.get_filename_list("loras")
            except Exception:
                available_loras = []
            extraction = extract_loras(positive_prompt, sep, available_loras, mode=LORA_MODE_RUNTIME)
            # A text without any block is kept exactly as written.
            if extraction.entries or extraction.invalid_count:
                positive_prompt = extraction.text
                positive_lora_stack = list(extraction.stack)

        # The value this run received, before it is rebuilt below. The browser
        # writes the rebuilt words back only while its widget still holds this
        # value, so a result of a job queued earlier does not undo a change the
        # user made after queueing it.
        received_lora_words = display_lora_words if isinstance(display_lora_words, str) else ""

        # LoRA Words は実行のたびに作り直す。表示に出るのは今の profile の語だけ。
        # 外の LoRA の語は受けない（外の Loader の語は Ayaori の外で prompt に足す）。
        # 前の profile の語や古い保存値のように、profile に無い語は外れる。
        # ON/OFF は実行前の表示の '!' から取るので、出ている間は保たれる。
        # 語は重みを外した形で見分ける（"(語:0.80)" と画面の "語" を同じ語に
        # する）。表示は重みを外した語、プロンプトへは届いた形のまま入れる。
        # 同じ語が状態違いで2回ある保存値（以前の版の "(w:0.80), !w" など）は、
        # どこかに '!' があればOFF。画面も同じ規則で読む。
        disabled_before = set()
        for part in split_trigger_text(display_lora_words):
            if part.startswith("!"):
                disabled_before.update(word for word, _form in trigger_word_units(part[1:].strip()))
        units = []
        for part in split_trigger_text(res_lora_trigger_words):
            units.extend(trigger_word_units(part))
        shown = {}
        for word, form in units:
            # 線と profile の両方にある語は1回だけ。先に来た（線の）形を使う
            if word not in shown:
                shown[word] = form
        trigger_word_list = [form for word, form in shown.items() if word not in disabled_before]
        lora_words = ", ".join(trigger_word_list)
        pipe_trigger_words = list(trigger_word_list)
        display_lora_words = ", ".join(f"!{w}" if w in disabled_before else w for w in shown)

        # Build LoRA Stack from profile's lora_text
        profile_lora_stack, profile_lora_names = parse_lora_text(res_lora_text)

        # Merge the profile's LoRAs with the Server's: profile first, Server
        # appended. The profile's LoRAs belong to the model and are in the
        # stack every run (Ayaori LoRA Loader applies them); the Server's follow the prompt and change with it, so the
        # Manager's own come first. No de-duplication.
        # The Server's LoRAs are used only while the prompt comes from the
        # Server: when this node uses its own positive input, LoRAs written in
        # the Server's prompt would otherwise take effect without that prompt.
        # The LoRAs of this node's own positive input follow the profile's in
        # the same way (they are used only when the Server's are not).
        merged_lora_stack = list(profile_lora_stack) + positive_lora_stack
        server_lora_stack = server_prompt.get("lora_stack") if isinstance(server_prompt, dict) else None
        server_lora_count = len(server_lora_stack) if isinstance(server_lora_stack, list) else 0
        server_lora_cut = server_lora_count > 0 and not server_positive_used
        if server_positive_used and server_lora_count:
            merged_lora_stack.extend(tuple(entry) for entry in server_lora_stack)

        # Prompt combining system with LoRA Trigger Words support
        def combine_prompt_system(prompt_text, lora_w, tag, emb, position, sep_char):
            p = (prompt_text or "").strip()
            l = (lora_w or "").strip()
            t = (tag or "").strip()
            e = (emb or "").strip()

            # quality_tag + embedding (tag_emb)
            tag_emb_parts = []
            if t:
                tag_emb_parts.append(t)
            if e:
                tag_emb_parts.append(e)
            tag_emb = sep_char.join(tag_emb_parts)

            # trigger_words are inserted at the head of the prompt (after quality_tag if Prefix)
            # Prefix: [quality_tag+emb] [lora_words] [prompt]
            # Suffix: [lora_words] [prompt] [quality_tag+emb]
            final_parts = []
            if position == "Prefix":
                if tag_emb:
                    final_parts.append(tag_emb)
                if l:
                    final_parts.append(l)
                if p:
                    final_parts.append(p)
            else:  # Suffix
                if l:
                    final_parts.append(l)
                if p:
                    final_parts.append(p)
                if tag_emb:
                    final_parts.append(tag_emb)

            return sep_char.join(final_parts)

        def clean_delimiters(text, sep_char):
            if not text: return ""
            text = text.strip()
            text = re.sub(r'\n+', '\n', text)
            stripped_sep = sep_char.strip()
            if stripped_sep:
                pattern = rf"(?:\s*{re.escape(stripped_sep)}\s*){{2,}}"
                text = re.sub(pattern, sep_char, text)
                text = text.strip()
                if text.startswith(stripped_sep): text = text[len(stripped_sep):].strip()
                if text.endswith(stripped_sep): text = text[:-len(stripped_sep)].strip()
            return text

        # Combine main positive / negative
        base_pos = combine_prompt_system(positive_prompt, lora_words, res_pos_tag, positive_embeddings, quality_tag_position, sep)
        base_neg = combine_prompt_system(negative_prompt, "", res_neg_tag, negative_embeddings, quality_tag_position, sep)
        context_pos = combine_prompt_system("", "", res_pos_tag, positive_embeddings, quality_tag_position, sep)
        context_neg = combine_prompt_system("", "", res_neg_tag, negative_embeddings, quality_tag_position, sep)

        final_pos = clean_delimiters(base_pos, sep)
        final_neg = clean_delimiters(base_neg, sep)
        final_context_pos = clean_delimiters(context_pos, sep)
        final_context_neg = clean_delimiters(context_neg, sep)

        ckpt_name_out = os.path.basename(ckpt_path) if ckpt_path else ""

        # Two flat `pipe` / `opt_pipe` dicts stood here. Nothing read them -
        # the node returns ayaori_pipe, prompt_pipe and the LoRA stack - and
        # they carried the AYAORI_PIPE-side context_positive / context_negative
        # this Stage abolishes, so they are removed rather than left behind for
        # a grep to find.

        res_label = "Passed to AyaoriSizeSelector"
        lora_info = ""
        if merged_lora_stack:
            lora_lines = []
            for l in merged_lora_stack:
                name = os.path.splitext(os.path.basename(l[0]))[0]
                lora_lines.append(f"  {name} ({l[1]}/{l[2]})")
            lora_info = f"\nLoRA ({len(merged_lora_stack)}):\n" + "\n".join(lora_lines)
        if server_lora_cut:
            # The Server's LoRAs are not used while the prompt is not the Server's.
            lora_info += f"\nServer LoRA: cut ({server_lora_count})"
        # Only the settings this kind of model uses are shown.
        clip_part, sampling_line = _sampling_status(model_cfg, res_clip_skip, res_sampling, res_zsnr, res_shift,
                                                    res_flux_max_shift, res_flux_base_shift)
        info_text = f"Steps: {res_steps} | CFG: {res_cfg} | Denoise: {res_denoise}\n" \
                    f"Sampler: {res_sampler} | Scheduler: {res_scheduler}{clip_part}\n" \
                    f"Opt Steps: {res_opt_steps} | Opt CFG: {res_opt_cfg} | Opt Denoise: {res_opt_denoise}\n" \
                    f"Opt Sampler: {res_opt_sampler} | Opt Scheduler: {res_opt_scheduler}\n" \
                    + (f"{sampling_line}\n" if sampling_line is not None else "") + \
                    f"Resolution: {res_label}{lora_info}"

        # What the browser writes back into this node after the run. It goes
        # in the node's ui output rather than a server event: when the run hits
        # the cache this node does not execute, but ComfyUI still sends the
        # cached ui output to the browser, so the widgets are corrected either
        # way. No node id is included, because a cached result may have been
        # produced by another node with the same inputs; the browser writes to
        # the node that received it.
        profile_update = {
            "display_info": info_text,
            "display_status": status,
            # Four keys are gone. The quality tags and
            # the memo had duplicate widgets to sync into and no longer do;
            # target_resolutions fed every Ayaori Size Selector on the
            # canvas, which made running the Manager a precondition for
            # updating a dropdown. The Selector supplies that directly now.
            "display_lora_words": display_lora_words,
            "display_lora_words_input": received_lora_words,
            # Only the code. The status line is the browser's,
            # kept apart from display_status.
            "prompt_source": source,
        }

        # The pipe is namespaced and the Manager is its only
        # producer. The old flat fields are gone rather than kept as a
        # fallback: profile_pipe_data, empty_latent, the AYAORI_PIPE-side
        # context prompts, upscale_factor and _external_cargo. No seed is
        # stored - it can change downstream, so a copy here would only ever be
        # a stale one.
        ayaori_pipe = pipe_schema.new_pipe(
            unique_id if unique_id is not None else "manager",
            profile={
                "resolutions": {"targets": list(res_target_resolutions)},
            },
            models={
                "primary": {
                    "selected_path": ckpt_path,
                    "display_name": ckpt_name_out,
                    "architecture": model_cfg["architecture"],
                    "model_family": model_cfg["model_family"],
                    "variant": model_cfg["variant"],
                    "capabilities": dict(model_cfg["capabilities"]),
                    # What the Selector read from the header, and the kind of
                    # sampling it read (carried as the Manager saw it)
                    "detected": _pipe_detected(model_cfg.get("detected") or {}),
                },
            },
            sampling={
                "presets": {
                    "base": dict(base_preset),
                    "options": {"opt_1": dict(opt_preset)},
                },
                "model": {
                    "method": res_sampling,
                    "clip_skip": res_clip_skip,
                    "zsnr": res_zsnr,
                    "shift": res_shift,
                    "flux_max_shift": res_flux_max_shift,
                    "flux_base_shift": res_flux_base_shift,
                },
            },
            manager_prompt={
                "positive": final_pos,
                "negative": final_neg,
            },
            loras={
                "stack": [list(entry) for entry in merged_lora_stack],
                "trigger_words": pipe_trigger_words,
                # Reserved for the future selection nodes. Nothing
                # implements a selection over it yet.
                "entries": [],
            },
        )


        # prompt_pipeの構築
        # セクション構文対応: server_prompt の canonical section 構成と delimiter を
        # prompt_pipe へ載せ、AyaoriPromptExtractor が section を抽出する源泉とする。
        # 旧 prompt_server_1〜15 の個別スロット・combine_prompt はセクション方式移行で廃止。
        prompt_pipe = {}
        sp = server_prompt if isinstance(server_prompt, dict) else {}
        prompt_pipe["server_sections"] = sp.get("sections", {})
        prompt_pipe["server_delimiter"] = sp.get("delimiter", sep)
        prompt_pipe["positive"] = final_pos
        prompt_pipe["negative"] = final_neg
        prompt_pipe["context_positive"] = final_context_pos
        prompt_pipe["context_negative"] = final_context_neg
        prompt_pipe["LoRA_trigger_words"] = lora_words
        # Extractor が context_positive (Tags+Emb) を section 本文へ結合する位置。
        # Manager が positive を組み立てたときと同じ Prefix / Suffix に揃える。
        prompt_pipe["quality_tag_position"] = quality_tag_position

        return {"ui": {"text": [status], "ayaori_profile_update": [profile_update]},
                "result": (ayaori_pipe, prompt_pipe)}

class AyaoriProfileSelector:
    @classmethod
    def INPUT_TYPES(s):
        samplers = comfy.samplers.KSampler.SAMPLERS
        schedulers = comfy.samplers.KSampler.SCHEDULERS
        
        combined_list = paths.selector_model_names()

        def with_none(category):
            try:
                files = list(folder_paths.get_filename_list(category))
            except Exception:  # noqa: BLE001 - an unknown category lists nothing
                files = []
            # get_filename_list does not know .gguf either. Add the .gguf files under
            # the category's registered roots, searched with ComfyUI's own recursive_search (links followed,
            # .git skipped), so the names and their range match the gguf custom nodes' lists, which are built
            # by get_filename_list. Their own registration (clip_gguf, vae_gguf) is not used. The ckpt_name
            # list above keeps its walk: Ayaori reads the model file and checks it inside a registered root.
            try:
                roots = list(folder_paths.get_folder_paths(category))
            except Exception:  # noqa: BLE001 - an unknown category has no roots
                roots = []
            names = set(files)
            for root in roots:
                found, _dirs = folder_paths.recursive_search(root, excluded_dir_names=[".git"])
                names.update(name for name in found if name.lower().endswith(".gguf"))
            return [profile_config.NONE_CHOICE] + sorted(names)

        text_encoders = with_none("text_encoders")
        vaes = with_none("vae")

        return {
            "required": {
                "ckpt_name": (combined_list, ),
                "clip_skip": ("INT", {"default": -2, "min": -24, "max": 0, "step": 1}),
                "steps": ("INT", {"default": 20, "min": 1, "max": 10000}),
                "cfg": ("FLOAT", {"default": 7.0, "min": 0.0, "max": 100.0, "step": 0.1, "round": 0.01}),
                "denoise": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 1.0, "step": 0.01, "round": 0.01}),
                "sampler_name": (samplers, {"default": "euler"}),
                "scheduler": (schedulers, {"default": "normal"}),
                "opt_steps": ("INT", {"default": 20, "min": 1, "max": 10000}),
                "opt_cfg": ("FLOAT", {"default": 7.0, "min": 0.0, "max": 100.0, "step": 0.1, "round": 0.01}),
                "opt_denoise": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 1.0, "step": 0.01, "round": 0.01}),
                "opt_sampler_name": (samplers, {"default": "euler"}),
                "opt_scheduler": (schedulers, {"default": "normal"}),
                "model_sampling_method": (["eps", "v_prediction", "lcm", "x0"], {"default": "eps"}),
                "zsnr": ("BOOLEAN", {"default": False, "label_on": "True", "label_off": "False"}),
                # One shift where sd3_shift was; aura_shift and model_type_override are gone.
                "shift": ("FLOAT", {"default": 3.0, "min": 0.0, "max": 100.0, "step": 0.01}),
                "flux_max_shift": ("FLOAT", {"default": 1.15, "min": 0.0, "max": 100.0, "step":0.01}),
                "flux_base_shift": ("FLOAT", {"default": 0.5, "min": 0.0, "max": 100.0, "step":0.01}),
                "target_resolutions": ("STRING", {"multiline": True, "default": "1024x1024"}),
                "positive_quality_tag": ("STRING", {"multiline": True, "default": ""}),
                "negative_quality_tag": ("STRING", {"multiline": True, "default": ""}),
                "lora_text": ("STRING", {"multiline": True, "default": ""}),
                "lora_trigger_words": ("STRING", {"multiline": True, "default": ""}),
                "memo": ("STRING", {"multiline": True, "default": ""}),
                # The classification the profile declares.
                # Plain STRING rather than a combo: an architecture or family
                # this project has not met yet has to be typeable, and the
                # structural validator deliberately does not hold an enum.
                # Appended at the end of the list so an existing workflow's
                # widgets_values keep their positions.
                # `architecture` is no
                # longer declared. It follows from the family, so its widget is
                # gone; workflows are rebuilt for this change.
                "model_family": ("STRING", {"default": "unknown"}),
                # `variant` is detected, never declared, so its
                # widget is gone; the prompt delimiter is the profile's and takes its place.
                "delimiter": ("STRING", {"default": profile_config.DEFAULT_DELIMITER}),
                "capabilities": ("STRING", {"multiline": True, "default": "{}"}),
                # How the model loads,
                # for the future Universal Loader. Appended at the end, like the
                # classification above. The file lists are combos so that a
                # profile naming a file this machine lacks stops at queue time
                # instead of running on with a stale value. `None` means the
                # model's own text encoder / VAE.
                "load_type": (list(profile_config.LOAD_TYPES),
                              {"default": profile_config.SELECTOR_DEFAULTS["load_type"]}),
                "weight_dtype": (list(profile_config.WEIGHT_DTYPES),
                                 {"default": profile_config.SELECTOR_DEFAULTS["weight_dtype"]}),
                **{slot: (text_encoders, {"default": profile_config.NONE_CHOICE})
                   for slot in profile_config.TEXT_ENCODER_SLOTS},
                "text_encoder_type": (profile_config.text_encoder_type_choices(),
                                      {"default": profile_config.NONE_CHOICE}),
                "vae_name": (vaes, {"default": profile_config.NONE_CHOICE}),
                # The preset set searched when the model has no profile. A plain
                # STRING widget, chosen from the list in the Selector window.
                "preset_set": ("STRING", {"default": preset_sets.DEFAULT_SET}),
            },
            # The "Model sampling" fields a load could not determine, comma-separated. The
            # window writes it and the browser hides it; it is saved with the workflow, not in a profile.
            "optional": {
                "sampling_undetermined": ("STRING", {"default": ""}),
                # The kind of sampling the load detected, as JSON. The browser writes
                # it at a load and hides it; the run uses it instead of detecting.
                "sampling_detected": ("STRING", {"default": ""}),
            },
        }

    RETURN_TYPES = ("*", "AYAORI_PROFILE_CONFIG")
    RETURN_NAMES = ("ckpt_path", "ayaori_profile_config")
    FUNCTION = "dummy_function"
    CATEGORY = "Ayaori/Profile"
    OUTPUT_NODE = True

    @staticmethod
    def _read_stored_profile(ckpt_name, preset_set=preset_sets.DEFAULT_SET):
        """Sidecar first, then the named preset set. Returns `(data, source)`.

        This read is on the Selector, not the Manager: the Selector is the
        node that owns the profile. The shared matcher stays on
        the path: one invalid pattern costs only itself, and the node and the
        HTTP route agree about what matched.

        A set problem (unknown set, missing `default`, unreadable set) is
        reported in the status and does not stop the run - the run uses the
        widget values, not the stored preset.

        Also returns which kind of document it was (`profile`,
        `preset` or None), so the run can resolve the family the same way the
        load route does.
        """
        if not ckpt_name:
            return None, "no model selected", None

        sidecar = get_sidecar_json_path(ckpt_name)
        if sidecar and os.path.exists(sidecar):
            try:
                with open(sidecar, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
            except Exception:
                return None, "sidecar unreadable", None
            if not isinstance(data, dict):
                return None, "sidecar unreadable", None
            return data, os.path.basename(sidecar), "profile"

        directory = paths.PRESET_SETS_DIR
        # A node run only reads. The store is created by the first request
        # from the browser (placing the node loads its profile), never here.
        if not os.path.isdir(directory):
            return None, "no stored profile", None
        try:
            name = preset_sets.require_set_name(preset_set)
            preset_sets.ensure_store(directory)
            presets = preset_sets.read_set(directory, name)
        except preset_sets.PresetSetError as exc:
            return None, f"preset set problem: {exc.kind}", None
        except safe_json.JsonStoreError as exc:
            return None, f"preset set unreadable: {exc.kind}", None
        # The same match as the load route - the file name and
        # the model's internal name - so the run resolves the same preset.
        internal_name = get_model_internal_name(get_full_ckpt_path(ckpt_name))
        result = preset_matching.match_presets(presets, [ckpt_name, internal_name])
        if result.skipped:
            print(f"[AyaoriProfileSelector] {result.skipped} preset "
                  f"pattern(s) skipped as invalid", flush=True)
        if result.found:
            return result.data, f"preset {name}/{result.pattern}", "preset"
        return None, "no stored profile", None

    @staticmethod
    def _structure_problems(values, detected, entries):
        """The widget family against the header: the family's registered
        structure (a ComfyUI class name) is compared; the variant is not checked any more."""
        family = profile_config.normalize_classification(values.get("model_family"))
        structure = family_sources.check(family, detected, entries)
        problems = []
        if structure == "mismatch":
            problems.append(
                f"structure_mismatch: model_family {family} expects the "
                f"{structure_of(entries, family)} structure, but the model is "
                f"{detected.get('architecture')}; set model_family to the model's family "
                f"or choose the model the profile is for")
        return problems, structure

    @staticmethod
    def _family_info(widget_family, resolution, structure):
        """The info panel's family part."""
        label = family_sources.SOURCE_LABELS[resolution.source]
        if widget_family == resolution.family:
            family_part = f"family {widget_family} ({label})"
        else:
            family_part = (f"family {widget_family} (edited; stored: "
                           f"{resolution.family} from {label})")
        return f"{family_part} | structure: {structure}"

    def dummy_function(self, **kwargs):
        # The Selector owns the profile. It reads what is stored so
        # a legacy document is normalised through the migration adapter and so
        # the status can say where the profile came from - the adapter drops
        # upscale_factor, folds the flat opt_* fields into opt_1 and refuses to
        # guess a classification, and it never writes the file back.
        #
        # The emitted config is still built from the current widget values, and
        # they win over anything stored: an unsaved edit is what the person is
        # looking at, so it is what runs.
        ckpt_name = kwargs.get("ckpt_name", "")
        # A field the load could not determine stops the run until its value is
        # changed in the window or the profile is saved.
        marked = _undetermined_fields(kwargs.get("sampling_undetermined", ""))
        if marked:
            from ..shared import messages as messages
            language = messages.current_language()
            joiner = ", " if language not in messages.LANGUAGES or language == "en" else "、"
            raise RuntimeError(messages.text("selector_sampling_undetermined", language,
                                                 fields=joiner.join(marked)))
        # The kind of sampling is the load's; the run never detects it.
        detected_sampling = _detected_sampling(kwargs.get("sampling_detected", ""))
        if detected_sampling is None:
            from ..shared import messages as messages
            raise RuntimeError(messages.text("selector_sampling_detected_invalid",
                                                 messages.current_language()))
        # What the header shows, checked against the
        # widget family and variant - the values this run actually uses.
        full_path = get_full_ckpt_path(ckpt_name) if ckpt_name else None
        # The family registry and the variants are read, never written, by a run.
        try:
            entries = node_families()
        except FamilyRegistryError as exc:
            raise RuntimeError(f"Ayaori Profile Selector: {exc.message} ({exc.kind})") from exc
        variant_root = node_user_root()
        load_type = kwargs.get("load_type", profile_config.SELECTOR_DEFAULTS["load_type"])
        detected, _variant_source = family_sources.detection(full_path, load_type, variant_root)
        # The kind of sampling for the Config and the pipe is the load's; the
        # structure above is still detected in the widget's load type, without building the model.
        detected["sampling"] = detected_sampling
        structure_problems, structure = self._structure_problems(kwargs, detected, entries)
        # A checkpoint whose file lacks a VAE or a text encoder
        # stops in the same stop, unless the missing part is chosen here.
        parts_missing = None
        if full_path:
            parts_missing = profile_config.checkpoint_parts_missing(kwargs, model_structure.parts(full_path, load_type))
        if parts_missing:
            structure_problems = [f"{profile_config.CHECKPOINT_PARTS_MISSING}: {parts_missing}"] + structure_problems
        # Load settings that cannot work stop here, with every
        # problem and its fix in one message, before anything goes downstream.
        # The structure problems are reported in the same stop.
        profile_config.check_load_settings(kwargs, structure_problems)
        stored, source, kind = self._read_stored_profile(
            ckpt_name, kwargs.get("preset_set", preset_sets.DEFAULT_SET))
        # Where the stored family comes from, resolved
        # the same way the load route does, for the info panel.
        resolution = family_sources.resolve(
            full_path,
            profile=stored if kind == "profile" else None,
            preset=stored if kind == "preset" else None,
            entries=entries, load_type=load_type, variant_root=variant_root)
        family_info = self._family_info(
            profile_config.normalize_classification(kwargs.get("model_family")),
            resolution, structure)
        if stored is not None:
            legacy = dict(stored)
            try:
                profile_config.config_from_legacy_profile(
                    legacy, selected_path=ckpt_name)
            except profile_config.ProfileConfigError as exc:
                source = f"{source} (not usable: {exc.kind})"

        config = profile_config.build_config(kwargs, selected_path=ckpt_name, detected=detected, entries=entries)
        return {
            "ui": {"text": [f"Profile Selector | stored: {source} | {family_info}"]},
            "result": (ckpt_name, config),
        }

# presetの編集はAyaori Profile Selectorのウインドウの「プリセット」tabで行う。

def _stop_structural(kind, source):
    """構造エラーの形（block_report と同じ4行）で止める。widget の [plain]: と prompt_input の [plain]: に使う。"""
    _stop_server_run("ERROR: Server prompt output was blocked due to structural errors.\n"
                     f"{kind}: {source}\n"
                     "Server positive: empty\nServer negative: empty\nServer LoRA stack: empty")


def _stop_server_run(message):
    """Server の実行を停止する。console へ出したうえで、同じ文面の例外を発生させる
    (RuntimeError)。ComfyUI で止まるのはその
    ジョブだけで、キューの後続は実行される。"""
    print(message, flush=True)
    raise RuntimeError(message)


def _server_model_family(widget_value, ayaori_profile_config):
    """The family this Server run uses. Stops the run for a malformed Config or
    an unregistered family, naming the value and where to fix it."""
    from .model_family import UnsupportedModelFamily, effective_model_family, unsupported_message
    try:
        family, _model = effective_model_family(widget_value, ayaori_profile_config)
    except FamilyRegistryError as exc:
        _stop_server_run(f"Ayaori Prompt Server: {exc.message} ({exc.kind})")
    except profile_config.ProfileConfigError as exc:
        _stop_server_run(f"ERROR: invalid AYAORI_PROFILE_CONFIG ({exc}).\n"
                         "Connect the ayaori_profile_config output of Ayaori Profile Selector.")
    except UnsupportedModelFamily as exc:
        # The dictionary sentence in the executing user's language, naming the
        # model when the value came from the Selector, and the registered families
        _stop_server_run(unsupported_message(exc, "Ayaori Prompt Server"))
    return family


def _random_scope_label(mode, layers):
    """Random Prompt が探した範囲の表示。`All Folders`、または `Folder layer N: a/b`。"""
    if mode == "All Folders" or not layers:
        return mode
    depth = {"Folder layer 1": 1, "Folder layer 2": 2, "Folder layer 3": 3}.get(mode, 0)
    path = "/".join(part for part in list(layers)[:depth] if part)
    return f"{mode}: {path}"


def _format_status_warnings(server_warnings, runtime_warnings):
    """Server の状態表示の警告部分。

    Server 独自の警告 (値を埋め込んだ文字列) は元の形のまま先頭に並べる。
    Runtime の警告 ((種類, 値) の組) は種類ごとにまとめ、値を持つものは
    `種類: 値1, 値2` とする (未知 section 名を表示する)。
    値は出現順に重複を除き、値を持たない種類は種類名だけを出す。
    """
    parts = list(server_warnings)
    grouped = {}
    for kind, value in runtime_warnings:
        values = grouped.setdefault(kind, [])
        if value is not None and str(value) not in values:
            values.append(str(value))
    for kind, values in grouped.items():
        parts.append(f"{kind}: {', '.join(values)}" if values else kind)
    return " | ".join(parts)


def _server_prompt_input(prompt, unique_id, prompt_input, ayaori_list_text):
    """The text the Server merges over its own prompt: ayaori_list_text when it
    is connected, otherwise prompt_input.

    Stops when both are connected (which one to use is not guessed), and when
    list_text of an Ayaori List Extractor is wired straight into prompt_input:
    that output has its <lora:...> blocks removed, so the List's LoRAs would
    be left out without a word. Only a direct link is looked at; a node in
    between is not followed."""
    from ..shared import messages as messages
    own = prompt.get(str(unique_id)) if isinstance(prompt, dict) and unique_id is not None else None
    inputs = (own.get("inputs") or {}) if isinstance(own, dict) else {}
    list_connected = "ayaori_list_text" in inputs
    text_link = inputs.get("prompt_input")
    if list_connected and "prompt_input" in inputs:
        _stop_server_run(messages.text("server_list_and_prompt_input", messages.current_language()))
    if isinstance(text_link, list) and len(text_link) == 2 and text_link[1] == 0:
        source = prompt.get(str(text_link[0]))
        if isinstance(source, dict) and source.get("class_type") == "AyaoriListExtractor":
            _stop_server_run(messages.text("server_list_text_into_prompt_input", messages.current_language(),
                                           node=str(text_link[0])))
    if list_connected or ayaori_list_text is not None:
        return ayaori_list_text if isinstance(ayaori_list_text, str) else ""
    return prompt_input


class AyaoriPromptServer:
    @classmethod
    def INPUT_TYPES(s):
        # Imported in the method, the same way process() imports it.
        from . import random_prompt as _random_prompt
        return {
            "required": {
                # model_family は family の登録 (core/model_family.py) の名前を、ウインドウの選択欄で選ぶ
                # 単行 STRING の隠し widget (登録に無い値は実行で案内付きで止める)。
                # delimiter は隠し widget として残すが表示も編集もせず、実行では読まない
                # (区切りは profile の値。use_delimiter toggle も互換 placeholder も持たない)。
                "model_family": ("STRING", {"default": "illustrious"}),
                # 保存 prompt の利用範囲を人間が指定する metadata。内容からの自動判定はしない。
                "content_rating": (["sfw", "nsfw"], {"default": "sfw"}),
                "delimiter": ("STRING", {"default": profile_config.DEFAULT_DELIMITER}),
                "folder_layer_1": ("STRING", {"default": "default"}),
                "folder_layer_2": ("STRING", {"default": ""}),
                "folder_layer_3": ("STRING", {"default": ""}),
                "prompt_name": ("STRING", {"default": ""}),
                "sample_image": ("STRING", {"default": ""}),
                "display_status": ("STRING", {"multiline": False, "default": "Ready"}),
                "Random_Prompt": (["Off", "All Folders", "Folder layer 1", "Folder layer 2", "Folder layer 3"], {"default": "Off"}),
                # Narrows the Random candidates by the rating each prompt was saved with. It sits on the node
                # beside Random_Prompt so it can be switched without opening the window; `Content rating` stays
                # the rating recorded at save time and is not read for Random.
                "Random_Prompt_rating": (_random_prompt.RATING_CHOICES, {"default": _random_prompt.RATING_ALL}),
                "seed": ("INT", {"default": 0, "min": 0, "max": 0xffffffffffffffff, "control_after_generate": True}),
            },
            "optional": {
                # 線をつなぐ入力の順は ayaori_profile_config → prompt_input（ノードのピンの並び）。
                # 上に置く Ayaori Profile Selector に合わせ、線が交差しないようにした。widget の並びは変えない。
                # LoRA stack の入力は持たない。外の LoRA（Ayaori List Extractor の lora_stack を含む）は
                # Ayaori LoRA Loader で受ける。ここで受けて下流へ渡すと、Server の出力を外の LoRA stacker へ
                # つなぐ組み方が生まれ、stacker がこの LoRA の trigger word まで出して全部プロンプトに入るため
                # Selector の Config。接続中はその model.model_family が model_family widget に
                # 優先する（Manager より前で枝分かれする経路。Manager／AYAORI_PIPE を経由しない）
                "ayaori_profile_config": ("AYAORI_PROFILE_CONFIG",),
                # prompt_text はセクション構文 `[名前]:` 対応の単一 Positive 入力枠。
                # prompt_input は外部ノード (AyaoriListExtractor 等) からの追加テキストで、
                # prompt_text より先頭側に挿入される (マージ用途)。negative_prompt は Negative 専用枠。
                "prompt_input": ("STRING", {"forceInput": True}),
                # The text of Ayaori List Extractor with its <lora:...> blocks
                # kept. Used like prompt_input (same merge rules); its LoRAs go
                # into server_prompt with the text, so that a replaced section
                # takes its LoRAs with it. Only that output connects here.
                "ayaori_list_text": ("AYAORI_LIST_TEXT",),
                "prompt_text": ("STRING", {"multiline": True, "default": ""}),
                "negative_prompt": ("STRING", {"multiline": True, "default": ""}),
                "memo": ("STRING", {"multiline": True, "default": ""}),
            },
            "hidden": {
                "prompt": "PROMPT",
                "unique_id": "UNIQUE_ID"
            }
        }

    # The LoRAs written in the prompt travel inside server_prompt
    # (`lora_stack`), not on a LORA_STACK output, so they cannot be wired into
    # an external LoRA stacker.
    RETURN_TYPES = ("PROMPT_DICT",)
    RETURN_NAMES = ("server_prompt",)
    FUNCTION = "process"
    CATEGORY = "Ayaori/Prompt"
    OUTPUT_NODE = True

    def process(self, model_family, content_rating, delimiter, folder_layer_1, folder_layer_2, folder_layer_3, prompt_name, sample_image, display_status, Random_Prompt="Off", Random_Prompt_rating="All", seed=0, memo="", prompt_input="", prompt_text="", negative_prompt="", ayaori_profile_config=None, ayaori_list_text=None, prompt=None, unique_id=None, **kwargs):
        from . import random_prompt as _random_prompt
        from .runtime import block_report, build_runtime
        from .server_paths import PathValidationError, validate_folder_layers
        from .server_sections import build_positive_text, find_human_section_errors
        from ..shared import messages as messages
        from .server_store import PromptStore
        from ..shared.user_scope import get_user_root, resolve_node_execution_user

        # Ayaori Prompt Server は workflow に1つだけ置く。
        # 1つの Server の停止が別系統まで巻き込むのを
        # 防ぐため、Random Prompt の user data 読込などより前に数えて止める。
        # Bypass / Mute のノードは ComfyUI が hidden PROMPT から除くので数えない。
        # hidden PROMPT が渡らない呼出しでは数えられないため確認を飛ばす。
        if isinstance(prompt, dict):
            server_ids = sorted(str(node_id) for node_id, node_info in prompt.items()
                                if isinstance(node_info, dict)
                                and node_info.get("class_type") == "AyaoriPromptServer")
            if len(server_ids) > 1:
                _stop_server_run("ERROR: Only one Ayaori Prompt Server is allowed per workflow "
                                 f"(found: {', '.join(server_ids)}).")

        prompt_input = _server_prompt_input(prompt, unique_id, prompt_input, ayaori_list_text)

        # 実効の model_family。接続された Config が widget に優先する。未登録の family は
        # (Config、widget のどちらから来ても) prompt を組む前に止める。推測や fallback はしない
        model_family = _server_model_family(model_family, ayaori_profile_config)

        server_prompt = {}
        # delimiter widget の入力値は使わない。promptの区切りは Selector の profile の値
        # (Config の prompt.delimiter。Config が無ければ ", ")。family からは導かない。
        sep = profile_config.prompt_delimiter(ayaori_profile_config)
        runtime_warnings = []

        random_active = Random_Prompt != "Off"
        random_selection = None
        random_replaced = False   # prompt_text を Random の保存済み prompt に置き換えた回
        random_widget_empty = not (prompt_text or "").strip()
        invalid_folder_layer = None
        layers = None
        if random_active:
            # user data へ触れる前に検証済み user scope を確定する。
            # multi-user 実行では scope を取得できないため blocking error とする。
            user_root = get_user_root(resolve_node_execution_user())
            store = PromptStore(user_root)
            try:
                layers = validate_folder_layers(folder_layer_1, folder_layer_2, folder_layer_3)
            except PathValidationError as exc:
                # 不正な folder layer は安全そうな別名へ sanitize せず、候補探索を行わない。
                layers = None
                invalid_folder_layer = exc.value
                runtime_warnings.append(f"invalid_folder_layer:{exc.value!r}")
            if layers is not None:
                random_selection = _random_prompt.select(store, Random_Prompt, layers, seed,
                                                         model_family=model_family,
                                                         content_rating=Random_Prompt_rating)
                for rel, reason in random_selection.invalid_candidates:
                    # prompt 本文は出力しない (path と reason code だけ)。
                    print(f"AyaoriPromptServer: Random_Prompt invalid candidate {rel}: {reason}", flush=True)
                for rel in random_selection.family_mismatch_candidates:
                    print(f"AyaoriPromptServer: Random_Prompt skipped candidate {rel}: "
                          f"model_family_mismatch (current: {model_family})", flush=True)
                for rel in random_selection.rating_mismatch_candidates:
                    print(f"AyaoriPromptServer: Random_Prompt skipped candidate {rel}: "
                          f"content_rating_mismatch (current: {Random_Prompt_rating})", flush=True)
                if random_selection.invalid_candidates:
                    runtime_warnings.append(f"invalid_random_candidates:{len(random_selection.invalid_candidates)}")
                if random_selection.family_mismatch_candidates:
                    runtime_warnings.append("model_family_mismatch_candidates:"
                                            f"{len(random_selection.family_mismatch_candidates)}")
                if random_selection.rating_mismatch_candidates:
                    runtime_warnings.append("content_rating_mismatch_candidates:"
                                            f"{len(random_selection.rating_mismatch_candidates)}")
                if random_selection.selected_path is None:
                    runtime_warnings.append("no_valid_random_prompt")

            # Random 結果は当該 run の Runtime 入力に限る。widget、loaded path、
            # 保存状態は書き換えない (ローカル変数だけを差し替える)。
            if random_selection is not None and random_selection.selected_path is not None:
                if not (prompt_text or "").strip():
                    prompt_text = build_positive_text(random_selection.sections)
                    random_replaced = True
                if not (negative_prompt or "").strip():
                    negative_prompt = random_selection.negative_prompt

            # widget が空で Random から base positive を決められない場合は、ここで
            # 停止する (valid 候補なし -> 停止)。
            # prompt_input は決まった base positive へ重ねる上書きであり、候補なしを
            # 補う経路ではないため、prompt_input の適用より前に判定する。
            if random_widget_empty and invalid_folder_layer is not None:
                _stop_server_run(
                    f"ERROR: Server prompt is empty (Random Prompt folder layer is invalid: "
                    f"{invalid_folder_layer!r}).\n"
                    "Fix the folder layer, or set Random_Prompt to Off.")
            if (random_widget_empty and random_selection is not None
                    and random_selection.selected_path is None):
                mismatched = len(random_selection.family_mismatch_candidates)
                mismatch_note = (f"; model family mismatch: {mismatched} (current: {model_family})"
                                 if mismatched else "")
                rating_mismatched = len(random_selection.rating_mismatch_candidates)
                if rating_mismatched:
                    mismatch_note += (f"; content rating mismatch: {rating_mismatched} "
                                      f"(current: {Random_Prompt_rating})")
                _stop_server_run(
                    "ERROR: Server prompt is empty (Random Prompt found no valid saved prompt in "
                    f"\"{_random_scope_label(Random_Prompt, layers)}\"; "
                    f"invalid: {len(random_selection.invalid_candidates)}{mismatch_note}).\n"
                    "Save a prompt with the Server first, or set Random_Prompt to Off.")

        # v1 の clean_delimiters はここで廃止した。本文と delimiter の正規化は
        # v2 の共通処理 (core/runtime.py -> core/parser.py) が一手に引き受ける。
        # `//` `#` `/* */` のコメント除去も同時に廃止している。確定仕様に根拠が
        # なく、Save 経路 (生テキストを解析) と Runtime 経路で同じ入力が別の構造
        # として解釈される原因になっていたため。

        # The widget and prompt_input are written in the new syntax; the Runtime reads the
        # internal form. A prompt picked by Random is
        # already in the internal form and is not read again.
        from . import entry as prompt_entry
        entered_input = prompt_entry.prompt_input_internal(prompt_input)
        if entered_input.error_kind == prompt_entry.ERROR_PLAIN_MARKER:
            _stop_structural(prompt_entry.ERROR_PLAIN_MARKER, "prompt_input")
        if entered_input.error_kind == prompt_entry.ERROR_FRAME:
            _stop_server_run(messages.text("server_invalid_section_frame_prompt_input"))
        prompt_input = entered_input.text
        if not random_replaced:
            entered = prompt_entry.to_internal(prompt_text)
            if entered.error_kind == prompt_entry.ERROR_PLAIN_MARKER:
                _stop_structural(prompt_entry.ERROR_PLAIN_MARKER, "prompt_text")
            if entered.error_kind == prompt_entry.ERROR_FRAME:
                _stop_server_run(messages.text("server_invalid_section_frame"))
            if entered.error_kind == prompt_entry.ERROR_WRONG_NAME:
                _stop_server_run(messages.server_section_error("", ["section"])[0])
            prompt_text = entered.text
        base_positive = prompt_text

        # The widget's prompt_text is human-written. When it is the base
        # of this run, a wrong section name or text outside every section stops the
        # run with the same message as the Save. prompt_input and a saved
        # prompt picked by Random keep warning.
        if not random_replaced:
            outside_text, wrong_names = find_human_section_errors(prompt_text)
            message, _code = messages.server_section_error(outside_text, wrong_names)
            if message is not None:
                _stop_server_run(message)

        # Runtime 整形は core/runtime.py の共通 pipeline が担当する。
        # prompt_input は連結せず独立ソースとして渡し、section 単位の完全上書きを
        # させる (文字列連結すると前ソース末尾の section が次ソース先頭を吸う)。
        try:
            available_loras = folder_paths.get_filename_list("loras")
        except Exception:
            available_loras = []

        runtime = build_runtime(
            base_positive,
            prompt_input=prompt_input,
            negative_prompt=negative_prompt,
            model_family=model_family,
            available_loras=available_loras,
            delimiter=sep,
        )

        # 構造 error と空 prompt では Server 由来の出力を下流へ渡さず、そのジョブを
        # 停止する。空 prompt や
        # 中途半端な prompt を KSampler へ流して無駄な生成をしないため。
        if runtime.blocked:
            # A stray [/] in the human-written widget is the dictionary sentence
            if runtime.error_kind == "stray_close_in_plain" and not random_replaced:
                _stop_server_run(messages.text("server_stray_close_in_plain"))
            _stop_server_run(block_report(runtime))
        if not runtime.sections:
            _stop_server_run("ERROR: Server prompt is empty.")

        server_prompt["prompt_server_all"] = runtime.positive
        server_prompt["prompt_server_negative"] = runtime.negative
        # The detailer view: bodies after the positive's processing.
        # LoRA syntax, atomic wrappers and #character_N# do not reach a
        # detailer prompt through PROMPT_PIPE `server_sections`.
        server_prompt["sections"] = dict(runtime.rendered_sections)
        server_prompt["delimiter"] = sep

        # The LoRAs written in the prompt. Whether they are used is decided by the
        # Control Center that receives this dict: it drops them while its own
        # prompt is not the Server's.
        server_prompt["lora_stack"] = [tuple(entry) for entry in runtime.lora_stack]
        lora_status = f"LoRA: {len(runtime.lora_stack)}"
        random_status = ""
        if random_active:
            selected = random_selection.relative_path if random_selection else None
            random_status = f" | Random: {selected}" if selected else " | Random: none"
        warnings = _format_status_warnings(runtime_warnings, runtime.warnings)
        warning_status = f" | WARNING: {warnings}" if warnings else ""
        # The section count is not shown
        status = f"{lora_status}{random_status}{warning_status}"
        ui = {"prompt_server_status": [status]}
        return {"ui": ui, "result": (server_prompt,)}
