"""Exemplos por nível (itens d, e, f do trabalho): acerto e erro.

examples/<nível>/acerto.jvl  compila, roda com acerto.in e imprime acerto.out
examples/<nível>/erro_*.jvl  falha na compilação com os erros esperados
"""
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from compiler.driver import build, compile_to_ir  # noqa: E402
from compiler.errors import CompileError  # noqa: E402

NIVEIS = ["iniciante", "intermediario", "avancado"]


def path(*parts):
    return os.path.join(ROOT, "examples", *parts)


def read(p):
    with open(p, encoding="utf-8", newline="") as f:
        return f.read()


@pytest.mark.parametrize("nivel", NIVEIS)
def test_acerto(nivel, tmp_path):
    exe = build(path(nivel, "acerto.jvl"), str(tmp_path / ("prog.exe" if os.name == "nt" else "prog")))
    r = subprocess.run([exe], input=read(path(nivel, "acerto.in")).encode("utf-8"),
                       capture_output=True, timeout=30)
    assert r.returncode == 0
    assert r.stdout.decode("utf-8").replace("\r\n", "\n") == read(path(nivel, "acerto.out"))


# (nível, arquivo, [(tipo, linha), ...]) — todos os erros esperados, em ordem
ERROS = [
    ("iniciante", "erro_lexico.jvl", [("léxico", 2)]),
    ("iniciante", "erro_sintatico.jvl", [("sintático", 2), ("sintático", 2), ("sintático", 3)]),
    ("iniciante", "erro_semantico.jvl", [("semântico", n) for n in (8, 9, 10, 11, 12, 13, 14, 16, 18)]),
    ("intermediario", "erro_sintatico.jvl", [("sintático", 3), ("sintático", 6)]),
    ("intermediario", "erro_semantico.jvl", [("semântico", n) for n in (6, 9, 13, 16, 17)]),
    ("avancado", "erro_sintatico.jvl", [("sintático", 2), ("sintático", 5)]),
    ("avancado", "erro_semantico.jvl", [("semântico", n) for n in (15, 22, 26, 27, 28, 29)]),
]


@pytest.mark.parametrize("nivel,arquivo,esperado", ERROS, ids=[f"{n}/{a}" for n, a, _ in ERROS])
def test_erro(nivel, arquivo, esperado):
    with pytest.raises(CompileError) as e:
        compile_to_ir(read(path(nivel, arquivo)))
    got = [(m.split()[1], int(m.split("linha ")[1].split(",")[0])) for m in e.value.messages]
    assert got == esperado, "\n".join(e.value.messages)
