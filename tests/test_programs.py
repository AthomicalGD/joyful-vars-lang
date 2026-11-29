"""Compila e executa cada tests/programs/*.jvl e compara com o .out esperado.

Arquivos opcionais ao lado do programa:
  nome.in    entrada padrão
  nome.code  código de saída esperado (padrão 0)
"""
import glob
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from compiler.driver import build  # noqa: E402

PROGRAMS = sorted(glob.glob(os.path.join(ROOT, "tests", "programs", "*.jvl")))
EXAMPLES = os.path.join(ROOT, "examples")


def read(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def run(src, tmp_path, stdin="", opt=2):
    exe = build(src, str(tmp_path / ("prog.exe" if os.name == "nt" else "prog")), opt=opt)
    r = subprocess.run([exe], input=stdin.encode("utf-8"), capture_output=True, timeout=30)
    return r.returncode, r.stdout.decode("utf-8").replace("\r\n", "\n"), r.stderr.decode("utf-8", "replace")


@pytest.mark.parametrize("opt", [0, 2])
@pytest.mark.parametrize("src", PROGRAMS, ids=[os.path.basename(p) for p in PROGRAMS])
def test_program(src, opt, tmp_path):
    base = os.path.splitext(src)[0]
    code, out, err = run(src, tmp_path, read(base + ".in", ""), opt)
    assert out == read(base + ".out"), err
    assert code == int(read(base + ".code", "0").strip())


def test_exemplo_circulo(tmp_path):
    code, out, _ = run(os.path.join(EXAMPLES, "circulo.jvl"), tmp_path, "2\n5\n")
    assert code == 0
    assert out == "Escreva o raio: Escreva o centro do circuloArea = 12.56"


def test_exemplo_aluno(tmp_path):
    code, out, _ = run(os.path.join(EXAMPLES, "aluno.jvl"), tmp_path, "Ana\n8\n6.5\n7\n")
    assert code == 0
    assert out == (
        "Nome: Nota 1: Nota 2: Nota 3: Ana: média 7.166666666666667, aprovado\n"
        "5! = 120 em 5 chamadas\n"
        "2^10 = 1024, -2^2 = -4\n"
        "par\n"
    )


RUNTIME_ERRORS = {
    "indice": ("function main() returns nil {\n int arr v = 3\n int i = 3\n v[i] = 1\n}\n",
               "linha 4", "fora do vetor"),
    "divisao": ("function main() returns nil {\n int z = 0\n outline 1 / z\n}\n",
                "linha 3", "divisao por zero"),
    "enter": ("function main() returns nil {\n int n = enter()\n}\n",
              "linha 2", "para int"),
    "tamanho": ("function main() returns nil {\n int n = 0\n int arr v = n\n}\n",
                "linha 3", "tamanho de vetor invalido"),
}


@pytest.mark.parametrize("name", sorted(RUNTIME_ERRORS))
def test_runtime_error(name, tmp_path):
    src_text, where, what = RUNTIME_ERRORS[name]
    src = tmp_path / f"{name}.jvl"
    src.write_text(src_text, encoding="utf-8")
    code, _, err = run(str(src), tmp_path, "abc\n")
    assert code == 1
    assert where in err and what in err
