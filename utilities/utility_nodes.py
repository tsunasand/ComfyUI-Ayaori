import os
import re
import torch
import folder_paths
from ..shared import messages
from ..shared.types import any_type
from ..shared.text import (
    strip_comments,
    clean_text_delimiters
)

class AyaoriLazySwitch4:
    @classmethod
    def INPUT_TYPES(s):
        return {"required": {"input_1": (any_type, {"lazy": True}), "select": ("INT", {"default": 1, "min": 1, "max": 4}),},
                "optional": {"input_2": (any_type, {"lazy": True}), "input_3": (any_type, {"lazy": True}), "input_4": (any_type, {"lazy": True}),}}
    RETURN_TYPES = (any_type,)
    RETURN_NAMES = ("output",)
    FUNCTION = "switch"
    CATEGORY = "Ayaori/Routing"

    def check_lazy_status(self, select, **kwargs):
        if not isinstance(select, int) or select < 1 or select > 4: select = 1
        needed_input = f"input_{select}"
        if needed_input in kwargs: return [needed_input]
        return ["input_1"] if "input_1" in kwargs else []

    def switch(self, select, **kwargs):
        if not isinstance(select, int) or select < 1 or select > 4: select = 1
        needed_input = f"input_{select}"
        return (kwargs[needed_input],) if needed_input in kwargs else (kwargs.get("input_1", None),)

class AyaoriLazySwitch3x3:
    @classmethod
    def INPUT_TYPES(s):
        return {
            "required": {
                "select": ("INT", {"default": 1, "min": 1, "max": 3}),
            },
            "optional": {
                "g1_in1": (any_type, {"lazy": True}),
                "g1_in2": (any_type, {"lazy": True}),
                "g1_in3": (any_type, {"lazy": True}),
                "g2_in1": (any_type, {"lazy": True}),
                "g2_in2": (any_type, {"lazy": True}),
                "g2_in3": (any_type, {"lazy": True}),
                "g3_in1": (any_type, {"lazy": True}),
                "g3_in2": (any_type, {"lazy": True}),
                "g3_in3": (any_type, {"lazy": True}),
            }
        }
    RETURN_TYPES = (any_type, any_type, any_type)
    RETURN_NAMES = ("out1", "out2", "out3")
    FUNCTION = "switch"
    CATEGORY = "Ayaori/Routing"

    def check_lazy_status(self, select, **kwargs):
        if not isinstance(select, int) or select < 1 or select > 3: select = 1
        
        # エラー文は shared/messages.py の辞書から
        from ..shared import messages
        if "g1_in1" not in kwargs:
            raise ValueError(messages.text("lazy_switch_3x3_group_missing", group=1, input="g1_in1"))
        if "g2_in1" not in kwargs:
            raise ValueError(messages.text("lazy_switch_3x3_group_missing", group=2, input="g2_in1"))

        needed = []
        if select == 3:
            has_g3 = any(f"g3_in{i}" in kwargs for i in (1, 2, 3))
            if has_g3:
                if "g3_in1" not in kwargs:
                    raise ValueError(messages.text("lazy_switch_3x3_group3_missing"))
                if "g3_in1" in kwargs: needed.append("g3_in1")
                if "g3_in2" in kwargs: needed.append("g3_in2")
                if "g3_in3" in kwargs: needed.append("g3_in3")
            else:
                # グループ3が完全に未接続の場合はグループ1にフォールバック
                if "g1_in1" in kwargs: needed.append("g1_in1")
                if "g1_in2" in kwargs: needed.append("g1_in2")
                if "g1_in3" in kwargs: needed.append("g1_in3")
        else:
            if f"g{select}_in1" in kwargs: needed.append(f"g{select}_in1")
            if f"g{select}_in2" in kwargs: needed.append(f"g{select}_in2")
            if f"g{select}_in3" in kwargs: needed.append(f"g{select}_in3")
            
        return needed

    def switch(self, select, **kwargs):
        if not isinstance(select, int) or select < 1 or select > 3: select = 1
        
        if select == 3:
            has_g3 = any(f"g3_in{i}" in kwargs for i in (1, 2, 3))
            if has_g3:
                in1 = kwargs.get("g3_in1")
                in2 = kwargs.get("g3_in2")
                in3 = kwargs.get("g3_in3")
            else:
                in1 = kwargs.get("g1_in1")
                in2 = kwargs.get("g1_in2")
                in3 = kwargs.get("g1_in3")
        else:
            in1 = kwargs.get(f"g{select}_in1")
            in2 = kwargs.get(f"g{select}_in2")
            in3 = kwargs.get(f"g{select}_in3")

        return (in1, in2, in3)

class AyaoriLazySwitch2x3:
    @classmethod
    def INPUT_TYPES(s):
        return {
            "required": {
                "boolean": ("BOOLEAN", {"default": False}),
            },
            "optional": {
                "True_in1": (any_type, {"lazy": True}),
                "True_in2": (any_type, {"lazy": True}),
                "True_in3": (any_type, {"lazy": True}),
                "False_in1": (any_type, {"lazy": True}),
                "False_in2": (any_type, {"lazy": True}),
                "False_in3": (any_type, {"lazy": True}),
            }
        }
    RETURN_TYPES = (any_type, any_type, any_type)
    RETURN_NAMES = ("out1", "out2", "out3")
    FUNCTION = "switch"
    CATEGORY = "Ayaori/Routing"

    def check_lazy_status(self, boolean, **kwargs):
        # エラー文は shared/messages.py の辞書から
        from ..shared import messages
        if "True_in1" not in kwargs:
            raise ValueError(messages.text("lazy_switch_2x3_group_missing", group="True", input="True_in1"))
        if "False_in1" not in kwargs:
            raise ValueError(messages.text("lazy_switch_2x3_group_missing", group="False", input="False_in1"))
            
        group = "True" if boolean else "False"
        needed = []
        if f"{group}_in1" in kwargs: needed.append(f"{group}_in1")
        if f"{group}_in2" in kwargs: needed.append(f"{group}_in2")
        if f"{group}_in3" in kwargs: needed.append(f"{group}_in3")
        return needed

    def switch(self, boolean, **kwargs):
        group = "True" if boolean else "False"
        in1 = kwargs.get(f"{group}_in1")
        in2 = kwargs.get(f"{group}_in2")
        in3 = kwargs.get(f"{group}_in3")
        return (in1, in2, in3)

class AyaoriMultiSeed:
    MAX_SEED = 0xffffffffffffffff

    @classmethod
    def INPUT_TYPES(s):
        return {
            "required": {
                "seed": ("INT", {"default": 0, "min": 0, "max": 0xffffffffffffffff}),
                "action_1": (["add", "sub", "none"], {"default": "none"}),
                "modifier_seed_1": ("INT", {"default": 0, "min": 0, "max": 0xffffffffffffffff}),
                "action_2": (["add", "sub", "none"], {"default": "add"}),
                "modifier_seed_2": ("INT", {"default": 1, "min": 0, "max": 0xffffffffffffffff}),
                "action_3": (["add", "sub", "none"], {"default": "add"}),
                "modifier_seed_3": ("INT", {"default": 2, "min": 0, "max": 0xffffffffffffffff}),
            },
        }

    RETURN_TYPES = ("INT", "INT", "INT",)
    RETURN_NAMES = ("seed_1", "seed_2", "seed_3",)
    FUNCTION = "modify_seed"
    CATEGORY = "Ayaori/Utility"
    OUTPUT_NODE = True

    @staticmethod
    def _apply(seed, action, value):
        MAX_SEED = AyaoriMultiSeed.MAX_SEED
        if action == "add":
            s = seed + value
        elif action == "sub":
            s = seed - value
        else:
            s = seed
        if s > MAX_SEED:
            s = s % MAX_SEED
        elif s < 0:
            s = MAX_SEED + (s % MAX_SEED)
        return s

    def modify_seed(self, seed, action_1, modifier_seed_1, action_2, modifier_seed_2, action_3, modifier_seed_3):
        s1 = self._apply(seed, action_1, modifier_seed_1)
        s2 = self._apply(seed, action_2, modifier_seed_2)
        s3 = self._apply(seed, action_3, modifier_seed_3)

        return {
            "ui": {"text": [str(s1), str(s2), str(s3)]},
            "result": (s1, s2, s3,)
        }

class AyaoriText:
    @classmethod
    def INPUT_TYPES(s):
        return {"required": {"text": ("STRING", {"multiline": True, "default": ""})}}

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("text",)
    FUNCTION = "clean_text"
    CATEGORY = "Ayaori/Utility"

    def clean_text(self, text):
        cleaned = clean_text_delimiters(text)
        return (cleaned,)

class AyaoriTextConcat:
    @classmethod
    def INPUT_TYPES(s):
        return {
            "required": {},
            "optional": {
                "text1": ("STRING", {"forceInput": True}),
                "text2": ("STRING", {"forceInput": True}),
                "text3": ("STRING", {"forceInput": True}),
            }
        }

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("STRING",)
    FUNCTION = "concat_text"
    CATEGORY = "Ayaori/Utility"

    def concat_text(self, text1="", text2="", text3=""):
        parts = []
        for t in [text1, text2, text3]:
            if t is not None and isinstance(t, str) and t.strip() != "":
                parts.append(t.strip())
        combined = ", ".join(parts)
        cleaned = clean_text_delimiters(combined)
        return (cleaned,)

# 2の53乗−1。これより大きい整数はブラウザの数で正しく表せない
SET_VALUE_LIMIT = 9007199254740991

class AyaoriValueByBoolean:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "boolean": ("BOOLEAN", {"default": True, "forceInput": True}),
                # 欄の値はブラウザで丸められるため、±(2の53乗−1)に狭める
                "value_if_true": ("FLOAT", {"default": 1.0, "min": -SET_VALUE_LIMIT, "max": SET_VALUE_LIMIT, "step": 0.01}),
                "value_if_false": ("FLOAT", {"default": 0.0, "min": -SET_VALUE_LIMIT, "max": SET_VALUE_LIMIT, "step": 0.01}),
            }
        }

    RETURN_TYPES = ("INT", "FLOAT", "STRING")
    RETURN_NAMES = ("INT", "FLOAT", "STRING")
    OUTPUT_TOOLTIPS = (
        "The value with the fractional part dropped (rounded toward zero: 1.9 becomes 1, -1.5 becomes -1).",
        "The value as a number.",
        "The value as text. Whole numbers are written without a decimal point (1, not 1.0).",
    )
    FUNCTION = "set_value"
    CATEGORY = "Ayaori/Conditional"

    def set_value(self, boolean, value_if_true, value_if_false):
        val = float(value_if_true if boolean else value_if_false)
        # INTは0へ向けて切り捨て。STRINGは整数なら小数点を付けない（-0.0も"0"）
        text = str(int(val)) if val.is_integer() else repr(val)
        return (int(val), val, text)

class AyaoriCompareValue:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "value": (any_type, {"forceInput": True}),
                "compare_value": ("FLOAT", {"default": 1.0, "min": -18446744073709551615, "max": 18446744073709551615, "step": 0.01}),
                "operator": (["==", "!=", ">", "<", ">=", "<="], {"default": "=="}),
            }
        }
    
    RETURN_TYPES = ("BOOLEAN",)
    RETURN_NAMES = ("BOOLEAN",)
    FUNCTION = "convert"
    CATEGORY = "Ayaori/Conditional"
    
    def convert(self, value, compare_value, operator):
        def to_float(v):
            if isinstance(v, (int, float)):
                return float(v)
            if isinstance(v, torch.Tensor):
                try:
                    return float(v.item())
                except:
                    pass
            try:
                return float(str(v).strip())
            except:
                return 0.0

        val = to_float(value)
        comp = to_float(compare_value)

        if operator == "==":
            res = abs(val - comp) < 1e-9
        elif operator == "!=":
            res = abs(val - comp) >= 1e-9
        elif operator == ">":
            res = val > comp
        elif operator == "<":
            res = val < comp
        elif operator == ">=":
            res = val >= comp
        elif operator == "<=":
            res = val <= comp
        else:
            res = False
            
        return (res,)


class AyaoriShowAnything:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "value": (any_type, {}),
            }
        }
    
    RETURN_TYPES = (any_type,)
    RETURN_NAMES = ("value",)
    FUNCTION = "show_value"
    CATEGORY = "Ayaori/Utility"
    OUTPUT_NODE = True
    
    def show_value(self, value):
        text = str(value)
        return {"ui": {"text": [text]}, "result": (value,)}

class AyaoriList:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "text": ("STRING", {"multiline": True, "dynamicPrompts": False}),
            }
        }
    
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("list_text",)
    FUNCTION = "process_list"
    CATEGORY = "Ayaori/Utility"
    OUTPUT_NODE = True
    
    def process_list(self, text):
        # Strip comments from the entire text first
        cleaned_input = strip_comments(text)
        
        segments = re.split(r'(?:\r?\n)+---\s*(?:\r?\n)+', cleaned_input)
        segments = [s.strip() for s in segments if s.strip()]
        
        count = 0
        valid_indices = []
        rebuilt_segments = []
        for seg in segments:
            match = re.match(r'^(\d+)\s*:(?:\r?\n)?(.*)$', seg, flags=re.DOTALL)
            if match:
                count += 1
                idx = match.group(1)
                content = match.group(2).strip()
                # Clean text delimiters on each segment's content
                content = clean_text_delimiters(content)
                valid_indices.append(idx)
                rebuilt_segments.append(f"{idx}:\n{content}")
            else:
                rebuilt_segments.append(seg)
        
        cleaned_text = "\n---\n".join(rebuilt_segments)
        
        info_str = f"Found {count} list items: {', '.join(valid_indices)}" if count > 0 else "No valid list items found."
        
        return {"ui": {"list_status": [info_str]}, "result": (cleaned_text,)}

class AyaoriListExtractor:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "list_text": ("STRING", {"forceInput": True}),
                "List_Number": ("INT", {"default": 1, "min": 1, "max": 9999, "step": 1}),
                "Random_List": ("BOOLEAN", {"default": False, "label_on": "Random", "label_off": "Manual"}),
                "ignore_numbers": ("STRING", {"default": "", "multiline": False}),
                "seed": ("INT", {"default": 0, "min": 0, "max": 0xffffffffffffffff, "control_after_generate": True}),
                "output_lora": ("BOOLEAN", {"default": False, "label_on": "Output LoRA Stack", "label_off": "No LoRA Output"}),
                "display_status": ("STRING", {"multiline": False, "default": ""}),
            }
        }
    
    RETURN_TYPES = ("STRING", "LORA_STACK")
    RETURN_NAMES = ("list_text", "lora_stack")
    FUNCTION = "extract_item"
    CATEGORY = "Ayaori/Utility"
    OUTPUT_NODE = True
    
    def extract_item(self, list_text, List_Number, Random_List, ignore_numbers, seed, output_lora, display_status=""):
        import random
        import re

        segments = re.split(r'(?:\r?\n)+---\s*(?:\r?\n)+', list_text)
        segments = [s.strip() for s in segments if s.strip()]

        # Build valid item list
        valid_items = []
        for seg in segments:
            match = re.match(r'^(\d+)\s*:(?:\r?\n)?(.*)$', seg, flags=re.DOTALL)
            if match:
                valid_items.append((int(match.group(1)), match.group(2).strip()))

        total_count = len(valid_items)

        if total_count == 0:
            status = "No valid list items found."
            return {"ui": {"list_extractor_status": [status]}, "result": ("", [])}

        # Parse ignore_numbers
        ignored_nums = set()
        if ignore_numbers and ignore_numbers.strip():
            for part in ignore_numbers.split(","):
                part = part.strip()
                if part.isdigit():
                    ignored_nums.add(int(part))

        # Determine which item to select
        if Random_List and total_count > 0:
            eligible_items = [item for item in valid_items if item[0] not in ignored_nums]
            # Failsafe: if all items are excluded, use full list
            if not eligible_items:
                eligible_items = valid_items
            rng = random.Random(seed ^ 0xA5C6E1F0)
            selected_idx = rng.randint(0, len(eligible_items) - 1)
            selected_num = eligible_items[selected_idx][0]
            selected_text = eligible_items[selected_idx][1]
        else:
            # Find the item matching List_Number
            selected_text = ""
            selected_num = List_Number
            for num, text in valid_items:
                if num == List_Number:
                    selected_text = text
                    break
        
        # LoRA extraction from selected text
        # <lora:...> 構文はスイッチの状態に関わらず必ずテキストから除去する。
        # (構文を残すと下流の AyaoriPromptServer 等が再抽出してしまい、
        #  No LoRA Output でも LoRA が適用される抜け道になるため)
        lora_stack = []
        cut_lora_count = 0
        cleaned_text = selected_text

        if selected_text:
            # 構文判定・path 解決・除去跡の separator 整理は v2 の共有処理が担当する。
            # 旧実装だけが受理した comma 区切り strength (<lora:Name:1.0,0.8>) と
            # model/clip を超える余剰 field は無効 block となり、stack へ載らず
            # 本文から除去される。colon 形式への自動修復や先頭 field だけの採用は
            # 行わない。未閉鎖の <lora: は通常本文として残す。
            from ..shared.lora import LORA_MODE_RUNTIME, extract_loras
            from ..shared.text import DEFAULT_DELIMITER

            # このノードはConfigを受け取らないため、promptの区切りの既定値（", "）を使う
            delimiter = DEFAULT_DELIMITER
            try:
                available = folder_paths.get_filename_list("loras")
            except Exception:
                available = []

            # Runtime mode: 有効・無効を問わず閉じた block を本文から除去し、
            # 有効 block だけを入力順で stack にする。Server の Runtime 経路と
            # 同じ共有実装を使うため、判定・path 解決・separator 整理が
            # consumer ごとに分岐しない。
            extraction = extract_loras(selected_text, delimiter, available,
                                       mode=LORA_MODE_RUNTIME)

            if extraction.removed_regions:
                if output_lora:
                    lora_stack.extend(extraction.stack)
                else:
                    # No LoRA Output: スタックには載せず構文除去のみ (完全カット)
                    cut_lora_count = len(extraction.entries)

                cleaned_text = extraction.text.strip()

        status = f"List #{selected_num} / {total_count}"
        details = []
        if Random_List:
            detail = f"Random | Seed: {seed}"
            active_ignored = ignored_nums & {item[0] for item in valid_items}
            if active_ignored:
                if len(active_ignored) <= 5:
                    detail += f" | Ignore: {','.join(str(n) for n in sorted(active_ignored))}"
                else:
                    detail += f" | Ignore: {len(active_ignored)} items"
            details.append(detail)
        if lora_stack:
            details.append(f"LoRA: {len(lora_stack)}")
        elif cut_lora_count:
            details.append(f"LoRA: cut ({cut_lora_count})")
        if details:
            status += "\n" + " | ".join(details)
        
        return {"ui": {"list_extractor_status": [status]}, "result": (cleaned_text, lora_stack)}
    
    def _resolve_lora_path(self, lora_name):
        return resolve_lora_path(lora_name)

def resolve_lora_path(lora_name):
        """Resolve a bare LoRA name to its relative path within ComfyUI's lora folders.
        Always returns a relative path (not absolute) for compatibility with LoraManager."""
        # LoRA files can contain '.' in their name (e.g. "my.char.v2"), so we must
        # only treat known model extensions as extensions — never split on arbitrary '.'.
        known_exts = (".safetensors", ".pt", ".ckpt", ".bin")

        def _strip_lora_ext(name):
            lower = name.lower()
            for ext in known_exts:
                if lower.endswith(ext):
                    return name[: -len(ext)]
            return name

        try:
            all_loras = folder_paths.get_filename_list("loras")
            normalized = lora_name.replace("\\", "/")

            result = None
            # Try exact match first (handles already-resolved full relative paths)
            if lora_name in all_loras:
                result = lora_name
            elif normalized in all_loras:
                result = normalized

            if result is None:
                # Try matching with common extensions (both original and normalized)
                for ext in [".safetensors", ".pt", ".ckpt", ".bin"]:
                    candidate = lora_name + ext
                    if candidate in all_loras:
                        result = candidate
                        break
                    candidate_n = normalized + ext
                    if candidate_n != candidate and candidate_n in all_loras:
                        result = candidate_n
                        break

            if result is None:
                # Try matching by basename (for loras in subdirectories)
                bare_name = _strip_lora_ext(os.path.basename(lora_name))
                for lora_path in all_loras:
                    lora_basename = _strip_lora_ext(os.path.basename(lora_path))
                    if lora_basename == bare_name:
                        result = lora_path
                        break

            if result is None:
                # No match found: append default extension unless a known one is already present
                if _strip_lora_ext(lora_name) == lora_name:
                    return lora_name + ".safetensors"
                return lora_name

            # Ensure result is always a relative path, never absolute
            if os.path.isabs(result):
                try:
                    lora_dirs = folder_paths.get_folder_paths("loras")
                    for lora_dir in lora_dirs:
                        if result.startswith(lora_dir):
                            return os.path.relpath(result, lora_dir).replace("\\", "/")
                except Exception:
                    pass
                return os.path.basename(result)

            return result
        except Exception:
            return lora_name

class AyaoriWireBreaker:
    """ワイヤー途中に挟んで接続を遮断するスイッチノード。
    input_1〜2 / output_1〜2 の2系統を単一の switch / off_mode で一括遮断できる
    （例: checkpoint の model + clip、AyaoriListExtractor の list_text + lora_stack）。
    OFF 時の動作は off_mode で選択:
      - Stop Downstream: ExecutionBlocker を出力し、下流の実行をサイレントに停止する
      - Stop Output Value: JS 側がキュー時に下流入力を各ノード自身のウィジェット値へ差し替える
        （未接続と同じ状態を再現。下流は実行される。ウィジェット化されていない
        required ピンは差し替え不能のためパススルーにフォールバック）"""
    NUM_WIRES = 2

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "switch": ("BOOLEAN", {"default": True, "label_on": "Pass", "label_off": "Stop"}),
                "off_mode": (["Stop Downstream", "Stop Output Value"], {
                    "default": "Stop Downstream",
                    "tooltip": "Stop Downstream: next nodes don't run. "
                               "Stop Output Value: next nodes run without this value."}),
            },
            "optional": {
                **{f"input_{i}": (any_type, {"lazy": True}) for i in range(1, cls.NUM_WIRES + 1)},
            }
        }

    RETURN_TYPES = (any_type,) * NUM_WIRES
    RETURN_NAMES = tuple(f"output_{i}" for i in range(1, NUM_WIRES + 1))
    FUNCTION = "break_wire"
    CATEGORY = "Ayaori/Routing"

    def check_lazy_status(self, switch, off_mode, **kwargs):
        # OFF + Stop Downstream 時は上流の評価自体が不要（本ノードしか消費していなければ上流も実行されない）
        if not switch and off_mode == "Stop Downstream":
            return []
        # 未接続の入力は kwargs に存在しない。存在しない名前を要求すると
        # NodeInputError になるため、接続済み（kwargs に存在する）入力のみ要求する
        return [f"input_{i}" for i in range(1, self.NUM_WIRES + 1) if f"input_{i}" in kwargs]

    def break_wire(self, switch, off_mode, **kwargs):
        if not switch and off_mode == "Stop Downstream":
            from comfy_execution.graph_utils import ExecutionBlocker
            return tuple(ExecutionBlocker(None) for _ in range(self.NUM_WIRES))
        # ON、または OFF + Stop Output Value（JS が差し替え済みなら本ノードは孤立して実行されない。
        # required ピン等で差し替えできなかった接続へのフォールバックとしてパススルー）
        return tuple(kwargs.get(f"input_{i}") for i in range(1, self.NUM_WIRES + 1))

