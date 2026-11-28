"""Visitor 1 — coleta.

Registra todos os `type`s e `function`s na tabela de símbolos em duas etapas:
primeiro os nomes (para permitir uso antes da declaração), depois as
assinaturas: atributos (com valores iniciais constantes), métodos e funções.
Também detecta `type` que contém a si mesmo, direta ou indiretamente, e
verifica a função `main`.
"""
from . import types as T
from .consteval import ConstEvaluator, NotConst, convert
from .generated.LangParser import LangParser as P
from .generated.LangVisitor import LangVisitor
from .symtab import BUILTINS, FuncInfo, SymbolTable, TypeInfo, VarSymbol


class Collector(LangVisitor):
    def __init__(self, diag, parse_sub):
        self.diag = diag
        self.parse_sub = parse_sub      # (src, token, offset) -> expr ctx | None
        self.st = SymbolTable()
        self._global_fixed = {}         # nome -> ctx de 'fixed' global (para atributos)
        self._fixed_cache = {}
        self._evaluating = set()

    # ------------------------------------------------------------ entrada
    def run(self, tree):
        tops = tree.topDecl()
        # etapa 1: nomes
        for top in tops:
            if top.typeDecl():
                self._declare_type(top.typeDecl())
            elif top.funcDecl():
                self._declare_func(top.funcDecl())
            else:
                vd = top.varDecl()
                if isinstance(vd, P.ScalarDeclContext) and vd.FIXED() and vd.rhs():
                    self._global_fixed.setdefault(vd.ID().getText(), vd)
        # etapa 2: assinaturas
        for info in self.st.types.values():
            self._type_body(info)
        for f in self.st.funcs.values():
            self._func_signature(f)
        self._check_cycles()
        self._check_main(tree)
        return self.st

    # ------------------------------------------------------------ nomes
    def _name_clash(self, name, tok, what):
        if name in BUILTINS:
            self.diag.error(tok, f"'{name}' é uma função nativa e não pode ser redeclarada")
            return True
        if name in self.st.types:
            self.diag.error(tok, f"{what} '{name}' já declarado como type")
            return True
        if name in self.st.funcs:
            self.diag.error(tok, f"{what} '{name}' já declarado como função")
            return True
        return False

    def _declare_type(self, ctx):
        name = ctx.ID().getText()
        if not self._name_clash(name, ctx.ID().symbol, "type"):
            self.st.types[name] = TypeInfo(name, ctx)

    def _declare_func(self, ctx):
        name = ctx.ID().getText()
        if not self._name_clash(name, ctx.ID().symbol, "função"):
            self.st.funcs[name] = FuncInfo(name, ctx)

    # ------------------------------------------------------------ tipos
    def resolve_type(self, ts):
        """typeSpec -> Type."""
        text = ts.getText()
        if text in T.BASIC_BY_NAME:
            return T.BASIC_BY_NAME[text]
        info = self.st.types.get(text)
        if info is None:
            self.diag.error(ts, f"type '{text}' desconhecido")
            return T.ERR
        return info.struct

    def _const_lookup(self, name):
        """Constantes globais (fixed) acessíveis em inicializadores de atributos."""
        if name in self._fixed_cache:
            return self._fixed_cache[name]
        ctx = self._global_fixed.get(name)
        if ctx is None or name in self._evaluating:
            return None
        self._evaluating.add(name)
        sym = None
        try:
            t = self.resolve_type(ctx.typeSpec())
            if ctx.rhs().expr() is not None:
                vt, v = self.evaluator().eval(ctx.rhs().expr())
                if T.implicit_ok(vt, t):
                    sym = VarSymbol(name, t, "global", fixed=True)
                    sym.const = convert(vt, v, t)
        except NotConst:
            sym = None
        finally:
            self._evaluating.discard(name)
        self._fixed_cache[name] = sym
        return sym

    def evaluator(self):
        return ConstEvaluator(self._const_lookup, self.parse_sub)

    def const_value(self, expr, target, what):
        """Avalia `expr` como constante do tipo `target`; devolve valor ou None."""
        try:
            vt, v = self.evaluator().eval(expr)
        except NotConst as e:
            self.diag.error(e.ctx, f"{what}: {e.msg}")
            return None
        if not T.implicit_ok(vt, target):
            self.diag.error(expr, f"{what}: esperado {target}, encontrado {vt}")
            return None
        return convert(vt, v, target)

    # ------------------------------------------------------------ type
    def _type_body(self, info):
        ctx = info.ctx
        for m in ctx.member():
            if m.attrList():
                for vd in m.attrList().varDecl():
                    self._attribute(info, vd)
        for m in ctx.member():
            if m.methodDecl():
                self._method(info, m.methodDecl())

    def _attribute(self, info, vd):
        name = vd.ID().getText()
        tok = vd.ID().symbol
        if name in info.attrs:
            self.diag.error(tok, f"atributo '{name}' repetido em '{info.name}'")
            return
        base = self.resolve_type(vd.typeSpec())
        fixed = vd.FIXED() is not None
        if isinstance(vd, P.ArrayDeclContext):
            if fixed:
                self.diag.error(vd, "vetores não podem ser fixed")
            sym = VarSymbol(name, T.Arr(base), "attr", fixed=False, ctx=vd)
            size = self.const_value(vd.expr(), T.INT, f"tamanho do vetor '{name}'")
            if size is not None and size <= 0:
                self.diag.error(vd.expr(), f"tamanho do vetor '{name}' deve ser maior que zero")
                size = None
            sym.arr_size = size or 1
        else:
            sym = VarSymbol(name, base, "attr", fixed=fixed, ctx=vd)
            rhs = vd.rhs()
            if rhs is not None:
                if base.is_struct:
                    self.diag.error(rhs, f"atributo '{name}' de type não aceita valor inicial")
                elif rhs.expr() is None:
                    self.diag.error(rhs, f"valor inicial do atributo '{name}' deve ser constante")
                else:
                    sym.const = self.const_value(rhs.expr(), base, f"valor inicial de '{name}'")
            elif fixed:
                self.diag.error(tok, f"constante '{name}' sem valor")
        sym.owner = info
        sym.index = len(info.attrs)
        info.attrs[name] = sym

    def _params(self, f, plist):
        seen = set()
        for p in plist:
            name = p.ID().getText()
            tok = p.ID().symbol
            t = self.resolve_type(p.typeSpec())
            if p.ARR():
                t = T.Arr(t)
            if name in seen:
                self.diag.error(tok, f"parâmetro '{name}' repetido")
                continue
            if name in BUILTINS or name in self.st.funcs or name in self.st.types:
                self.diag.error(tok, f"parâmetro '{name}' não pode ter nome de função ou type")
            seen.add(name)
            f.params.append(VarSymbol(name, t, "param", ctx=p))

    def _ret(self, rt):
        return T.NIL if rt.NIL() else self.resolve_type(rt.typeSpec())

    def _method(self, info, ctx):
        name = ctx.ID().getText()
        tok = ctx.ID().symbol
        if name in info.attrs:
            self.diag.error(tok, f"método '{name}' tem o mesmo nome de um atributo de '{info.name}'")
            return
        if name in info.methods:
            self.diag.error(tok, f"método '{name}' repetido em '{info.name}' (não há sobrecarga)")
            return
        mp = ctx.methodParams()
        has_own = mp is not None and mp.OWN() is not None
        f = FuncInfo(name, ctx, owner=info, has_own=has_own)
        self._params(f, mp.param() if mp else [])
        f.ret = self._ret(ctx.retType())
        info.methods[name] = f

    def _func_signature(self, f):
        ctx = f.ctx
        self._params(f, ctx.params().param() if ctx.params() else [])
        f.ret = self._ret(ctx.retType())

    # ------------------------------------------------------------ ciclos
    def _check_cycles(self):
        WHITE, GRAY, BLACK = 0, 1, 2
        color = {n: WHITE for n in self.st.types}
        reported = set()

        def deps(info):
            for a in info.attrs.values():
                t = a.type.elem if a.type.is_arr else a.type
                if t.is_struct:
                    yield t.info

        def dfs(info, path):
            color[info.name] = GRAY
            path.append(info.name)
            for d in deps(info):
                if color[d.name] == GRAY:
                    cyc = path[path.index(d.name):] + [d.name]
                    key = frozenset(cyc)
                    if key not in reported:
                        reported.add(key)
                        self.diag.error(self.st.types[d.name].ctx.ID().symbol,
                                        f"type '{d.name}' contém a si mesmo ({' -> '.join(cyc)})")
                elif color[d.name] == WHITE:
                    dfs(d, path)
            path.pop()
            color[info.name] = BLACK

        for info in self.st.types.values():
            if color[info.name] == WHITE:
                dfs(info, [])

    # ------------------------------------------------------------ main
    def _check_main(self, tree):
        f = self.st.funcs.get("main")
        if f is None:
            self.diag.error(None, "o programa não tem 'function main() returns nil'")
            return
        if f.params:
            self.diag.error(f.ctx.ID().symbol, "'main' não recebe parâmetros")
        if f.ret not in (T.NIL, T.INT):
            self.diag.error(f.ctx.retType(), "'main' deve retornar nil ou int")
