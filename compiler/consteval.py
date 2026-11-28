"""Avaliação de expressões constantes (inicializadores de globais, atributos e
tamanhos de vetores globais).

Valores Python: int (int32), float, str (string), bool, e chr como str de 1 caractere.
"""
import math

from . import types as T
from .generated.LangParser import LangParser as P
from .interp import LiteralError, decode_char, format_fp, split_string


class NotConst(Exception):
    def __init__(self, ctx, msg):
        super().__init__(msg)
        self.ctx = ctx
        self.msg = msg


def wrap32(v):
    v &= 0xFFFFFFFF
    return v - (1 << 32) if v >= (1 << 31) else v


def c_div(a, b):
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q


def c_mod(a, b):
    return a - b * c_div(a, b)


def to_text(t, v):
    if t == T.FP:
        return format_fp(v)
    if t == T.BOOL:
        return "true" if v else "false"
    return str(v)


def convert(t, v, target):
    """Aplica conversão implícita (já validada pelo chamador)."""
    if t == target:
        return v
    if t == T.CHR:
        v = ord(v)
    return float(v) if target == T.FP else v


class ConstEvaluator:
    """`lookup(name)` devolve VarSymbol constante (fixed com valor) ou None.
    `parse_expr(src, ctx, offset)` reparseia trechos de interpolação."""

    def __init__(self, lookup, parse_expr):
        self.lookup = lookup
        self.parse_expr = parse_expr

    def eval(self, ctx):
        m = getattr(self, "e_" + type(ctx).__name__, None)
        if m is None:
            raise NotConst(ctx, "expressão não é constante")
        return m(ctx)

    # ---- primários
    def e_PrimaryExprContext(self, ctx):
        return self.eval(ctx.primary())

    def e_ParenExprContext(self, ctx):
        return self.eval(ctx.expr())

    def e_IntLitContext(self, ctx):
        v = int(ctx.getText())
        if v > 2**31 - 1:
            raise NotConst(ctx, f"literal inteiro {v} fora do intervalo de int")
        return T.INT, v

    def e_FpLitContext(self, ctx):
        return T.FP, float(ctx.getText())

    def e_BoolLitContext(self, ctx):
        return T.BOOL, ctx.getText() == "true"

    def e_ChrLitContext(self, ctx):
        try:
            return T.CHR, decode_char(ctx.getText())
        except LiteralError as e:
            raise NotConst(ctx, e.msg)

    def e_StringLitContext(self, ctx):
        tok = ctx.STRING_LIT().symbol
        try:
            parts = split_string(tok.text)
        except LiteralError as e:
            raise NotConst(ctx, e.msg)
        out = []
        for p in parts:
            if p[0] == "lit":
                out.append(p[1])
            else:
                sub = self.parse_expr(p[1], tok, p[2])
                if sub is None:
                    raise NotConst(ctx, "interpolação inválida")
                t, v = self.eval(sub)
                if not t.is_basic:
                    raise NotConst(sub, "interpolação exige tipo básico")
                out.append(to_text(t, v))
        return T.STRING, "".join(out)

    def e_IdRefContext(self, ctx):
        name = ctx.getText()
        sym = self.lookup(name)
        if sym is None or sym.const is None:
            raise NotConst(ctx, f"'{name}' não é uma constante conhecida aqui")
        return sym.type, sym.const

    # ---- operadores
    def _num(self, ctx):
        t, v = self.eval(ctx)
        if t == T.CHR:
            return T.INT, ord(v)
        if t not in (T.INT, T.FP):
            raise NotConst(ctx, f"operando numérico esperado, encontrado {t}")
        return t, v

    def _int(self, ctx, what):
        t, v = self.eval(ctx)
        if t == T.CHR:
            return ord(v)
        if t != T.INT:
            raise NotConst(ctx, f"{what} exige int, encontrado {t}")
        return v

    def _bool(self, ctx):
        t, v = self.eval(ctx)
        if t != T.BOOL:
            raise NotConst(ctx, f"operando bool esperado, encontrado {t}")
        return v

    def e_UnaryExprContext(self, ctx):
        op = ctx.op.text
        if op == "!":
            return T.BOOL, not self._bool(ctx.expr())
        if op == "~":
            return T.INT, wrap32(~self._int(ctx.expr(), "'~'"))
        t, v = self._num(ctx.expr())
        if op == "-":
            v = -v
        return t, (wrap32(v) if t == T.INT else v)

    def e_PowExprContext(self, ctx):
        ta, a = self._num(ctx.expr(0))
        tb, b = self._num(ctx.expr(1))
        if ta == T.INT and tb == T.INT and b >= 0:
            return T.INT, wrap32(a ** b)
        try:
            return T.FP, math.pow(float(a), float(b))
        except (OverflowError, ValueError, ZeroDivisionError):
            raise NotConst(ctx, "potência constante inválida")

    def _arith(self, ctx, op):
        l, r = ctx.expr(0), ctx.expr(1)
        if op == "+":
            tl, vl = self.eval(l)
            tr, vr = self.eval(r)
            if tl == T.STRING or tr == T.STRING:
                if not (tl.is_basic and tr.is_basic):
                    raise NotConst(ctx, "concatenação exige tipos básicos")
                return T.STRING, to_text(tl, vl) + to_text(tr, vr)
        ta, a = self._num(l)
        tb, b = self._num(r)
        if op == "%":
            if ta != T.INT or tb != T.INT:
                raise NotConst(ctx, "'%' exige int")
        if ta == T.FP or tb == T.FP:
            a, b = float(a), float(b)
            if op == "/" and b == 0:
                raise NotConst(ctx, "divisão por zero em expressão constante")
            return T.FP, {"+": a + b, "-": a - b, "*": a * b, "/": a / b if b else 0}[op]
        if op in "/%" and b == 0:
            raise NotConst(ctx, "divisão por zero em expressão constante")
        res = {"+": lambda: a + b, "-": lambda: a - b, "*": lambda: a * b,
               "/": lambda: c_div(a, b), "%": lambda: c_mod(a, b)}[op]()
        return T.INT, wrap32(res)

    def e_MulExprContext(self, ctx):
        return self._arith(ctx, ctx.op.text)

    def e_AddExprContext(self, ctx):
        return self._arith(ctx, ctx.op.text)

    def e_ShiftExprContext(self, ctx):
        a = self._int(ctx.expr(0), "deslocamento")
        b = self._int(ctx.expr(1), "deslocamento") & 31
        return T.INT, wrap32(a << b if ctx.op.text == "<<" else a >> b)

    def e_BandExprContext(self, ctx):
        return T.INT, self._int(ctx.expr(0), "'&'") & self._int(ctx.expr(1), "'&'")

    def e_BorExprContext(self, ctx):
        return T.INT, wrap32(self._int(ctx.expr(0), "'|'") | self._int(ctx.expr(1), "'|'"))

    def _compare(self, ctx):
        tl, vl = self.eval(ctx.expr(0))
        tr, vr = self.eval(ctx.expr(1))
        if tl == T.STRING and tr == T.STRING:
            return vl, vr
        if tl == T.BOOL and tr == T.BOOL and ctx.op.text in ("==", "!="):
            return vl, vr
        if T.is_numeric(tl) and T.is_numeric(tr):
            vl = ord(vl) if tl == T.CHR else vl
            vr = ord(vr) if tr == T.CHR else vr
            return vl, vr
        raise NotConst(ctx, f"comparação inválida entre {tl} e {tr}")

    def e_RelExprContext(self, ctx):
        a, b = self._compare(ctx)
        return T.BOOL, {"<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[ctx.op.text]

    def e_EqExprContext(self, ctx):
        a, b = self._compare(ctx)
        return T.BOOL, (a == b) if ctx.op.text == "==" else (a != b)

    def e_AndExprContext(self, ctx):
        return T.BOOL, self._bool(ctx.expr(0)) and self._bool(ctx.expr(1))

    def e_OrExprContext(self, ctx):
        return T.BOOL, self._bool(ctx.expr(0)) or self._bool(ctx.expr(1))

    def e_CondExprContext(self, ctx):
        c = self._bool(ctx.expr(0))
        t1, v1 = self.eval(ctx.expr(1))
        t2, v2 = self.eval(ctx.expr(2))
        if t1 == t2:
            return t1, (v1 if c else v2)
        if T.is_numeric(t1) and T.is_numeric(t2):
            rt = T.FP if T.FP in (t1, t2) else T.INT
            return rt, convert(t1, v1, rt) if c else convert(t2, v2, rt)
        raise NotConst(ctx, f"ramos do '?:' com tipos incompatíveis ({t1} e {t2})")
