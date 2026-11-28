"""Coreグループのノード登録。
Coreが読めないと製品全体が読めない扱い（rootの`__init__.py`）。"""
from .profile_nodes import (
    AyaoriProfileManager,
    AyaoriProfileSelector,
    AyaoriPromptServer
)
from .prompt_extractor import AyaoriPromptExtractor

NODE_CLASS_MAPPINGS = {
    "AyaoriProfileManager": AyaoriProfileManager,
    "AyaoriPromptServer": AyaoriPromptServer,
    "AyaoriPromptExtractor": AyaoriPromptExtractor,
    "AyaoriProfileSelector": AyaoriProfileSelector,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "AyaoriProfileManager": "Ayaori Profile Manager",
    "AyaoriPromptServer": "Ayaori Prompt Server",
    "AyaoriPromptExtractor": "Ayaori Prompt Extractor",
    "AyaoriProfileSelector": "Ayaori Profile Selector",
}
