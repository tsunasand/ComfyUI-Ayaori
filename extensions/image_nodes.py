# Ayaori Scale Calc、Ayaori Image Saver、Ayaori Size Selector
import os
import re
import numpy as np
import torch
from PIL import Image
from PIL.PngImagePlugin import PngInfo
import folder_paths
import comfy.model_management
from ..shared import messages
from . import metadata_policy
from ..shared import safe_json
from ..shared import safe_paths
from . import saver_filename
from ..core import pipe as pipe_schema
from ..core.paths import (
    ensure_preset_store,
    SIZE_PRESETS_FILE,
)
from ..core.resolution import (
    parse_resolution_line,
    parse_profile_resolution_line,
)


def _loader_loras(pipe_data, prompt, unique_id):
    """The LoRAs the Ayaori LoRA Loaders upstream of this Saver applied for this
    pipe (see `lora_loader.applied_loras`)."""
    from .lora_loader import applied_loras
    return applied_loras(pipe_schema.pipe_id(pipe_data) if pipe_data else None, prompt, unique_id)


class AyaoriScaleCalc:
    @classmethod
    def INPUT_TYPES(s):
        return {
            "required": {
                "upscale_ratio": ("FLOAT", {"default": 1.5, "min": 0.1, "max": 10.0, "step": 0.1}),
                "downscale_ratio": ("FLOAT", {"default": 0.5, "min": 0.1, "max": 1.0, "step": 0.1}),
                "model_type": (["SDXL / FLUX (1024)", "SD 1.5 (512)", "SD 2.1 (768)"],),
                "padding_ratio": ("FLOAT", {"default": 0.15, "min": 0.05, "max": 0.5, "step": 0.01}),
            },
            "optional": {
                "ayaori_pipe": ("AYAORI_PIPE",),
                "width": ("INT", {"forceInput": True}),
                "height": ("INT", {"forceInput": True}),
            },
            "hidden": {
                "unique_id": "UNIQUE_ID",
            }
        }

    # No ayaori_pipe output: the node no longer writes to the pipe (nothing read
    # its `scale`), and a pipe can be branched, so passing it through is not needed.
    RETURN_TYPES = ("INT", "INT", "INT", "INT", "INT", "FLOAT", "INT", "INT", "FLOAT",)
    RETURN_NAMES = ("upscaled_width", "upscaled_height", "tile_width", "tile_height", "tile_padding", "upscale_ratio", "downscaled_width", "downscaled_height", "downscale_ratio",)
    FUNCTION = "calculate"
    CATEGORY = "Ayaori/Image"
    OUTPUT_NODE = True

    def calculate(self, upscale_ratio, downscale_ratio, model_type, padding_ratio, width=None, height=None, ayaori_pipe=None, unique_id=None):
        # Each side is decided on its own. A connected width or height input
        # wins: the node is optional, so wiring a size into it says that size
        # is the one to calculate with. Otherwise the pipe's size (from Ayaori
        # Size Selector). If a side is still not decided, stop instead of
        # silently calculating with 1024: without Size Selector the size is
        # wired by hand, and a pipe whose size is empty (straight from the
        # Manager, which starts `size` as {}) is not the intended state.
        node = "Ayaori Scale Calc"
        size = {}
        if ayaori_pipe is not None:
            pipe_schema.validate(ayaori_pipe, node)
            size = ayaori_pipe["size"]
        if width is None:
            width = size.get("width")
        if height is None:
            height = size.get("height")
        if width is None or height is None:
            key = "scale_calc_size_missing" if ayaori_pipe is None else "scale_calc_size_not_set"
            raise ValueError(messages.text(key))


        # 1. モデルタイプから基準解像度（base_res）を決定
        if "1024" in model_type:
            base_res = 1024.0
        elif "512" in model_type:
            base_res = 512.0
        else:
            base_res = 768.0
            
        # 2. 拡大後の最終解像度を計算（8の倍数に丸める）
        new_width = int(round((width * upscale_ratio) / 8.0) * 8)
        new_height = int(round((height * upscale_ratio) / 8.0) * 8)
        new_width = max(64, new_width)
        new_height = max(64, new_height)
        
        # 3. 最適な分割数（divisor）を自動計算
        max_dim = max(new_width, new_height)
        divisor = max(1.0, round(max_dim / base_res))
        
        # 4. タイルサイズを算出（拡大後のサイズを分割数で割り、8の倍数に丸める）
        t_width = int(round((new_width / divisor) / 8.0) * 8)
        t_height = int(round((new_height / divisor) / 8.0) * 8)
        # ※エラーを防ぐため、タイルの最小サイズを64に固定
        t_width = max(64, t_width)
        t_height = max(64, t_height)
        
        # 5. パディングの計算（タイルサイズの短い方に割合を掛け、8の倍数に丸める）
        min_tile = min(t_width, t_height)
        padding = int(round((min_tile * padding_ratio) / 8.0) * 8)
        padding = max(8, padding)
        
        # 6. 縮小後の解像度を計算（8の倍数に丸め、最小64）
        down_width = int(round((width * downscale_ratio) / 8.0) * 8)
        down_height = int(round((height * downscale_ratio) / 8.0) * 8)
        down_width = max(64, down_width)
        down_height = max(64, down_height)
        
        return {
            "ui": {"values": [new_width, new_height, t_width, t_height, padding, upscale_ratio, down_width, down_height, downscale_ratio]},
            "result": (new_width, new_height, t_width, t_height, padding, upscale_ratio, down_width, down_height, downscale_ratio,)
        }


def _resolve_saver_path(root, candidate, detail):
    """outputの外を指すpathを止める。例外の型とkind・detailは
    共通のまま、文はエラー文の辞書の案内に差し替える（pathは文に入れない）。"""
    try:
        return safe_paths.resolve_within(
            root, candidate, kind="filename_escapes_output_root", detail=detail)
    except safe_paths.PathContainmentError as exc:
        exc.args = (messages.english_text("saver_filename_escapes_output_root"),)
        raise


class AyaoriImageSaver:
    def __init__(self):
        self.output_dir = folder_paths.get_output_directory()
        self.type = "output"
        self.compress_level = 4

    @classmethod
    def INPUT_TYPES(s):
        return {
            "required": {
                "images": ("IMAGE", ),
                # folderは`/`（`\`も可）で書く。`output_path`は廃止した
                "filename_format": ("STRING", {"default": "date/date_model_seed"}),
                "save_format": (["png", "jpeg", "webp"], {"default": "png"}),
                # `raw`／`stripped`の2つ、既定`raw`。
                # `strip_local_paths`は廃止した（どのmodeでも効いていなかった）
                "metadata_mode": (list(metadata_policy.MODES),
                                  {"default": metadata_policy.DEFAULT_MODE}),
            },
            "optional": {
                "ayaori_pipe": ("AYAORI_PIPE",),
                # 線だけの記録用。`seed`の名前は control_after_generate と Global Seed 等の対象になるため避ける
                "seed_value": ("INT", {"forceInput": True}),
            },
            # unique_id: parameters に書く LoRA を、この Saver の上流の Ayaori LoRA Loader に限るため
            "hidden": {"prompt": "PROMPT", "extra_pnginfo": "EXTRA_PNGINFO", "unique_id": "UNIQUE_ID"},
        }

    # 入力をそのまま出す。出力をつながなくても保存する（OUTPUT_NODE）
    RETURN_TYPES = ("IMAGE",)
    RETURN_NAMES = ("images",)
    FUNCTION = "save_images"
    OUTPUT_NODE = True
    CATEGORY = "Ayaori/Image"

    def save_images(self, images, filename_format="date/date_model_seed", save_format="png", metadata_mode=metadata_policy.DEFAULT_MODE, ayaori_pipe=None, seed_value=None, prompt=None, extra_pnginfo=None, unique_id=None):
        # The Saver is the one explicit exception to the rule that a
        # None AYAORI_PIPE stops a consumer: it keeps saving, and it does not
        # distinguish an unconnected input from a None arriving over a wire.
        # A pipe that IS present must still be sound, though - a damaged dict
        # is a corruption, not a missing input, and stops here like anywhere
        # else.
        if ayaori_pipe is None:
            pipe_data = {}
        else:
            pipe_schema.validate(ayaori_pipe, "Ayaori Image Saver")
            pipe_data = ayaori_pipe

        # The effective mode is decided once, up
        # front: --disable-metadata and a non-PNG format force `stripped`.
        # 選択肢に無い値も`stripped`（既定の`raw`へ戻さない）
        try:
            from comfy.cli_args import args as _cli_args
            disable_metadata = bool(getattr(_cli_args, "disable_metadata", False))
        except Exception:
            disable_metadata = False
        effective_mode, mode_reason = metadata_policy.resolve_mode(
            metadata_mode, save_format, disable_metadata)

        # Determine extension and format
        ext = ".png"
        if save_format == "jpeg":
            ext = ".jpg"
        elif save_format == "webp":
            ext = ".webp"

        # The local-path masking that used to live here moved to
        # extensions/metadata_policy.mask_local_paths(). Two reasons it is not called
        # from this node any more:
        #
        #   * no mode applies a path mask - `raw`
        #     stores the core chunks unmodified and the other modes store
        #     nothing - so there is nothing here left to mask
        #   * the old implementation returned the ORIGINAL metadata when it
        #     raised, which turned a failure in the privacy step into
        #     publishing everything. Leaving a fail-open sanitizer in the file
        #     for a future caller to find would be worse than removing it.
        #
        # The moved function has the regex fix and raises instead of
        # falling open. It gets its live caller back when the `sharing`
        # allowlist lands and shared metadata is rebuilt.

        # 保存名（語の置き換え、空の値とcounterの除去、末尾の番号）は extensions/saver_filename.py
        # 大きさは実際の画像から取る（batchは同じ大きさなので1枚目。shapeは(height, width, channels)）
        image_size = None
        if len(images) > 0:
            first_shape = images[0].shape
            image_size = (int(first_shape[1]), int(first_shape[0]))
        values = saver_filename.values_from_pipe(pipe_data, seed_value, saver_filename.current_time(),
                                                 image_size=image_size)
        sub_dir, base_name = saver_filename.build_name(filename_format, values)

        full_output_folder = os.path.join(self.output_dir, sub_dir)
        # Check 1 of 2: before any directory is
        # created. `filename_format` is workflow input, so a traversal or an
        # absolute path here would otherwise materialise directories anywhere
        # the process can write. Rejected, not clamped.
        _resolve_saver_path(self.output_dir, full_output_folder, sub_dir)

        # 番号は保存先folderの直下から決め、batchは続き番号（folderがまだ無ければ1から）
        counter = saver_filename.next_counter(full_output_folder)
        file_names = []
        for batch_number in range(len(images)):
            final_filename = saver_filename.file_stem(base_name, counter + batch_number) + ext
            save_path = os.path.join(full_output_folder, final_filename)
            # Check 2 of 2: the filename template contributes path elements of
            # its own (a drive letter, for one), and only the final path can
            # account for them. folderを作る前に全部のfileを確かめる
            # （止まった時はfolderもfileも作らない）
            _resolve_saver_path(self.output_dir, save_path, final_filename)
            file_names.append((final_filename, save_path))

        # metadataは1回だけ組み立てる。どこで例外が出ても保存は続け、metadataは全部省く
        # （`raw`へ戻さない）。statusには失敗のcodeだけを出し、例外の本文は出さない
        # The node's own positive/negative chunks are gone in every mode: the
        # same text is already inside the core prompt chunk when the mode
        # carries it, and a mode that omits the workflow must not leak it back
        # through a convenience field.
        # PNGの情報への変換（PngInfo、add_text）も同じ例外処理に入れる。
        # latin-1で書けないkeyや文字でないkeyはここで例外になるため
        metadata = None
        parameters = None
        failure = None
        if effective_mode == metadata_policy.RAW:
            try:
                # moduleのattributeとして実行時に引く（testが差し替える）
                parameters = metadata_policy.build_parameters(pipe_data, seed_value, image_size=image_size,
                                                              lora_stack=_loader_loras(pipe_data, prompt, unique_id))
                chunks = metadata_policy.build_png_text_chunks(
                    effective_mode, prompt=prompt, extra_pnginfo=extra_pnginfo,
                    parameters=parameters)
                if chunks:
                    metadata = PngInfo()
                    for key, value in chunks:
                        metadata.add_text(key, value)
            except metadata_policy.MetadataPolicyError as exc:
                failure = exc.kind
            except Exception:  # noqa: BLE001 - 種類を問わず省く
                failure = "metadata_build_failed"
            if failure is not None:
                print(f"[AyaoriImageSaver] metadata dropped: {failure}")
                effective_mode = metadata_policy.STRIPPED
                metadata = None
                parameters = None

        if not os.path.exists(full_output_folder):
            os.makedirs(full_output_folder)

        results = list()
        saved_names = []
        for image, (final_filename, save_path) in zip(images, file_names):
            i = 255. * image.cpu().numpy()
            img = Image.fromarray(np.clip(i, 0, 255).astype(np.uint8))

            if save_format == "png":
                if metadata is None:
                    img.save(save_path, compress_level=self.compress_level)
                else:
                    img.save(save_path, pnginfo=metadata,
                             compress_level=self.compress_level)
            elif save_format == "jpeg":
                if img.mode == 'RGBA':
                    img = img.convert('RGB')
                img.save(save_path, format="JPEG", quality=95)
            elif save_format == "webp":
                img.save(save_path, format="WEBP", quality=95, lossless=False)

            results.append({
                "filename": final_filename,
                "subfolder": sub_dir,
                "type": self.type
            })
            saved_names.append(os.path.join(sub_dir, final_filename).replace("\\", "/"))

        display_text = "Saved:\n" + "\n".join(saved_names)
        display_text += "\n" + metadata_policy.status_line(
            effective_mode, mode_reason, parameters_written=parameters is not None,
            save_format=save_format, failure=failure, language=messages.current_language())
        return {"ui": {"images": results, "saver_status": [display_text]}, "result": (images,)}


class AyaoriSizeSelector:
    @classmethod
    def INPUT_TYPES(s):
        size_presets = ["Custom", "1024x1024", "832x1216", "1216x832", "512x512", "512x768", "768x512"]
        # The bootstrap write is atomic, and a file that
        # exists but cannot be read keeps the built-in defaults without being
        # overwritten.
        ensure_preset_store()
        try:
            found, data = safe_json.read_json_document(
                SIZE_PRESETS_FILE, validator=safe_json.accept_any)
        except safe_json.JsonStoreError:
            found, data = True, None
        if found:
            if isinstance(data, list):
                size_presets = ["Custom"] + data
        else:
            try:
                safe_json.write_json_atomic(
                    SIZE_PRESETS_FILE, size_presets[1:],
                    validator=safe_json.accept_any)
            except safe_json.JsonStoreError:
                pass

        return {
            "required": {
                "ayaori_pipe": ("AYAORI_PIPE", ),
                "latent_type": (["empty_latent", "latent_from_image"], {"default": "empty_latent"}),
                # 画面の表示名（display_name）。入力キー・値・widgetの順は変えない
                "use_profile_resolution": ("BOOLEAN", {"default": True, "label_on": "Profile", "label_off": "Local",
                                                       "display_name": "Size Source"}),
                "resolution_select": ("STRING", {"default": "1: 1024x1024 (1:1)", "display_name": "Profile Size"}),
                "local_preset_select": (size_presets, {"default": "Custom", "display_name": "Local Preset"}),
                "width": ("INT", {"default": 1024, "min": 64, "max": 8192, "step": 8}),
                "height": ("INT", {"default": 1024, "min": 64, "max": 8192, "step": 8}),
                "swap_dimensions": ("BOOLEAN", {"default": False, "label_on": "Yes (Swap)", "label_off": "No (Keep)",
                                                "display_name": "Swap W/H"}),
                "batch_size": ("INT", {"default": 1, "min": 1, "max": 100}),
                "inpaint_denoise": ("FLOAT", {"default": 0.5, "min": 0.0, "max": 1.0, "step": 0.01}),
            },
            "optional": {
                # t2iでは使わない入力なので遅延評価にする（要否は check_lazy_status）
                "latent_from_image": ("LATENT", {"lazy": True}),
            },
            "hidden": {
                "unique_id": "UNIQUE_ID",
                "prompt": "PROMPT",
            }
        }

    RETURN_TYPES = ("AYAORI_PIPE", "LATENT", "INT", "INT", "INT", "STRING")
    RETURN_NAMES = ("ayaori_pipe", "latent", "width", "height", "batch_size", "info")
    FUNCTION = "apply_size"
    CATEGORY = "Ayaori/Image"

    # The wires followed upstream, by the receiving input's type.
    _FOLLOWED_TYPES = ("AYAORI_PIPE", "AYAORI_PROFILE_CONFIG", "*")

    def check_lazy_status(self, latent_type, **kwargs):
        # latent_from_image はi2iの時だけ要求する。t2iでは上流（画像読込、VAE Encode等）を実行しない。
        # 未接続の入力は kwargs に鍵が無く、その名前を要求すると ComfyUI が NodeInputError で止まるので、
        # 接続済みの時だけ要求する（未接続なら apply_size が latent_image_missing で止める）。
        # i2iで使えるLATENTが無い時は値に依らず止める仕様なので、未評価と評価済みNoneを区別する必要はなく、
        # 実行をまたぐ状態も持たない
        if latent_type == "latent_from_image" and "latent_from_image" in kwargs:
            return ["latent_from_image"]
        return []

    @classmethod
    def _upstream_profile_selectors(cls, prompt, unique_id):
        """The Ayaori Profile Selectors upstream of this node's `ayaori_pipe` in the queued graph, or None
        when this node is not in it. Wires are told apart by the receiving input's type in ComfyUI's
        node table; a class not in the table is not followed. On Ayaori Control Center only
        `ayaori_profile_config` is followed. A node missing from PROMPT (muted, or a bypass the frontend
        removed) is not there to count."""
        import sys
        if not isinstance(prompt, dict) or str(unique_id) not in prompt:
            return None
        mapping = getattr(sys.modules.get("nodes"), "NODE_CLASS_MAPPINGS", None) or {}

        def followed_inputs(node_id):
            entry = prompt.get(node_id) or {}
            class_type = entry.get("class_type")
            inputs = entry.get("inputs") or {}
            if class_type == "AyaoriControlCenter":
                names = ["ayaori_profile_config"]
            elif node_id == str(unique_id):
                names = ["ayaori_pipe"]
            else:
                node_class = mapping.get(class_type)
                if node_class is None:
                    return []
                try:
                    spec = node_class.INPUT_TYPES()
                except Exception:  # noqa: BLE001 - an unreadable definition is not followed
                    return []
                names = []
                for group in ("required", "optional"):
                    for name, definition in (spec.get(group) or {}).items():
                        kind = definition[0] if isinstance(definition, (list, tuple)) and definition else None
                        if isinstance(kind, str) and str(kind) in cls._FOLLOWED_TYPES:
                            names.append(name)
            links = []
            for name in names:
                value = inputs.get(name)
                if isinstance(value, (list, tuple)) and len(value) == 2:
                    links.append(str(value[0]))
            return links

        found, seen, queue = set(), {str(unique_id)}, followed_inputs(str(unique_id))
        while queue:
            node_id = queue.pop()
            if node_id in seen or node_id not in prompt:
                continue
            seen.add(node_id)
            if prompt[node_id].get("class_type") == "AyaoriProfileSelector":
                found.add(node_id)
                continue
            queue.extend(followed_inputs(node_id))
        return found

    def apply_size(self, ayaori_pipe, latent_type, use_profile_resolution, resolution_select, local_preset_select, width, height, swap_dimensions, batch_size, inpaint_denoise=0.5, latent_from_image=None, unique_id=None, prompt=None):
        # Validated before any field is read; this node owns `size`
        # and nothing else. The i2i denoise goes to size.denoise_override
        # rather than over the base preset, and the LATENT itself travels on
        # its own wire - the pipe never carries it.
        node = "Ayaori Size Selector"
        pipe_schema.validate(ayaori_pipe, node)
        # One ayaori_pipe carries one Ayaori Profile Selector. Switching
        # between several upstream of this pipe stops, naming them.
        selectors = self._upstream_profile_selectors(prompt, unique_id)
        if selectors and len(selectors) > 1:
            from ..shared import messages
            ordered = sorted(selectors, key=lambda s: (int(s) if s.isdigit() else float("inf"), s))
            raise ValueError(messages.english_text("size_selector_multiple_profile_selectors", ids=", ".join(ordered)))
        writer_id = unique_id if unique_id is not None else "size_selector"

        def emit(size, latent, out_width, out_height, out_batch, info_text, swapped_flag):
            updated = pipe_schema.update_namespace(
                ayaori_pipe, "size", size, "size_selector", writer_id, node=node)
            return {
                "ui": {"values": [out_width, out_height, out_batch, swapped_flag]},
                "result": (updated, latent, out_width, out_height, out_batch, info_text)
            }

        # i2i without a usable latent stops instead of quietly falling
        # back to an empty latent with only the i2i denoise applied.
        if latent_type == "latent_from_image" and not (
                isinstance(latent_from_image, dict) and "samples" in latent_from_image):
            from ..shared import messages
            raise ValueError(messages.text("size_selector_latent_image_missing"))

        denoise_override = inpaint_denoise if latent_type == "latent_from_image" else None

        # 1. i2i Mode (with valid connected latent)
        if latent_type == "latent_from_image" and latent_from_image is not None and isinstance(latent_from_image, dict) and "samples" in latent_from_image:
            samples = latent_from_image["samples"]
            batch_size_i2i = samples.shape[0]
            # Latent resolution is 1/8 of original pixel size
            final_width = samples.shape[3] * 8
            final_height = samples.shape[2] * 8

            info_text = f"Mode: latent_from_image | Width: {final_width}\nHeight: {final_height}\nBatch Size: {batch_size_i2i}\n(Overridden from Input)"

            return emit({
                "width": final_width,
                "height": final_height,
                "batch_size": batch_size_i2i,
                "latent_type": "latent_from_image",
                "source": "input_latent",
                "swapped": False,
                "denoise_override": denoise_override,
            }, latent_from_image, final_width, final_height, batch_size_i2i,
                info_text, False)

        # 2. t2i Mode / Fallback
        final_width, final_height = width, height
        source = "local"

        if use_profile_resolution:
            source = "profile"
            targets = ayaori_pipe["profile"].get("resolutions", {}).get("targets", [])
            res_lines = [str(line).strip() for line in targets if str(line).strip()]
            sel_str = str(resolution_select).strip()
            # 番号は先頭の
            # 符号付きの整数。先頭に番号が無い時だけ1（途中の数字は読まない）。丸めたりノードの width・height で
            # 代えたりせず、行なし→範囲外→使えない大きさ の順に止める
            from ..shared import messages
            # 行なしは番号を読むより先に見る。番号は文字のまま扱い、先頭の0を除いた
            # 桁数が行数の桁数より長ければ整数にせず範囲外とする（Pythonの整数への変換は4300桁を超えると ValueError
            # を出し、決まった文に届かないため）。文の番号は符号の + と先頭の0を除いた文字（- は残す）
            if not res_lines:
                raise ValueError(messages.text("size_selector_no_profile_resolutions"))
            sel_match = re.match(r'^([+-]?)([0-9]+)', sel_str)
            if sel_match:
                sign, digits = sel_match.groups()
                significant = digits.lstrip("0") or "0"
                negative = sign == "-" and significant != "0"
                shown_idx = ("-" if negative else "") + significant
                if len(significant) > len(str(len(res_lines))):
                    sel_idx = None
                else:
                    sel_idx = -int(significant) if negative else int(significant)
            else:
                sel_idx, shown_idx = 1, "1"
            if sel_idx is None or not 1 <= sel_idx <= len(res_lines):
                raise ValueError(messages.text("size_selector_resolution_out_of_range",
                                               index=shown_idx, count=len(res_lines)))
            parsed = parse_profile_resolution_line(res_lines[sel_idx - 1])
            if not parsed:
                raise ValueError(messages.text("size_selector_resolution_unreadable",
                                               index=sel_idx, line=res_lines[sel_idx - 1]))
            final_width, final_height = parsed
        else:
            if local_preset_select != "Custom":
                parsed = parse_resolution_line(local_preset_select)
                if parsed:
                    final_width, final_height = parsed

        if swap_dimensions:
            final_width, final_height = final_height, final_width
            
        latent = torch.zeros([batch_size, 4, final_height // 8, final_width // 8], device=comfy.model_management.intermediate_device())
        res_latent = {"samples": latent}

        info_text = f"Mode: empty_latent | Width: {final_width}\nHeight: {final_height}\nBatch Size: {batch_size}"
        if swap_dimensions:
            info_text += "\n(Swapped Dimensions)"

        # latent_type and source describe what actually came out, so an i2i
        # selection that fell back to t2i reads as empty_latent here. Only
        # denoise_override still carries the chosen inpaint_denoise.
        return emit({
            "width": final_width,
            "height": final_height,
            "batch_size": batch_size,
            "latent_type": "empty_latent",
            "source": source,
            "swapped": bool(swap_dimensions),
            "denoise_override": denoise_override,
        }, res_latent, final_width, final_height, batch_size, info_text,
            swap_dimensions)
