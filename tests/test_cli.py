"""Linha de comando: código pela entrada padrão, erros e IR na saída padrão."""
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JVC = os.path.join(ROOT, "jvc.py")
EXE = "programa.exe" if os.name == "nt" else "programa"


def jvc(stdin_text, cwd, *args):
    r = subprocess.run([sys.executable, JVC, *args], input=stdin_text.encode("utf-8"),
                       capture_output=True, cwd=cwd, timeout=120)
    return r.returncode, r.stdout.decode("utf-8"), r.stderr.decode("utf-8")


def example(*parts):
    with open(os.path.join(ROOT, "examples", *parts), encoding="utf-8") as f:
        return f.read()


def test_sucesso_gera_executavel_e_imprime_ir(tmp_path):
    code, out, err = jvc(example("soma.jvl"), tmp_path)
    assert code == 0, out + err
    assert "define" in out and "@main" in out and "target triple" in out
    exe = tmp_path / EXE
    assert exe.exists()
    r = subprocess.run([str(exe)], input=b"2\n3\n", capture_output=True, timeout=30)
    assert r.stdout.decode("utf-8").replace("\r\n", "\n").endswith("Soma = 5\n")


def test_nome_do_executavel_e_ir_em_arquivo(tmp_path):
    code, out, _ = jvc(example("soma.jvl"), tmp_path, "-o", "soma", "--ll", "soma.ll", "--no-ir")
    assert code == 0 and out == ""
    assert (tmp_path / ("soma.exe" if os.name == "nt" else "soma")).exists()
    assert "define" in (tmp_path / "soma.ll").read_text(encoding="utf-8")


def test_erro_lexico(tmp_path):
    code, out, _ = jvc(example("erros", "lexico.jvl"), tmp_path)
    assert code == 1
    assert out.strip() == "erro léxico na linha 3, coluna 15: caractere inválido '#'"
    assert not (tmp_path / EXE).exists()


def test_erro_sintatico(tmp_path):
    code, out, _ = jvc(example("erros", "sintatico.jvl"), tmp_path)
    assert code == 1
    assert out.startswith("erro sintático na linha 3,")


def test_erro_semantico(tmp_path):
    code, out, _ = jvc(example("erros", "semantico.jvl"), tmp_path)
    assert code == 1
    lines = out.strip().splitlines()
    assert [l.split(",")[0] for l in lines] == [
        "erro semântico na linha 5", "erro semântico na linha 8", "erro semântico na linha 9"]


@pytest.mark.parametrize("arquivo,inicio,trecho", [
    ("laco_for.jvl", "erro sintático na linha 2,", "token inesperado"),
    ("conversao_implicita.jvl", "erro semântico na linha 3,", "esperado int, encontrado fp"),
    ("chamada_sem_parenteses.jvl", "erro sintático na linha 5,", "use fatorial(...)"),
])
def test_habitos_de_outras_linguagens(tmp_path, arquivo, inicio, trecho):
    code, out, _ = jvc(example("erros", arquivo), tmp_path)
    assert code == 1
    first = out.strip().splitlines()[0]
    assert first.startswith(inicio) and trecho in first, out
    assert not (tmp_path / EXE).exists()


def test_arquivo_como_argumento(tmp_path):
    src = tmp_path / "ola.jvl"
    src.write_text('function main() returns nil {\n    outline "olá"\n}\n', encoding="utf-8")
    code, out, _ = jvc("", tmp_path, "ola.jvl", "--no-ir", "--run")
    assert code == 0 and out.replace("\r\n", "\n") == "olá\n"
