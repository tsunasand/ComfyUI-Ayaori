"""Extensionsグループのノード登録。
Coreのpipe等を使う。読めなくてもCoreとUtilitiesは登録される（rootの`__init__.py`）。"""
from .pipe_nodes import (
    AyaoriPromptReceiver,
    AyaoriSettingsReceiver,
)
from .universal_loader import AyaoriUniversalLoader
from .lora_loader import AyaoriLoraLoader
from .image_nodes import (
    AyaoriScaleCalc,
    AyaoriImageSaver,
    AyaoriSizeSelector
)

NODE_CLASS_MAPPINGS = {
    "AyaoriPromptReceiver": AyaoriPromptReceiver,
    "AyaoriScaleCalc": AyaoriScaleCalc,
    "AyaoriImageSaver": AyaoriImageSaver,
    "AyaoriSizeSelector": AyaoriSizeSelector,
    "AyaoriUniversalLoader": AyaoriUniversalLoader,
    "AyaoriLoraLoader": AyaoriLoraLoader,
    "AyaoriSettingsReceiver": AyaoriSettingsReceiver,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "AyaoriPromptReceiver": "Ayaori Prompt Receiver",
    "AyaoriScaleCalc": "Ayaori Scale Calc",
    "AyaoriImageSaver": "Ayaori Image Saver",
    "AyaoriSizeSelector": "Ayaori Size Selector",
    "AyaoriUniversalLoader": "Ayaori Universal Loader",
    "AyaoriLoraLoader": "Ayaori LoRA Loader",
    "AyaoriSettingsReceiver": "Ayaori Settings Receiver",
}
