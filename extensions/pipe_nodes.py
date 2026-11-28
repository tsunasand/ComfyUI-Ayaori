from ..shared.types import any_type
from ..core import pipe as pipe_schema

# The values Ayaori Settings Receiver can hand out, in the order of its lists.
SETTINGS_VALUES = ("steps", "cfg", "sampler_name", "scheduler", "denoise",
                   "opt_steps", "opt_cfg", "opt_sampler_name", "opt_scheduler", "opt_denoise",
                   "sampling", "zsnr", "shift", "flux_max_shift", "flux_base_shift", "clip_skip", "ckpt_name")
SETTINGS_NONE = "(none)"
# One pair (list and pin) per value at most. ComfyUI needs the outputs declared
# up front; the frontend shows only the pairs in use.
SETTINGS_SLOTS = len(SETTINGS_VALUES)
# The Config's `sampling.model` keys behind the model sampling values.
_SETTINGS_MODEL_KEYS = {"sampling": "method", "zsnr": "zsnr", "shift": "shift", "flux_max_shift": "flux_max_shift",
                        "flux_base_shift": "flux_base_shift", "clip_skip": "clip_skip"}


def _settings_value(pipe, name):
    presets = pipe["sampling"]["presets"]
    base = presets["base"]
    if name in ("steps", "cfg", "sampler_name", "scheduler"):
        return base[name]
    if name == "denoise":
        # The i2i denoise lives in size.denoise_override so it cannot rewrite
        # the preset. It is there only when the pipe went through Ayaori Size
        # Selector with an image latent: going through it is how a person asks
        # for it, and wiring from the Manager directly is how they decline it.
        override = pipe["size"].get("denoise_override")
        return base["denoise"] if override is None else override
    if name.startswith("opt_"):
        # opt_1 is always there (the pipe check stops without it); a profile
        # without OPT values had it filled from the base when it was loaded.
        # No denoise_override here: the i2i denoise is for the first pass.
        return presets["options"]["opt_1"][name[len("opt_"):]]
    if name in _SETTINGS_MODEL_KEYS:
        return pipe["sampling"]["model"][_SETTINGS_MODEL_KEYS[name]]
    return pipe["models"].get("primary", {}).get("display_name", "")


class AyaoriSettingsReceiver:
    """Hands out the profile's values one by one: each list picks a value, the
    pin beside it carries that value to whatever standard node the person
    wires it to. Which input it goes to is the person's choice; the pins accept
    any type, so a value wired to an input of another meaning is the receiving
    node's to accept or refuse.

    These are the profile's values. Ayaori Universal Loader set to Local
    applies its own fields instead, and this node does not follow those."""

    @classmethod
    def INPUT_TYPES(s):
        selects = {f"select_{i}": ([SETTINGS_NONE] + list(SETTINGS_VALUES), {"default": SETTINGS_NONE})
                   for i in range(1, SETTINGS_SLOTS + 1)}
        return {"required": {"ayaori_pipe": ("AYAORI_PIPE",), **selects}}

    RETURN_TYPES = tuple(any_type for _ in range(SETTINGS_SLOTS))
    RETURN_NAMES = tuple(f"value_{i}" for i in range(1, SETTINGS_SLOTS + 1))
    OUTPUT_TOOLTIPS = tuple(
        "The profile's value chosen in the list beside it. Values Ayaori Universal Loader applies in Local mode "
        "are not reflected." for _ in range(SETTINGS_SLOTS))
    FUNCTION = "receive"
    CATEGORY = "Ayaori/Pipe"

    def receive(self, ayaori_pipe, **selects):
        pipe_schema.validate(ayaori_pipe, "Ayaori Settings Receiver")
        out = []
        for i in range(1, SETTINGS_SLOTS + 1):
            name = selects.get(f"select_{i}", SETTINGS_NONE)
            out.append(None if name not in SETTINGS_VALUES else _settings_value(ayaori_pipe, name))
        return tuple(out)


class AyaoriPromptReceiver:
    @classmethod
    def INPUT_TYPES(s):
        return {"required": {"prompt_pipe": ("PROMPT_PIPE",),}}

    # セクション構文移行に伴い 22 ピン → 4 ピンに削減。
    # tagged_prompt 出力とその専用型を廃止し 3 ピンにした。Receiver は
    # KSampler 等が使う全文の取り出し専用で、section の抽出は AyaoriPromptExtractor が
    # prompt_pipe を直接受けて行う。
    RETURN_TYPES = ("PROMPT_PIPE", "STRING", "STRING")
    # 出力の表示名は RETURN_NAMES そのもの（V1のノード）。型とslotの順は変えない
    RETURN_NAMES = ("prompt_pipe", "positive_prompt", "negative_prompt")
    # 出力の説明。英語だけ
    OUTPUT_TOOLTIPS = (
        "The prompt pipe, passed through unchanged.",
        "The final positive prompt assembled by Ayaori Control Center (quality tags, embeddings, LoRA trigger words "
        "and the prompt). Whether the prompt comes from Ayaori Prompt Server or the positive_prompt input follows how "
        "the Control Center's inputs are connected.",
        "The final negative prompt assembled by Ayaori Control Center.",
    )
    FUNCTION = "receive"
    CATEGORY = "Ayaori/Prompt"

    def receive(self, prompt_pipe):
        p = prompt_pipe if isinstance(prompt_pipe, dict) else {}
        # 最上段は入力された prompt_pipe のパススルー出力。
        # positive_prompt / negative_prompt は Manager で結合済みの最終プロンプト
        # (server prompt 使用時はマーカー除去済み)。
        # Server の構造 error と空 prompt は Server 自身がジョブを停止するため、
        # ここへ届く prompt_pipe は常に正常な出力から作られている。
        return (prompt_pipe,
                p.get("positive", ""),
                p.get("negative", ""))
