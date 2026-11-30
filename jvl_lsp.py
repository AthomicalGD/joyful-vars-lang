"""Servidor de linguagem (LSP) da Joyful Vars para editores como o VS Code.

Recursos:
  * hover: ao passar o mouse sobre um nome, mostra a declaração (tipo, assinatura
    de função ou método, atributos de um type), o tipo de símbolo (global, local,
    parâmetro, atributo, constante), a linha da declaração e os comentários // dela;
  * diagnósticos: erros léxicos, sintáticos e semânticos sublinhados no editor,
    com as mesmas mensagens do compilador;
  * ir para a definição (F12 / Ctrl+clique);
  * lista de símbolos do arquivo (Ctrl+Shift+O e painel Estrutura/Outline).

Uso: o editor inicia `python jvl_lsp.py`, que conversa pela entrada/saída padrão.
A extensão em editor/vscode faz isso automaticamente.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.setrecursionlimit(10000)

from lsprotocol import types as L  # noqa: E402
from pygls.lsp.server import LanguageServer  # noqa: E402

from compiler.ide import analyze  # noqa: E402

server = LanguageServer("joyful-vars", "0.1.0")

# última análise de cada documento e a última que passou do parse (para o hover
# continuar funcionando enquanto o código está temporariamente com erro de sintaxe)
_last = {}
_last_ok = {}


# ------------------------------------------------------------------ posições
# O LSP conta colunas em unidades UTF-16; o ANTLR conta caracteres (code points).
def _to_utf16(line_text, col):
    return sum(2 if ord(c) > 0xFFFF else 1 for c in line_text[:col])


def _from_utf16(line_text, units):
    n = 0
    for i, c in enumerate(line_text):
        if n >= units:
            return i
        n += 2 if ord(c) > 0xFFFF else 1
    return len(line_text)


def _line(res, line):
    return res.lines[line - 1] if 1 <= line <= len(res.lines) else ""


def _range(res, line, col, length):
    text = _line(res, line)
    start = _to_utf16(text, col)
    end = _to_utf16(text, col + length)
    return L.Range(L.Position(line - 1, start), L.Position(line - 1, max(end, start + 1)))


def _token_len(text, col):
    """Tamanho do trecho a sublinhar: a palavra ou o símbolo na coluna do erro."""
    if col >= len(text):
        return 1
    if text[col].isalnum() or text[col] == "_":
        end = col
        while end < len(text) and (text[end].isalnum() or text[end] == "_"):
            end += 1
        return end - col
    return 1


# ------------------------------------------------------------------ análise
def _analyze(ls, uri):
    doc = ls.workspace.get_text_document(uri)
    res = analyze(doc.source.replace("\r\n", "\n"))
    _last[uri] = res
    if res.symtab is not None:
        _last_ok[uri] = res
    diags = []
    for p in res.problems:
        text = _line(res, p.line)
        diags.append(L.Diagnostic(
            range=_range(res, p.line, p.col, _token_len(text, p.col)),
            message=p.message,
            severity=L.DiagnosticSeverity.Error,
            source=f"jvc ({p.kind})",
        ))
    ls.text_document_publish_diagnostics(L.PublishDiagnosticsParams(uri=uri, diagnostics=diags))


@server.feature(L.TEXT_DOCUMENT_DID_OPEN)
def did_open(ls, params: L.DidOpenTextDocumentParams):
    _analyze(ls, params.text_document.uri)


@server.feature(L.TEXT_DOCUMENT_DID_CHANGE)
def did_change(ls, params: L.DidChangeTextDocumentParams):
    _analyze(ls, params.text_document.uri)


@server.feature(L.TEXT_DOCUMENT_DID_CLOSE)
def did_close(ls, params: L.DidCloseTextDocumentParams):
    uri = params.text_document.uri
    _last.pop(uri, None)
    _last_ok.pop(uri, None)
    ls.text_document_publish_diagnostics(L.PublishDiagnosticsParams(uri=uri, diagnostics=[]))


def _where(uri, pos):
    """(análise, linha ANTLR, coluna ANTLR) para uma posição do editor."""
    res = _last.get(uri)
    if res is None or res.symtab is None:
        res = _last_ok.get(uri)
    if res is None:
        return None, 0, 0
    line = pos.line + 1
    return res, line, _from_utf16(_line(res, line), pos.character)


# ------------------------------------------------------------------ recursos
@server.feature(L.TEXT_DOCUMENT_HOVER)
def hover(ls, params: L.HoverParams):
    res, line, col = _where(params.text_document.uri, params.position)
    if res is None:
        return None
    occ = res.at(line, col)
    if occ is None:
        return None
    return L.Hover(
        contents=L.MarkupContent(kind=L.MarkupKind.Markdown, value=res.hover(line, col)),
        range=_range(res, occ.line, occ.col, len(occ.name)),
    )


@server.feature(L.TEXT_DOCUMENT_DEFINITION)
def definition(ls, params: L.DefinitionParams):
    res, line, col = _where(params.text_document.uri, params.position)
    if res is None:
        return None
    pos = res.definition(line, col)
    if pos is None:
        return None
    return L.Location(uri=params.text_document.uri, range=_range(res, *pos))


_SYMBOL_KIND = {
    "type": L.SymbolKind.Class,
    "function": L.SymbolKind.Function,
    "method": L.SymbolKind.Method,
    "attr": L.SymbolKind.Field,
    "variable": L.SymbolKind.Variable,
    "constant": L.SymbolKind.Constant,
}


@server.feature(L.TEXT_DOCUMENT_DOCUMENT_SYMBOL)
def document_symbols(ls, params: L.DocumentSymbolParams):
    uri = params.text_document.uri
    res = _last.get(uri) or _last_ok.get(uri)
    if res is None:
        return []

    def sym(name, kind, pos, kids=()):
        r = _range(res, *pos)
        return L.DocumentSymbol(name=name, kind=_SYMBOL_KIND[kind], range=r, selection_range=r,
                                children=[sym(*k) for k in kids])

    return [sym(*s) for s in res.symbols()]


if __name__ == "__main__":
    server.start_io()
