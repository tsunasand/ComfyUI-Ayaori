"""Utilitiesグループのノード登録。
CoreにもExtensionsにも依存しない。読めなくてもCoreとExtensionsは登録される（rootの`__init__.py`）。"""
from .utility_nodes import (
    AyaoriLazySwitch4,
    AyaoriLazySwitch3x3,
    AyaoriLazySwitch2x3,
    AyaoriMultiSeed,
    AyaoriTextCleaner,
    AyaoriTextConcat,
    AyaoriValueByBoolean,
    AyaoriCompareValue,
    AyaoriShowAnything,
    AyaoriList,
    AyaoriListExtractor,
    AyaoriWireBreaker
)

NODE_CLASS_MAPPINGS = {
    "AyaoriLazySwitch4": AyaoriLazySwitch4,
    "AyaoriLazySwitch3x3": AyaoriLazySwitch3x3,
    "AyaoriLazySwitch2x3": AyaoriLazySwitch2x3,
    "AyaoriMultiSeed": AyaoriMultiSeed,
    "AyaoriTextCleaner": AyaoriTextCleaner,
    "AyaoriTextConcat": AyaoriTextConcat,
    "AyaoriValueByBoolean": AyaoriValueByBoolean,
    "AyaoriCompareValue": AyaoriCompareValue,
    "AyaoriShowAnything": AyaoriShowAnything,
    "AyaoriList": AyaoriList,
    "AyaoriListExtractor": AyaoriListExtractor,
    "AyaoriWireBreaker": AyaoriWireBreaker
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "AyaoriLazySwitch4": "Ayaori Lazy Switch 4",
    "AyaoriLazySwitch3x3": "Ayaori Lazy Switch 3x3",
    "AyaoriLazySwitch2x3": "Ayaori Lazy Switch 2x3",
    "AyaoriMultiSeed": "Ayaori Multi Seed",
    "AyaoriTextCleaner": "Ayaori Text Cleaner",
    "AyaoriTextConcat": "Ayaori Text Concat",
    "AyaoriValueByBoolean": "Ayaori If Value",
    "AyaoriCompareValue": "Ayaori Compare Value",
    "AyaoriShowAnything": "Ayaori Show Anything",
    "AyaoriList": "Ayaori List",
    "AyaoriListExtractor": "Ayaori List Extractor",
    "AyaoriWireBreaker": "Ayaori Wire Breaker"
}
