import importlib
import logging

# API routeの登録。今までどおりrootで読み、失敗はそのまま上へ伝わる（読めなければ製品全体が読めない）
from .core import api
from ._group_manifest import GROUP_MODULES

# ノードはグループ（Core、Extensions、Utilities）ごとのmoduleで登録する。
# Coreから順に読み、Coreの失敗は上へ伝える。ExtensionsとUtilitiesは、読めない時やmappingが不正な時に
# そのグループだけを登録せず、原因をERRORのlogに出して残りを読む（1件でも登録すると部分登録になるので、
# 両方のmappingを検証してから統合する）。
_logger = logging.getLogger(__name__)
_GROUP_ORDER = ("core", "extensions", "utilities")

NODE_CLASS_MAPPINGS = {}
NODE_DISPLAY_NAME_MAPPINGS = {}


def _group_mappings(module):
    classes = getattr(module, "NODE_CLASS_MAPPINGS", None)
    shown = getattr(module, "NODE_DISPLAY_NAME_MAPPINGS", None)
    if not isinstance(classes, dict) or not isinstance(shown, dict):
        raise TypeError("NODE_CLASS_MAPPINGS and NODE_DISPLAY_NAME_MAPPINGS must both be dicts")
    unmatched = sorted(set(classes) ^ set(shown))
    if unmatched:
        raise ValueError("NODE_CLASS_MAPPINGS and NODE_DISPLAY_NAME_MAPPINGS have different keys: "
                         + ", ".join(unmatched))
    taken = sorted(set(classes) & set(NODE_CLASS_MAPPINGS))
    if taken:
        raise ValueError("already registered by another group: " + ", ".join(taken))
    return classes, shown


for _group in _GROUP_ORDER:
    try:
        _classes, _shown = _group_mappings(importlib.import_module(GROUP_MODULES[_group], __name__))
    except Exception as _exc:
        if _group == "core":
            raise
        # loggerの名前（このpackageの名前）で出どころが分かるので、文にノードパックの名前は入れない
        _logger.error("the %s group was not loaded: %s: %s", _group, type(_exc).__name__, _exc)
        continue
    NODE_CLASS_MAPPINGS.update(_classes)
    NODE_DISPLAY_NAME_MAPPINGS.update(_shown)

WEB_DIRECTORY = "./web"

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY"]
