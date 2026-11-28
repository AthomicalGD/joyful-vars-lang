"""Lexer com tratamento de quebras de linha.

A quebra de linha (NL) encerra a sentença, exceto quando:
  * estamos dentro de '(' ou '[' ainda abertos;
  * o último token significativo é um operador binário, ',', '(' ou '[';
  * já foi emitido um NL (NLs repetidos viram um só) ou ainda não há tokens;
  * o próximo token significativo é 'else' (permite '}' NL 'else').
Comentários de bloco que contêm quebra de linha contam como NL.
"""
from antlr4 import Token
from antlr4.Token import CommonToken

from .generated.LangLexer import LangLexer

L = LangLexer

CONTINUATION = {
    L.PLUS, L.MINUS, L.STAR, L.SLASH, L.PERCENT, L.POW, L.SHL, L.SHR,
    L.LT, L.LE, L.GT, L.GE, L.EQ, L.NE, L.BAND, L.BOR, L.AND, L.OR,
    L.QUESTION, L.COLON, L.ASSIGN, L.ADD_ASSIGN, L.SUB_ASSIGN, L.MUL_ASSIGN,
    L.DIV_ASSIGN, L.MOD_ASSIGN, L.POW_ASSIGN, L.COMMA, L.LPAREN, L.LBRACK,
    L.DOT, L.NOT, L.TILDE,
}
OPEN = {L.LPAREN, L.LBRACK}
CLOSE = {L.RPAREN, L.RBRACK}


class JoyLexer(LangLexer):
    def __init__(self, input_stream, output=None):
        super().__init__(input_stream, output)
        self._queue = []      # tokens já lidos e ainda não entregues
        self._last = None     # último token significativo entregue
        self._depth = 0       # profundidade de ( e [

    # ----------------------------------------------------------------
    def _raw(self):
        """Próximo token cru; comentário de bloco com quebra vira NL."""
        t = super().nextToken()
        if t.type == L.BLOCK_COMMENT and "\n" in t.text:
            nl = CommonToken(t.source, L.NL, Token.DEFAULT_CHANNEL, t.start, t.stop)
            nl.line, nl.column, nl.text = t.line, t.column, "\n"
            return nl
        return t

    def _deliver(self, t):
        if t.channel == Token.DEFAULT_CHANNEL and t.type != Token.EOF:
            if t.type in OPEN:
                self._depth += 1
            elif t.type in CLOSE and self._depth > 0:
                self._depth -= 1
            self._last = t
        return t

    def _suppress_nl(self):
        if self._depth > 0 or self._last is None:
            return True
        return self._last.type in CONTINUATION or self._last.type in (L.NL, L.SEMI)

    def nextToken(self):
        if self._queue:
            return self._deliver(self._queue.pop(0))
        while True:
            t = self._raw()
            if t.type != L.NL:
                return self._deliver(t)
            if self._suppress_nl():
                continue
            # olha adiante: pula NLs e comentários até o próximo token real
            pending = []
            while True:
                n = self._raw()
                if n.type == L.NL:
                    continue
                pending.append(n)
                if n.channel == Token.DEFAULT_CHANNEL or n.type == Token.EOF:
                    break
            if pending[-1].type == L.ELSE:
                self._queue = pending
            else:
                self._queue = pending
                return self._deliver(t)
            return self._deliver(self._queue.pop(0))
