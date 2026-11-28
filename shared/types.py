"""どの型の接続も受ける入出力の型（ExtensionsとUtilitiesが使う）。"""


class AnyType(str):
    def __ne__(self, __value: object) -> bool: return False

any_type = AnyType("*")
