"""Análise do código-fonte para o editor (usada pelo servidor LSP, jvl_lsp.py).

Roda as fases de análise do compilador (parse, visitor 1 e visitor 2), sem gerar
código, e monta um índice com cada ocorrência de nome no arquivo:

  * a declaração ou o uso de variáveis, parâmetros, atributos e constantes;
  * chamadas de funções, métodos e nativas;
  * nomes de type.

Cada ocorrência aponta para o símbolo da tabela de símbolos. Com isso o editor
mostra detalhes ao passar o mouse (hover), vai para a definição (F12) e lista os
símbolos do arquivo. Os erros de compilação viram diagnósticos com linha e coluna.

Linhas e colunas aqui seguem o ANTLR: linha a partir de 1, coluna a partir de 0.
"""
import re

from . import types as T
from .collect import Collector
from .errors import CompileError, Diagnostics
from .generated.LangParser import LangParser as P
from .parsing import parse_expr, parse_program
from .semantic import Analyzer
from .symtab import BUILTINS, FuncInfo, TypeInfo, VarSymbol

# ------------------------------------------------------------------ nativas
BUILTIN_DOCS = {
    "enter": ("enter() -> tipo do alvo",
              "Lê uma linha da entrada padrão e converte para o tipo da variável que recebe "
              "o valor (`int n = enter()`). Fora de atribuição, devolve `string`."),
    "out": ("out(x)", "Imprime `x` (qualquer tipo básico) sem quebra de linha."),
    "outline": ("outline(x)", "Imprime `x` e quebra a linha. Sem argumento, só quebra a linha."),
    "len": ("len(x) -> int", "Número de caracteres de uma `string` ou de elementos de um vetor."),
    "toint": ("toint(x) -> int", "Converte `fp` (truncando), `string` ou `chr` para `int`."),
    "tofp": ("tofp(x) -> fp", "Converte `int` ou `string` para `fp`."),
    "tostr": ("tostr(x) -> string", "Converte qualquer tipo básico para texto."),
    "tochr": ("tochr(x) -> chr", "Caractere cujo código é o `int` `x`."),
    "abs": ("abs(x) -> int | fp", "Valor absoluto; devolve o mesmo tipo do argumento."),
    "sqrt": ("sqrt(x) -> fp", "Raiz quadrada."),
    "bxor": ("bxor(a, b) -> int", "OU exclusivo bit a bit entre dois `int`."),
    "substr": ("substr(s, i, n) -> string", "`n` caracteres de `s` a partir da posição `i`."),
}

_MSG = re.compile(r"^erro (\S+?)(?: na linha (\d+), coluna (\d+))?: (.*)$", re.S)


class Problem:
    """Erro de compilação com posição (linha a partir de 1, coluna a partir de 0)."""

    def __init__(self, kind, line, col, message):
        self.kind, self.line, self.col, self.message = kind, line, col, message

    def __repr__(self):
        return f"<{self.kind} {self.line}:{self.col} {self.message}>"


def parse_problem(text):
    m = _MSG.match(text)
    if not m:
        return Problem("erro", 1, 0, text)
    kind, line, col, msg = m.groups()
    if line is None:
        return Problem(kind, 1, 0, msg)
    return Problem(kind, int(line), int(col) - 1, msg)


class Occurrence:
    def __init__(self, line, col, name, target, is_decl=False):
        self.line, self.col, self.name = line, col, name
        self.target = target          # VarSymbol | FuncInfo | TypeInfo | str (nativa)
        self.is_decl = is_decl

    @property
    def end(self):
        return self.col + len(self.name)


class Analysis:
    """Resultado da análise de um arquivo."""

    def __init__(self, text):
        self.text = text
        self.lines = text.split("\n")
        self.problems = []
        self.symtab = None
        self.ann = None
        self.occurrences = []
        self.ok = False               # chegou até o visitor 2

    # ------------------------------------------------------------ consultas
    def at(self, line, col):
        """Ocorrência de nome que cobre (linha, coluna), ou None."""
        best = None
        for o in self.occurrences:
            if o.line == line and o.col <= col < o.end:
                if best is None or o.is_decl < best.is_decl:
                    best = o
        return best

    def hover(self, line, col):
        o = self.at(line, col)
        return None if o is None else describe(o.target, self)

    def definition(self, line, col):
        """(linha, coluna, tamanho) do nome na declaração, ou None."""
        o = self.at(line, col)
        if o is None:
            return None
        return decl_position(o.target)

    def symbols(self):
        """Funções, types (com membros) e globais, para a lista de símbolos do arquivo."""
        out = []
        if self.symtab is None:
            return out
        for info in self.symtab.types.values():
            kids = [(a.name, "attr", decl_position(a)) for a in info.attrs.values()]
            kids += [(m.name, "method", decl_position(m)) for m in info.methods.values()]
            out.append((info.name, "type", decl_position(info), kids))
        for f in self.symtab.funcs.values():
            out.append((f.name, "function", decl_position(f), []))
        for g in self.symtab.globals_:
            out.append((g.name, "constant" if g.fixed else "variable", decl_position(g), []))
        return [s for s in out if s[2] is not None]


# ------------------------------------------------------------------ análise
def analyze(text):
    """Analisa `text`. Nunca levanta exceção: problemas ficam em `problems`."""
    res = Analysis(text)
    diag = Diagnostics(None)
    try:
        tree, names = parse_program(text, diag)
    except CompileError:
        res.problems = [parse_problem(m) for m in diag.errors]
        return res

    def parse_sub(src, tok, offset):
        return parse_expr(src, diag, names, tok.line, tok.column + offset)

    try:
        symtab = Collector(diag, parse_sub).run(tree)
        res.symtab = symtab
        ann = Analyzer(diag, symtab, names).run(tree)
        res.ann = ann
        res.ok = True
    except CompileError:
        pass
    except Exception as e:   # análise de código muito quebrado: mantém o que já tem
        diag.errors.append(f"erro interno do analisador: {e}")
    res.problems = [parse_problem(m) for m in diag.errors]
    if res.symtab is not None:
        _index(res, tree)
    return res


def _tok_occ(res, tok, target, is_decl=False):
    if tok is None or target is None:
        return
    res.occurrences.append(Occurrence(tok.line, tok.column, tok.text, target, is_decl))


def _name_token(callee):
    """Token do nome chamado em `f(...)` ou `obj.m(...)`."""
    if isinstance(callee, P.PrimaryExprContext) and isinstance(callee.primary(), P.IdRefContext):
        return callee.start
    if isinstance(callee, P.MemberExprContext):
        return callee.ID().symbol
    return None


def _index(res, tree):
    st, ann = res.symtab, res.ann
    # declarações vindas da tabela de símbolos (visitor 1)
    for info in st.types.values():
        _tok_occ(res, info.ctx.ID().symbol, info, True)
        for a in info.attrs.values():
            _tok_occ(res, a.ctx.ID().symbol, a, True)
        for m in info.methods.values():
            _tok_occ(res, m.ctx.ID().symbol, m, True)
            for p in m.params:
                _tok_occ(res, p.ctx.ID().symbol, p, True)
    for f in st.funcs.values():
        _tok_occ(res, f.ctx.ID().symbol, f, True)
        for p in f.params:
            _tok_occ(res, p.ctx.ID().symbol, p, True)
    # nomes de type usados como tipo (int x, Conta c, Conta arr v = 3 ...)
    for ts in _walk(tree, P.TypeSpecContext):
        if ts.ID() is not None and ts.ID().getText() in st.types:
            _tok_occ(res, ts.ID().symbol, st.types[ts.ID().getText()])
    if ann is None:
        return
    # declarações de variáveis (globais e locais)
    for vd, sym in ann.decl.items():
        _tok_occ(res, vd.ID().symbol, sym, True)
    # usos em expressões (inclui trechos reparseados: interpolação, chamadas sem parênteses)
    for ctx, sym in ann.sym.items():
        tok = ctx.ID().symbol if isinstance(ctx, P.MemberExprContext) else ctx.start
        _tok_occ(res, tok, sym)
    # lados esquerdos de atribuição
    for lv, (base, steps) in ann.lv.items():
        if isinstance(base, VarSymbol):
            _tok_occ(res, lv.start, base)
        attrs = iter(s[1] for s in steps if s[0] == "attr")
        for suf in lv.lvalueSuffix():
            if suf.ID() is not None:
                _tok_occ(res, suf.ID().symbol, next(attrs, None))
    # chamadas
    for ctx, info in ann.call.items():
        callee = ctx.expr() if isinstance(ctx, P.CallExprContext) else ann.callee.get(ctx)
        tok = _name_token(callee) if callee is not None else None
        target = info.name if info.kind == "builtin" else info.func
        _tok_occ(res, tok, target)


def _walk(node, cls):
    stack = [node]
    while stack:
        n = stack.pop()
        if isinstance(n, cls):
            yield n
        for i in range(getattr(n, "getChildCount", lambda: 0)()):
            stack.append(n.getChild(i))


# ------------------------------------------------------------------ textos
def decl_position(target):
    if isinstance(target, (TypeInfo, FuncInfo)):
        tok = target.ctx.ID().symbol
    elif isinstance(target, VarSymbol) and target.ctx is not None:
        tok = target.ctx.ID().symbol
    else:
        return None
    return tok.line, tok.column, len(tok.text)


def _type_text(t):
    return str(t)


def signature(f):
    params = ["own"] if f.has_own else []
    params += [f"{p.type.elem} arr {p.name}" if p.type.is_arr else f"{p.type} {p.name}"
               for p in f.params]
    head = f"method {f.owner.name}.{f.name}" if f.is_method else f"function {f.name}"
    return f"{head}({', '.join(params)}) returns {f.ret}"


def _var_decl_text(sym):
    t = sym.type
    text = f"{t.elem} arr {sym.name}" if t.is_arr else f"{t} {sym.name}"
    if sym.fixed:
        text = "fixed " + text
    if t.is_arr and sym.arr_size is not None:
        text += f" = {sym.arr_size}"
    elif sym.const is not None:
        text += " = " + _literal(sym.type, sym.const)
    return text


def _literal(t, v):
    if t == T.STRING:
        return '"' + str(v).replace('"', '\\"') + '"'
    if t == T.BOOL:
        return "true" if v else "false"
    if t == T.CHR:
        return repr(v if isinstance(v, str) else chr(v))
    return str(v)


_KIND = {
    "global": "variável global",
    "local": "variável local",
    "param": "parâmetro",
    "attr": "atributo",
}


def _comments_above(res, line):
    """Comentários // nas linhas logo acima de `line` (documentação da declaração)."""
    out = []
    i = line - 2
    while i >= 0:
        s = res.lines[i].strip()
        if not s.startswith("//"):
            break
        out.append(s[2:].strip())
        i -= 1
    return list(reversed(out))


def _trailing_comment(res, line):
    """Comentário // no fim da própria linha da declaração."""
    if not 1 <= line <= len(res.lines):
        return None
    s = res.lines[line - 1]
    in_str = None
    for i, c in enumerate(s):
        if in_str:
            if c == "\\":
                continue
            if c == in_str:
                in_str = None
        elif c in "\"'":
            in_str = c
        elif s.startswith("//", i):
            return s[i + 2:].strip() or None
    return None


def _docs(res, target):
    pos = decl_position(target)
    if pos is None:
        return []
    # parâmetros dividem a linha com a função: o comentário acima é dela
    is_param = isinstance(target, VarSymbol) and target.kind == "param"
    docs = [] if is_param else _comments_above(res, pos[0])
    tail = _trailing_comment(res, pos[0])
    if tail and isinstance(target, VarSymbol):
        docs.append(tail)
    return docs


def describe(target, res):
    """Texto em Markdown do hover."""
    if isinstance(target, str):
        sig, doc = BUILTIN_DOCS.get(target, (target, ""))
        return _md(sig, ["função nativa", doc])
    if isinstance(target, FuncInfo):
        lines = []
        if target.is_method:
            lines.append(f"método de `{target.owner.name}`"
                         + ("" if target.has_own else " (sem own: não acessa atributos)"))
        else:
            lines.append("função global")
        lines.append(f"declaração na linha {decl_position(target)[0]}")
        return _md(signature(target), lines, _docs(res, target))
    if isinstance(target, TypeInfo):
        body = [f"type {target.name} {{"]
        for a in target.attrs.values():
            body.append(f"    {_var_decl_text(a)}")
        for m in target.methods.values():
            body.append("    " + signature(m).replace(f"method {target.name}.", "method "))
        body.append("}")
        return _md("\n".join(body), [f"declaração na linha {decl_position(target)[0]}"],
                   _docs(res, target))
    if isinstance(target, VarSymbol):
        kind = _KIND.get(target.kind, target.kind)
        if target.fixed:
            kind = {"global": "constante global", "local": "constante local",
                    "attr": "atributo constante"}.get(target.kind, "constante")
        if target.kind == "attr" and target.owner is not None:
            kind += f" de `{target.owner.name}`"
        if target.type.is_arr:
            kind += " (vetor" + (", passado por referência)" if target.kind == "param" else ")")
        elif target.type.is_struct and target.kind == "param":
            kind += " (instância passada por cópia)"
        pos = decl_position(target)
        lines = [kind] + ([f"declaração na linha {pos[0]}"] if pos else [])
        return _md(_var_decl_text(target), lines, _docs(res, target))
    return None


def _md(code, lines, docs=()):
    parts = ["```jvl\n" + code + "\n```"]
    info = " · ".join(x for x in lines if x)
    if info:
        parts.append(info)
    if docs:
        parts.append("\n".join(docs))
    return "\n\n".join(parts)
