"""Montagem de lexer/parser, pré-varredura de nomes de type e reparse de trechos."""
from antlr4 import CommonTokenStream, InputStream, Token
from antlr4.error.ErrorListener import ErrorListener

from .errors import LEXICO, SINTATICO, CompileError
from .generated.LangLexer import LangLexer
from .generated.LangParser import LangParser
from .lexer import JoyLexer


def _describe(tok):
    if tok is None:
        return "?"
    if tok.type == Token.EOF:
        return "fim do arquivo"
    if tok.type == LangLexer.NL:
        return "quebra de linha"
    return repr(tok.text)


class _Listener(ErrorListener):
    def __init__(self, diag):
        self.diag = diag

    def syntaxError(self, recognizer, offendingSymbol, line, column, msg, e):
        if isinstance(recognizer, LangLexer):
            text = msg.split("'")[1] if "'" in msg else msg
            self.diag.error((line, column), f"caractere inválido {text!r}", LEXICO)
            return
        if offendingSymbol is not None and offendingSymbol.type == LangLexer.ERROR_CHAR:
            return  # já relatado como erro léxico
        self.diag.error((line, column), f"token inesperado {_describe(offendingSymbol)}", SINTATICO)


class JoyParser(LangParser):
    """Parser com o predicado isTypeName usado em typeSpec."""

    def __init__(self, tokens, type_names):
        super().__init__(tokens)
        self.type_names = type_names

    def isTypeName(self):
        return self._input.LT(1).text in self.type_names


def _make(text, diag, line=1, column=0):
    lexer = JoyLexer(InputStream(text))
    lexer.line = line
    lexer.column = column
    lexer.removeErrorListeners()
    listener = _Listener(diag)
    lexer.addErrorListener(listener)
    tokens = CommonTokenStream(lexer)
    return lexer, tokens, listener


def _lexical_errors(tokens, diag):
    for tok in tokens.tokens:
        if tok.type == LangLexer.ERROR_CHAR:
            if tok.text == '"':
                diag.error(tok, "string não terminada (falta '\"' antes do fim da linha)", LEXICO)
            elif tok.text == "'":
                diag.error(tok, "literal chr inválido ou não terminado", LEXICO)
            else:
                diag.error(tok, f"caractere inválido {tok.text!r}", LEXICO)


def collect_type_names(text):
    """Pré-varredura: todo 'type X' do arquivo (os types podem vir depois do uso)."""
    lexer = LangLexer(InputStream(text))
    lexer.removeErrorListeners()
    names = set()
    prev = None
    for tok in lexer.getAllTokens():
        if tok.channel != Token.DEFAULT_CHANNEL or tok.type == LangLexer.NL:
            continue
        if prev is not None and prev.type == LangLexer.TYPE and tok.type == LangLexer.ID:
            names.add(tok.text)
        prev = tok
    return names


def parse_program(text, diag):
    type_names = collect_type_names(text)
    _, tokens, listener = _make(text, diag)
    parser = JoyParser(tokens, type_names)
    parser.removeErrorListeners()
    parser.addErrorListener(listener)
    tree = parser.program()
    _lexical_errors(tokens, diag)
    diag.check()
    return tree, type_names


def parse_expr(text, diag, type_names, line, column):
    """Reparseia `text` com a regra exprOnly; posições ajustadas para o arquivo original."""
    n_before = len(diag.errors)
    _, tokens, listener = _make(text, diag, line, column)
    parser = JoyParser(tokens, type_names)
    parser.removeErrorListeners()
    parser.addErrorListener(listener)
    tree = parser.exprOnly()
    _lexical_errors(tokens, diag)
    if len(diag.errors) > n_before:
        return None
    return tree.expr()


def source_text(ctx):
    """Texto original de um ctx (inclui espaços e quebras)."""
    stream = ctx.start.getInputStream()
    return stream.getText(ctx.start.start, ctx.stop.stop)


__all__ = ["parse_program", "parse_expr", "source_text", "CompileError"]
