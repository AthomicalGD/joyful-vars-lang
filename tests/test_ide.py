"""Análise para o editor (compiler/ide.py) e o servidor LSP (jvl_lsp.py)."""
import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from compiler.ide import analyze  # noqa: E402

SRC = """\
fixed int MAX = 3       // limite de notas
int chamadas = 0

type Conta {
    fp saldo
    method depositar(own, fp valor) returns nil {
        saldo += valor
    }
}

// fatorial recursivo
function fatorial(int n) returns int {
    chamadas++
    if n <= 1 {
        -> 1
    }
    -> n * fatorial(n - 1)
}

function main() returns nil {
    Conta c
    c.depositar 10.0
    int f = fatorial MAX
    outline "@f @c.saldo @{abs(-2)}"
}
"""


BAD = SRC.replace("int f = fatorial MAX", "string f = fatorial MAX")   # 1 erro semântico


def pos(word, nth=0, src=SRC):
    """(linha, coluna) da n-ésima ocorrência de `word` em `src` (linha a partir de 1)."""
    for i, line in enumerate(src.split("\n"), 1):
        start = 0
        while (c := line.find(word, start)) >= 0:
            if nth == 0:
                return i, c
            nth -= 1
            start = c + 1
    raise AssertionError(word)


@pytest.fixture(scope="module")
def res():
    r = analyze(SRC)
    assert r.problems == [] and r.ok
    return r


def test_hover_funcao_com_comentario(res):
    h = res.hover(*pos("fatorial(n - 1)"))
    assert "function fatorial(int n) returns int" in h
    assert "função global" in h and "fatorial recursivo" in h


def test_hover_chamada_sem_parenteses(res):
    assert "function fatorial" in res.hover(*pos("fatorial MAX"))
    assert "method Conta.depositar(own, fp valor) returns nil" in res.hover(*pos("depositar 10"))


def test_hover_constante_global_com_valor_e_comentario(res):
    h = res.hover(*pos("MAX", 1))
    assert "fixed int MAX = 3" in h and "constante global" in h and "limite de notas" in h


def test_hover_global_alterada_em_funcao(res):
    h = res.hover(*pos("chamadas++"))
    assert "int chamadas" in h and "variável global" in h


def test_hover_atributo_parametro_e_type(res):
    assert "atributo de `Conta`" in res.hover(*pos("saldo +="))
    assert "parâmetro" in res.hover(*pos("valor\n".strip(), 1))
    h = res.hover(*pos("Conta c"))
    assert "type Conta {" in h and "fp saldo" in h and "method depositar" in h


def test_hover_dentro_de_interpolacao(res):
    line, col = pos("@c.saldo")
    assert "Conta c" in res.hover(line, col + 1)
    assert "atributo de `Conta`" in res.hover(line, col + 3)
    assert "função nativa" in res.hover(*pos("abs("))


def test_definicao(res):
    assert res.definition(*pos("fatorial MAX")) == (*pos("fatorial(int"), len("fatorial"))
    assert res.definition(*pos("c.depositar"))[0] == pos("Conta c")[0]
    assert res.definition(*pos("abs(")) is None


def test_simbolos(res):
    names = [(s[0], s[1], [k[0] for k in s[3]]) for s in res.symbols()]
    assert ("Conta", "type", ["saldo", "depositar"]) in names
    assert ("fatorial", "function", []) in names
    assert ("MAX", "constant", []) in names


def test_erros_viram_problemas_com_posicao():
    r = analyze("function main() returns nil {\n    int x = 1.5\n}\n")
    assert [(p.kind, p.line, p.col) for p in r.problems] == [("semântico", 2, 12)]
    r = analyze("function main() returns nil {\n    int x = 10 #\n}\n")
    assert r.problems[0].kind == "léxico" and r.problems[0].line == 2
    assert analyze("}}}").problems[0].kind == "sintático"


def test_hover_com_erro_semantico():
    r = analyze(BAD)
    assert len(r.problems) == 1
    assert "function fatorial" in r.hover(*pos("fatorial MAX", src=BAD))


# ------------------------------------------------------------------ servidor
def test_servidor_lsp(tmp_path):
    pytest.importorskip("pygls")
    src = tmp_path / "prog.jvl"
    src.write_text(BAD, encoding="utf-8")
    uri = src.as_uri()
    p = subprocess.Popen([sys.executable, os.path.join(ROOT, "jvl_lsp.py")],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE)

    def send(msg):
        body = json.dumps(msg).encode("utf-8")
        p.stdin.write(b"Content-Length: %d\r\n\r\n" % len(body) + body)
        p.stdin.flush()

    def recv():
        length = 0
        while (line := p.stdout.readline().strip()):
            k, v = line.decode().split(": ")
            if k == "Content-Length":
                length = int(v)
        return json.loads(p.stdout.read(length))

    notes = []

    def request(i, method, params):
        send({"jsonrpc": "2.0", "id": i, "method": method, "params": params})
        while True:
            m = recv()
            if m.get("id") == i:
                return m.get("result")
            notes.append(m)

    try:
        caps = request(1, "initialize", {"processId": None, "rootUri": None, "capabilities": {}})
        assert caps["capabilities"]["hoverProvider"]
        send({"jsonrpc": "2.0", "method": "initialized", "params": {}})
        send({"jsonrpc": "2.0", "method": "textDocument/didOpen", "params": {"textDocument": {
            "uri": uri, "languageId": "jvl", "version": 1, "text": src.read_text(encoding="utf-8")}}})
        line, col = pos("fatorial MAX", src=BAD)
        at = {"textDocument": {"uri": uri}, "position": {"line": line - 1, "character": col}}
        hover = request(2, "textDocument/hover", at)
        assert "function fatorial(int n) returns int" in hover["contents"]["value"]
        loc = request(3, "textDocument/definition", at)
        assert loc["range"]["start"]["line"] == pos("fatorial(int")[0] - 1
        syms = request(4, "textDocument/documentSymbol", {"textDocument": {"uri": uri}})
        assert {"Conta", "fatorial", "main"} <= {s["name"] for s in syms}
        diags = [n for n in notes if n.get("method") == "textDocument/publishDiagnostics"]
        msgs = [d["message"] for d in diags[-1]["params"]["diagnostics"]]
        assert msgs == ["inicialização de 'f': esperado string, encontrado int"]
        request(5, "shutdown", None)
        send({"jsonrpc": "2.0", "method": "exit"})
        p.wait(timeout=10)
    finally:
        p.kill()
