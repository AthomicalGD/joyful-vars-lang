"""Erros de compilação (léxicos, sintáticos e semânticos)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from compiler.driver import compile_to_ir  # noqa: E402
from compiler.errors import CompileError  # noqa: E402


def main(body):
    return "function main() returns nil {\n" + body + "\n}\n"


F = "function f(int n) returns int {\n -> n\n}\n"   # ocupa as linhas 1-3

CASES = [
    # (id, fonte, trecho esperado na mensagem, linha esperada ou None)
    ("sem_main", "function f() returns nil {\n}\n", "não tem 'function main", None),
    ("main_param", "function main(int x) returns nil {\n}\n", "não recebe parâmetros", 1),
    ("main_fp", "function main() returns fp {\n -> 1.0\n}\n", "nil ou int", 1),
    ("fixed_atrib", "fixed fp PI = 3.14\n" + main("PI = 3"), "constante (fixed)", 3),
    ("fixed_sem_valor", "fixed int LIMITE\n" + main(""), "sem valor", 1),
    ("fixed_local", main("fixed int a = 1\na++"), "constante (fixed)", 3),
    ("fixed_atributo", "type T {\n fixed int K = 1\n method m(own) returns nil {\n  K = 2\n }\n}\n" + main(""),
     "constante (fixed)", 4),
    ("type_recursivo", "type A {\n A outro\n}\n" + main(""), "contém a si mesmo", None),
    ("type_indireto", "type A {\n B b\n}\ntype B {\n C arr cs = 2\n}\ntype C {\n A a\n}\n" + main(""),
     "A -> B -> C -> A", None),
    ("retorno_faltando", "function f(int n) returns int {\n if n > 0 {\n  -> 1\n }\n}\n" + main(""),
     "todos os caminhos", None),
    ("retorno_if_else_ok", "function f(int n) returns int {\n if n > 0 {\n  -> 1\n } else {\n  -> 2\n }\n}\n"
     + main("int x = f(1)\nx = x + 1"), None, None),
    ("cond_int", main("int x = 1\nif x {\n}"), "deve ser bool", 3),
    ("while_int", main("int x = 1\nwhile x do {\n}"), "deve ser bool", 3),
    ("nao_declarado", main("y = 1"), "'y' não declarado", 2),
    ("redeclarado", main("int a = 1\nfp a = 2.0"), "já declarado neste bloco", 3),
    ("param_redeclarado", "function f(int a) returns nil {\n int a = 2\n}\n" + main(""),
     "já declarado neste bloco", 2),
    ("break_fora", main("break"), "'break' fora de laço", 2),
    ("continue_fora", main("continue"), "'continue' fora de laço", 2),
    ("vetor_atrib", main("int arr a = 2\nint arr b = 2\na = b"), "entre vetores", 4),
    ("var_como_funcao", main("int x = 1\nx 5"), "erro sintático", 3),
    ("aridade", "function f(int a, int b) returns int {\n -> a\n}\n" + main("int x = f(1)"),
     "espera 2 argumento(s)", 5),
    ("f_mais_1_e_chamada", "function f() returns int {\n -> 1\n}\n" + main("int x = f + 1"),
     "espera 0 argumento(s)", 5),
    ("funcao_sem_parenteses_em_expr", "function f() returns int {\n -> 1\n}\n" + main("int x = 2 * f"),
     "dentro de expressões use 'f(...)'", 5),
    ("local_com_nome_de_funcao", "function f() returns nil {\n}\n" + main("int f = 1"),
     "já é nome de função", 4),
    ("redeclara_nativa", "function out(int x) returns nil {\n}\n" + main(""), "função nativa", 1),
    ("global_nao_constante", "int g = enter()\n" + main(""), "deve ser constante", 1),
    ("global_usa_variavel", "int a = 1\nint b = a + 1\n" + main(""), "deve ser constante", 2),
    ("atribuicao_em_cadeia", main("int a\nint b\na = b = 0"), "erro sintático", 4),
    ("atribuicao_em_condicao", main("int x\nif x = 1 {\n}"), "erro sintático", 3),
    ("mod_fp", main("fp x = 5.0 % 2"), "'%' exige int", 2),
    ("fp_para_int", main("int x = 2.5"), "esperado int, encontrado fp", 2),
    ("int_mais_bool", main("int x = 1 + true"), "exige números", 2),
    ("nil_com_valor", "function f() returns nil {\n -> 1\n}\n" + main(""), "use '->' sem valor", 2),
    ("valor_sem_retorno", "function f() returns int {\n ->\n}\n" + main(""), "deve devolver int", 2),
    ("usa_nil_como_valor", "function f() returns nil {\n}\n" + main("int x = f()"), "não devolve valor", 4),
    ("metodo_sem_own_atributo", "type T {\n int a\n method m() returns int {\n  -> a\n }\n}\n" + main(""),
     "'a' não declarado", 4),
    ("type_desconhecido", main("Foo x"), "erro sintático", 2),
    ("membro_inexistente", "type T {\n int a\n}\n" + main("T t\nt.b = 1"), "não tem atributo 'b'", 6),
    ("metodo_inexistente", "type T {\n int a\n}\n" + main("T t\nt.m()"), "não tem membro 'm'", 6),
    ("expr_nao_sentenca", main("int a = 1\na + 1"), "não é uma sentença", 3),
    ("chamada_aninhada_sem_parenteses", "function f(int n) returns int {\n -> n\n}\n" + main("int x = f(f 1)"),
     "erro sintático", 5),
    ("sem_parenteses_em_expr", F + main("int a = 2\nint b = a * f a - 1"), "use f(...)", 6),
    ("sem_parenteses_em_condicao", F + main("if f 1 > 0 {\n}"), "use f(...)", 5),
    ("sem_parenteses_nativa", main("int x = 1 + len \"ab\""), "use len(...)", 2),
    ("sem_parenteses_interpolacao", F + main('out "@{f 1}"'), "use f(...)", 5),
    ("interpolacao_curta_sem_parenteses", F + main('out "x @f 1"'), "use '@f(...)'", 5),
    ("arr_fixed", main("fixed int arr v = 2"), "não podem ser fixed", 2),
    ("indice_fp", main("int arr v = 2\nv[1.5] = 1"), "esperado int, encontrado fp", 3),
    ("out_de_vetor", main("int arr v = 2\nout v"), "não aceita int arr", 3),
    ("caractere_invalido", main("int x = 1 $ 2"), "caractere inválido", 2),
    ("arroba_solto", main('out "a @ b"'), "'@' solto", 2),
    ("interp_tipo", "type T {\n int a\n}\n" + main('T t\nout "@t"'), "tipo básico", 6),
    ("vetor_global_tam", "int n = 3\nint arr v = n\n" + main(""), "deve ser constante", 2),
    ("chr_unicode", main("chr c = 'é'"), "ASCII", 2),
    ("potencia_negativa_em_int", main("int x = 2 ^ -1"), "esperado int, encontrado fp", 2),
    ("own_fora_de_metodo", main("own.x = 1"), "'own' só existe", 2),
]


@pytest.mark.parametrize("case", CASES, ids=[c[0] for c in CASES])
def test_compile_error(case):
    _, src, expected, line = case
    if expected is None:
        compile_to_ir(src, "t.jvl")
        return
    with pytest.raises(CompileError) as exc:
        compile_to_ir(src, "t.jvl")
    text = "\n".join(exc.value.messages)
    assert expected in text, text
    if line is not None:
        assert any(f"na linha {line}," in m and expected in m for m in exc.value.messages), text
