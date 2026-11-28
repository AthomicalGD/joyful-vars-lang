"""Tabela de símbolos: types, funções, variáveis e escopos."""
from . import types as T

BUILTINS = {
    "enter", "out", "outline", "len", "toint", "tofp", "tostr", "tochr",
    "abs", "sqrt", "bxor", "substr",
}


class VarSymbol:
    """Variável, parâmetro ou atributo.

    kind: 'global' | 'local' | 'param' | 'attr'
    arr_size: tamanho constante de vetores globais e atributos (armazenados inline);
              None para vetores locais (alocados em tempo de execução) e parâmetros.
    const: valor constante (Python) de globais e atributos, quando conhecido.
    """

    def __init__(self, name, type_, kind, fixed=False, ctx=None):
        self.name = name
        self.type = type_
        self.kind = kind
        self.fixed = fixed
        self.ctx = ctx
        self.arr_size = None
        self.const = None
        self.index = None      # posição do atributo na struct
        self.owner = None      # TypeInfo do atributo

    def __repr__(self):
        return f"<{self.kind} {self.type} {self.name}>"


class FuncInfo:
    """Função ou método. `params`: lista de VarSymbol (kind 'param')."""

    def __init__(self, name, ctx, owner=None, has_own=False):
        self.name = name
        self.ctx = ctx
        self.owner = owner      # TypeInfo, para métodos
        self.has_own = has_own
        self.params = []
        self.ret = T.NIL

    @property
    def is_method(self):
        return self.owner is not None

    @property
    def display(self):
        return f"{self.owner.name}.{self.name}" if self.owner else self.name


class TypeInfo:
    def __init__(self, name, ctx):
        self.name = name
        self.ctx = ctx
        self.attrs = {}       # nome -> VarSymbol (ordem de declaração)
        self.methods = {}     # nome -> FuncInfo
        self.struct = T.Struct(self)


class SymbolTable:
    def __init__(self):
        self.types = {}       # nome -> TypeInfo
        self.funcs = {}       # nome -> FuncInfo
        self.globals_ = []    # VarSymbol globais, na ordem do arquivo


class Scope:
    def __init__(self, parent=None, kind="block"):
        self.parent = parent
        self.kind = kind          # 'global' | 'attrs' | 'block'
        self.names = {}

    def declare(self, sym):
        if sym.name in self.names:
            return False
        self.names[sym.name] = sym
        return True

    def lookup(self, name):
        s = self
        while s is not None:
            if name in s.names:
                return s.names[name]
            s = s.parent
        return None
