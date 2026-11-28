"""Diagnósticos do compilador."""


class CompileError(Exception):
    """Erro(s) de compilação. `messages` traz todas as mensagens formatadas."""

    def __init__(self, messages):
        self.messages = list(messages)
        super().__init__("\n".join(self.messages))


class Diagnostics:
    def __init__(self, filename="<entrada>"):
        self.filename = filename
        self.errors = []

    def error(self, where, msg):
        """`where` pode ser um token, um ctx do ANTLR, uma tupla (linha, coluna) ou None."""
        line, col = position(where)
        if line is None:
            text = f"{self.filename}: erro: {msg}"
        else:
            text = f"{self.filename}:{line}:{col + 1}: erro: {msg}"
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
