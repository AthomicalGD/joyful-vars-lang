"""Diagnósticos do compilador."""


class CompileError(Exception):
    """Erro(s) de compilação. `messages` traz todas as mensagens formatadas."""

    def __init__(self, messages):
        self.messages = list(messages)
        super().__init__("\n".join(self.messages))


LEXICO = "léxico"
SINTATICO = "sintático"
SEMANTICO = "semântico"


class Diagnostics:
    """Acumula erros no formato

        [arquivo: ]erro <tipo> na linha L, coluna C: mensagem

    onde <tipo> é léxico, sintático ou semântico. Com `filename=None`
    (código lido da entrada padrão) o prefixo do arquivo é omitido.
    """

    def __init__(self, filename=None):
        self.filename = filename
        self.errors = []

    def error(self, where, msg, kind=SEMANTICO):
        """`where` pode ser um token, um ctx do ANTLR, uma tupla (linha, coluna) ou None."""
        line, col = position(where)
        prefix = f"{self.filename}: " if self.filename else ""
        if line is None:
            text = f"{prefix}erro {kind}: {msg}"
        else:
            text = f"{prefix}erro {kind} na linha {line}, coluna {col + 1}: {msg}"
        if text not in self.errors:   # reanálises não repetem a mesma mensagem
            self.errors.append(text)

    def check(self):
        if self.errors:
            raise CompileError(self.errors)


def position(where):
    if where is None:
        return None, None
    if isinstance(where, tuple):
        return where
    tok = getattr(where, "start", None)
    if tok is not None and hasattr(tok, "line"):
        return tok.line, tok.column
    if hasattr(where, "line"):
        return where.line, where.column
    if hasattr(where, "symbol"):  # TerminalNode
        return where.symbol.line, where.symbol.column
    return None, None


def line_of(where):
    line, _ = position(where)
    return line or 0
