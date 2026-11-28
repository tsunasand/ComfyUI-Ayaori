"""グループごとの登録moduleの対応表。

rootの`__init__.py`とtestが読む。このfileは定数だけを持ち、読んでも何も起こさない。
値は製品rootのpackageからのドット付き相対module名で、各moduleは自分のグループの
`NODE_CLASS_MAPPINGS`と`NODE_DISPLAY_NAME_MAPPINGS`を公開する。
"""

GROUP_MODULES = {
    "core": ".core.nodes",
    "extensions": ".extensions.nodes",
    "utilities": ".utilities.nodes",
}
