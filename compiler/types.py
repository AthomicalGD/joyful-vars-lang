"""Representação dos tipos da linguagem."""


class Type:
    is_basic = False
    is_arr = False
    is_struct = False
    is_nil = False

    def __ne__(self, other):
        return not self == other


class Basic(Type):
    is_basic = True

    def __init__(self, name):
        self.name = name

    def __eq__(self, other):
        return isinstance(other, Basic) and other.name == self.name

    def __hash__(self):
        return hash(("basic", self.name))

    def __repr__(self):
        return self.name


class Nil(Type):
    is_nil = True

    def __eq__(self, other):
        return isinstance(other, Nil)

    def __hash__(self):
        return hash("nil")

    def __repr__(self):
        return "nil"


class Arr(Type):
    is_arr = True

    def __init__(self, elem):
        self.elem = elem

    def __eq__(self, other):
        return isinstance(other, Arr) and other.elem == self.elem

    def __hash__(self):
        return hash(("arr", self.elem))

    def __repr__(self):
        return f"{self.elem} arr"


class Struct(Type):
    is_struct = True

    def __init__(self, info):
        self.info = info  # symtab.TypeInfo

    @property
    def name(self):
        return self.info.name

    def __eq__(self, other):
        return isinstance(other, Struct) and other.info is self.info

    def __hash__(self):
        return hash(("struct", self.info.name))

    def __repr__(self):
        return self.info.name


INT = Basic("int")
FP = Basic("fp")
STRING = Basic("string")
BOOL = Basic("bool")
CHR = Basic("chr")
NIL = Nil()
ERR = Basic("<erro>")   # tipo de expressões com erro (evita mensagens em cascata)

BASIC_BY_NAME = {"int": INT, "fp": FP, "string": STRING, "bool": BOOL, "chr": CHR}


def is_numeric(t):
    """Tipos que participam de aritmética (chr é promovido para int)."""
    return t in (INT, FP, CHR)


def implicit_ok(src, dst):
    """Conversões implícitas permitidas: int -> fp e chr -> int (e, por cadeia, chr -> fp)."""
    if src == dst:
        return True
    if src == INT and dst == FP:
        return True
    if src == CHR and dst in (INT, FP):
        return True
    return False
