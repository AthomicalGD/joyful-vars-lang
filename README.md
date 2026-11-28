# joyful-vars-lang

Compilador para a linguagem **Joyful Vars**, uma linguagem imperativa com sintaxe
derivada de C (sem `;` obrigatório, sem parênteses em condições e com chamadas no
estilo Ruby). Ele foi escrito em Python com **ANTLR 4** (análise léxica e
sintática) e **llvmlite** (geração de LLVM IR). A especificação completa está em
[SPEC.md](SPEC.md).

```
fp pi = 3.14

type Circulo {
    fp raio, fp centro

    method area(own) returns fp {
        -> pi * raio^2
    }
}

function main() returns nil {
    out("Escreva o raio: ")
    fp x = enter()
    Circulo y
    y.raio = x
    outline "Area = @y.area()"
}
```

## Requisitos

- Python 3.11 ou superior.
- Um compilador C (`gcc` ou `clang`) no `PATH`, usado para ligar o programa ao
  runtime. O llvmlite gera o arquivo objeto, então o `clang` **não** é obrigatório.
  No Windows serve o gcc do MSYS2/MinGW.
- Java 11 ou superior, só para **regenerar** o parser. O parser gerado já está em
  `compiler/generated/`.

```sh
python -m venv .venv
.venv/Scripts/activate        # Windows (no Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
```

## Uso

```sh
python jvc.py examples/aluno.jv              # gera examples/aluno(.exe)
python jvc.py examples/aluno.jv --run        # compila e executa
python jvc.py examples/aluno.jv -o aluno     # escolhe o nome do executável
python jvc.py examples/aluno.jv --emit-llvm  # grava examples/aluno.ll
python jvc.py examples/aluno.jv -O0          # sem otimização (padrão: -O2)
```

Os erros saem no formato `arquivo:linha:coluna: erro: mensagem`. Todos os erros de
uma fase são listados de uma vez.

Erros em tempo de execução (índice fora do vetor, divisão por zero, falha na
conversão de `enter()`) mostram a linha do programa e encerram com código 1.

## Testes

```sh
python -m pytest tests -q
```

- `tests/programs/*.jv`: programas que são compilados com `-O0` e `-O2`,
  executados e comparados com o `.out`. O `.in` opcional é a entrada padrão e o
  `.code` opcional é o código de saída esperado.
- `tests/test_errors.py`: erros léxicos, sintáticos e semânticos, com a linha
  esperada de cada um.
- Os dois exemplos da especificação ficam em `examples/` e também são testados.

## Estrutura

```
grammar/Lang.g4          gramática ANTLR (parser + lexer)
compiler/
  generated/             parser gerado (python scripts/gen_parser.py)
  lexer.py               lexer próprio: trata as quebras de linha
  parsing.py             monta lexer/parser, pré-varredura de types, reparse
  symtab.py, types.py    tabela de símbolos e tipos
  consteval.py           avaliação de expressões constantes
  interp.py              escapes e interpolação '@' em strings
  collect.py             visitor 1: coleta de types e funções
  semantic.py            visitor 2: tipos, escopo, constantes, retornos; anota a árvore
  codegen.py             visitor 3: LLVM IR com llvmlite
  driver.py              fases, otimização, objeto e ligação
runtime/runtime.c        E/S, strings, conversões e erros de execução
jvc.py                   linha de comando
scripts/gen_parser.py    regenera o parser
```

### Fases

1. **Parse.** O `JoyLexer` (subclasse do lexer gerado) sobrescreve `nextToken()`
   e descarta o `NL` em quatro casos: dentro de `(`/`[` abertos, depois de operador
   binário ou `,`, quando há `NL`s repetidos e antes de `else`. Assim a gramática não
   precisa espalhar `NL*`.
2. **Visitor 1 (`collect.py`).** Registra os nomes de todos os `type`s e
   `function`s e depois as assinaturas (atributos com valores iniciais, métodos,
   parâmetros e retornos). Também detecta `type` que contém a si mesmo, direta ou
   indiretamente (`A -> B -> C -> A`), e verifica a `main`.
3. **Visitor 2 (`semantic.py`).** Verifica tipos, escopo, `fixed`, `break`/`continue`
   e se todo caminho termina em `->`. Ele anota a árvore em dicionários indexados por
   `ctx`: tipo de cada expressão, símbolo resolvido, conversões implícitas, chamadas
   e partes das strings interpoladas.
4. **Visitor 3 (`codegen.py`).** Gera o IR consultando só as anotações. O
   `driver.py` otimiza com o pass builder do LLVM, emite o `.o` e o liga com
   `runtime.c`.

### Mapeamento para LLVM

| Construção | LLVM |
| --- | --- |
| `int` / `fp` / `chr` / `bool` | `i32` / `double` / `i8` / `i1` |
| `string` | ponteiro para texto com `\0` (malloc, sem coleta) |
| `arr` | visão `{T*, i64}` (dados, tamanho). Vetores globais e atributos ficam *inline* como `[N x T]`; os locais são alocados com `rt_alloc_array` |
| `type` | struct identificada `%T.Nome`; método `Nome_metodo(%T.Nome* own, ...)` |
| funções | `fn.nome` (internas); o `main` do C chama `rt_init`, `fn.main` e `rt_exit` |
| locais | `alloca` no bloco de entrada (o `mem2reg` do `-O2` promove para registradores) |
| `^` | `llvm.pow.f64` (fp) ou `rt_ipow` (int) |
| `while c with a do` | blocos `cond → body → step → cond`; `continue` salta para `step` |
| `&&`, `\|\|`, `?:` | desvios com `phi` (curto-circuito) |

## Decisões de implementação

Pontos que a especificação não fixa, ou onde a implementação difere do plano
inicial:

- **Nomes de `type` no parser.** Uma pré-varredura dos tokens coleta todo
  `type Nome`, e o predicado `{self.isTypeName()}?` em `typeSpec` usa essa lista.
  É o mesmo truque do `typedef` em C, e ele separa `Circulo y` (declaração) de
  `out y` (chamada sem parênteses). Como uma local não pode ter nome de `type`, a
  lista é exata.
- **Chamadas sem parênteses.** `rhs` e `stmt` tentam primeiro `freeCall`. O visitor 2
  consulta a tabela de símbolos e, se o nome for variável (`x -1`), **reparseia o
  trecho** como expressão comum (`x - 1`). Se for função, `f -1` é `f(-1)` e
  `f + 1` é `f(+1)`, como manda a especificação.
- **`f(a)` e `f (a)`.** Um parêntese colado ao nome é chamada comum dentro de uma
  expressão: `int y = f(2) + 1` vale `f(2) + 1`. Com espaço, segue o estilo Ruby:
  `f (2) + 1` vale `f((2) + 1)` e `outline (1 + 2) * 3` imprime `9`.
- **Constantes de atributo.** Valores iniciais e tamanhos de vetor de atributos
  podem usar constantes `fixed` globais declaradas em qualquer ponto do arquivo,
  porque os `type`s são registrados na primeira passagem.
- **Atributos `fixed`** ocupam espaço em cada instância, e a atribuição a eles é
  proibida.
- **Potência.** `int ^ int` é `int`, exceto quando o expoente é uma constante
  negativa (`2 ^ -1` vale `0.5`). Um expoente negativo que só aparece em tempo de
  execução numa potência `int` gera erro de execução.
- **Fluxo de retorno.** `while true` sem `break` conta como caminho que não chega
  ao fim da função.
- **Métodos sem `own`** podem ser chamados por uma instância (`c.m()`) ou pelo nome
  do type (`Conta.m()`).
- **Formato de `fp`.** A menor representação que preserva o valor, no estilo do
  `repr` do Python: `3.5`, `98.0`, `0.1`, `1e+20`, `1e-05`.
- **Verificações em tempo de execução**: índice de vetor, divisão inteira por zero,
  tamanho de vetor local (deve ser > 0) e conversões de `enter()`/`toint`/`tofp`.
- **`substr(s, i, n)`** limita `n` ao fim da string. `i` fora de `0..len(s)` gera
  erro.
- **`chr`** aceita só caracteres ASCII.

### Limitações conhecidas

- Uma expressão `@{...}` não pode conter `"`: o token de string terminaria ali.
- Não há bloco `{ }` solto como sentença. Blocos só existem em `if`, `while` e
  corpos de função/método.
- Não há coleta de lixo: strings e vetores locais alocados não são liberados.

## Regenerar o parser

```sh
python scripts/gen_parser.py
```

O script procura um Java 11+ (variável `JAVA`, `~/.jre/*` ou o `PATH`) e o jar do
ANTLR 4.13.2 (variável `ANTLR_JAR` ou `~/.m2`, onde o `antlr4-tools` o baixa). Se
não encontrar, ele usa o comando `antlr4` do `antlr4-tools`.
