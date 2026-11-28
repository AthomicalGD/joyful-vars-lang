"""Literais de texto: escapes e interpolação com '@'."""

ESCAPES = {"n": "\n", "t": "\t", '"': '"', "\\": "\\", "@": "@", "0": "\0", "r": "\r", "'": "'"}


class LiteralError(Exception):
    def __init__(self, offset, msg):
        super().__init__(msg)
        self.offset = offset
        self.msg = msg


def _is_id_start(c):
    return c.isascii() and (c.isalpha() or c == "_")


def _is_id_char(c):
    return c.isascii() and (c.isalnum() or c == "_")


def _balanced(body, i, open_c, close_c):
    """`body[i]` é open_c; devolve o índice logo após o close_c correspondente."""
    depth = 0
    j = i
    while j < len(body):
        if body[j] == open_c:
            depth += 1
        elif body[j] == close_c:
            depth -= 1
            if depth == 0:
                return j + 1
        j += 1
    raise LiteralError(i, f"'{open_c}' sem '{close_c}' correspondente na interpolação")


def split_string(token_text):
    """Divide o texto de um STRING_LIT (com aspas) em partes.

    Devolve lista de ('lit', texto) e ('expr', fonte, deslocamento), onde
    deslocamento é a posição da expressão dentro do token (para mensagens).
    """
    body = token_text[1:-1]
    parts = []
    buf = []
    i = 0

    def flush():
        if buf:
            parts.append(("lit", "".join(buf)))
            buf.clear()

    while i < len(body):
        c = body[i]
        if c == "\\":
            nxt = body[i + 1] if i + 1 < len(body) else ""
            if nxt not in ESCAPES:
                raise LiteralError(i + 1, f"escape inválido '\\{nxt}'")
            buf.append(ESCAPES[nxt])
            i += 2
        elif c == "@":
            nxt = body[i + 1] if i + 1 < len(body) else ""
            if nxt == "{":
                end = _balanced(body, i + 1, "{", "}")
                src = body[i + 2:end - 1]
                if not src.strip():
                    raise LiteralError(i, "interpolação '@{}' vazia")
                flush()
                parts.append(("expr", src, i + 2 + 1))
                i = end
            elif _is_id_start(nxt):
                j = i + 1
                while j < len(body) and _is_id_char(body[j]):
                    j += 1
                while j < len(body):
                    if body[j] == "." and j + 1 < len(body) and _is_id_start(body[j + 1]):
                        j += 1
                        while j < len(body) and _is_id_char(body[j]):
                            j += 1
                    elif body[j] == "[":
                        j = _balanced(body, j, "[", "]")
                    elif body[j] == "(":
                        j = _balanced(body, j, "(", ")")
                    else:
                        break
                flush()
                parts.append(("expr", body[i + 1:j], i + 1 + 1))
                i = j
            else:
                raise LiteralError(i, "'@' solto na string; use '\\@' para o caractere")
        else:
            buf.append(c)
            i += 1
    flush()
    return parts


def decode_char(token_text):
    """Valor de um CHR_LIT ('a', '\\n')."""
    body = token_text[1:-1]
    if body.startswith("\\"):
        if body[1] not in ESCAPES:
            raise LiteralError(1, f"escape inválido '\\{body[1]}'")
        return ESCAPES[body[1]]
    return body


def format_fp(x):
    """Mesma formatação do runtime: menor representação que preserva o valor."""
    if x != x:
        return "nan"
    if x in (float("inf"), float("-inf")):
        return "inf" if x > 0 else "-inf"
    return repr(float(x))
