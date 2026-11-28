"""Coreグループのノード登録。
Coreが読めないと製品全体が読めない扱い（rootの`__init__.py`）。"""
from .profile_nodes import (
    AyaoriControlCenter,
    AyaoriProfileSelector,
    AyaoriPromptServer
)
from .prompt_extractor import AyaoriPromptExtractor

NODE_CLASS_MAPPINGS = {
    "AyaoriControlCenter": AyaoriControlCenter,
    "AyaoriPromptServer": AyaoriPromptServer,
    "AyaoriPromptExtractor": AyaoriPromptExtractor,
    "AyaoriProfileSelector": AyaoriProfileSelector,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "AyaoriControlCenter": "Ayaori Control Center",
    "AyaoriPromptServer": "Ayaori Prompt Server",
    "AyaoriPromptExtractor": "Ayaori Prompt Extractor",
    "AyaoriProfileSelector": "Ayaori Profile Selector",
}
