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

## Instalação dos pré-requisitos

O compilador precisa de três coisas:

| Pré-requisito | Para quê |
| --- | --- |
| Python 3.11 ou superior | roda o compilador |
| Bibliotecas Python (`requirements.txt`) | `antlr4-python3-runtime` (parser), `llvmlite` (LLVM IR e código de máquina), `pytest` (testes), `pygls` (servidor do editor, opcional para compilar) |
| Compilador C (`gcc` ou `clang`) | liga o código gerado ao runtime (`runtime/runtime.c`) e produz o executável |

O llvmlite já traz o LLVM, então não é preciso instalar o LLVM nem o clang.

### 1. Compilador C

- **Windows:** instale o [MSYS2](https://www.msys2.org/) e, no terminal "MSYS2 UCRT64",
  rode `pacman -S mingw-w64-ucrt-x86_64-gcc`. Depois adicione
  `C:\msys64\ucrt64\bin` ao `PATH`.
- **Linux (Debian/Ubuntu):** `sudo apt install gcc python3-venv`. No Linux o
  Python costuma se chamar `python3` (fora do ambiente virtual) e o executável
  gerado roda com `./programa`.
- **macOS:** `xcode-select --install` (instala o clang)

Confira com `gcc --version` (ou `clang --version`). Para usar outro compilador C,
defina a variável `CC`.

### 2. Bibliotecas Python

Na pasta do repositório:

```sh
python -m venv .venv
# Windows (PowerShell):  .venv\Scripts\Activate.ps1
# Windows (Git Bash):    source .venv/Scripts/activate
# Linux/macOS:           source .venv/bin/activate
pip install -r requirements.txt
```

### 3. (Opcional) Java 11+ para regenerar o parser

O parser gerado pelo ANTLR já está em `compiler/generated/`. O Java só é necessário
se você alterar `grammar/Lang.g4` (veja [Regenerar o parser](#regenerar-o-parser)).

## Execução

Os programas da linguagem usam a extensão **`.jvl`**. O compilador lê o
código-fonte da **entrada padrão**:

```sh
python jvc.py < programa.jvl
```

O `<` funciona no Git Bash, no Linux/macOS e no `cmd.exe`. O **PowerShell** não
tem `<`; nele, use um pipe (a primeira linha faz o pipe enviar UTF-8, para manter
os acentos):

```powershell
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Get-Content -Raw -Encoding UTF8 programa.jvl | python jvc.py
```

- **Com erro de compilação:** imprime na **saída padrão** cada erro léxico,
  sintático ou semântico, com a linha e a coluna onde ocorreu, e termina com
  código 1. Nenhum executável é gerado.
- **Sem erro:** gera o **executável** a partir da linguagem intermediária (LLVM IR),
  imprime o **LLVM IR** na saída padrão e termina com código 0. O executável se
  chama `programa.exe` no Windows e `programa` nos demais sistemas. A linha
  `executável gerado: ...` sai na saída de erro, para não se misturar com o IR.

O formato das mensagens de erro é:

```
erro <léxico|sintático|semântico> na linha L, coluna C: mensagem
```

Opções:

| Opção | Efeito |
| --- | --- |
| `-o nome` | nome do executável gerado |
| `-O0` … `-O3` | nível de otimização do LLVM (padrão `-O2`; use `-O0` para ver o IR sem otimização) |
| `--ll arquivo.ll` | também grava o LLVM IR em um arquivo |
| `--no-ir` | não imprime o IR |
| `--run` | executa o programa logo depois de compilar |
| `arquivo.jvl` | lê o código de um arquivo em vez da entrada padrão (o executável recebe o nome do arquivo) |

### Exemplo de sucesso

Uma colinha com todos os comandos da apresentação, para Linux e Windows, está em
[APRESENTACAO.md](APRESENTACAO.md).

[examples/soma.jvl](examples/soma.jvl):

```
// soma dois números lidos do teclado
function main() returns nil {
    out "Primeiro número: "
    int a = enter()
    out "Segundo número: "
    int b = enter()
    outline "Soma = @{a + b}"
}
```

```
$ python jvc.py < examples/soma.jvl
; ModuleID = '<string>'
source_filename = "<string>"
target datalayout = "e-m:w-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-w64-windows-gnu"

@.str.0 = private unnamed_addr constant [19 x i8] c"Primeiro n\C3\BAmero: \00"
@.str.1 = private unnamed_addr constant [18 x i8] c"Segundo n\C3\BAmero: \00"
@.str.2 = private unnamed_addr constant [8 x i8] c"Soma = \00"

declare void @rt_out_str(ptr) local_unnamed_addr
...
define noundef i32 @main() local_unnamed_addr {
entry:
  tail call void @rt_init()
  tail call void @rt_out_str(ptr nonnull @.str.0)
  %.3.i = tail call ptr @rt_read_line()
  %.4.i = tail call i32 @rt_str_to_int(ptr %.3.i, i32 4)
  tail call void @rt_out_str(ptr nonnull @.str.1)
  %.7.i = tail call ptr @rt_read_line()
  %.8.i = tail call i32 @rt_str_to_int(ptr %.7.i, i32 6)
  %.12.i = add i32 %.8.i, %.4.i
  %.13.i = tail call ptr @rt_int_to_str(i32 %.12.i)
  %.14.i = tail call ptr @rt_concat(ptr nonnull @.str.2, ptr %.13.i)
  tail call void @rt_out_str(ptr %.14.i)
  tail call void @rt_out_nl()
  tail call void @rt_exit()
  ret i32 0
}
...
executável gerado: programa.exe

$ ./programa.exe            # Linux/macOS: ./programa
Primeiro número: 2
Segundo número: 3
Soma = 5
```

Os exemplos maiores da especificação também compilam assim:

```sh
python jvc.py < examples/circulo.jvl -o circulo
python jvc.py < examples/aluno.jvl -o aluno
```

### Exemplos por nível (acerto e erro)

Cada pasta tem um programa correto (`acerto.jvl`, com a entrada `acerto.in` e a
saída esperada `acerto.out`) e programas com erro de compilação:

| Nível | Conteúdo | Arquivos com erro |
| --- | --- | --- |
| [iniciante](examples/iniciante) | declaração, entrada, operações e saída com todos os operadores, tipos básicos (`int fp string bool chr`) e derivados (`arr`, `type`) | `erro_lexico` (string não terminada), `erro_sintatico` (vetor com literal `[...]`), `erro_semantico` (9 erros de tipo, constante, atributo e vetor) |
| [intermediario](examples/intermediario) | atribuições (simples, compostas, `++`/`--`), `if`/`else if`/`else`, `while` com e sem `with`, `break`, `continue` | `erro_sintatico` (falta `do`), `erro_semantico` (condição não `bool`, comparação inválida, constante no `with`, `break` fora de laço) |
| [avancado](examples/avancado) | funções com tipos básicos, vetor por referência, objeto por valor, métodos, recursão, globais, constantes e escopo de bloco | `erro_sintatico` (função aninhada), `erro_semantico` (local fora do bloco, caminho sem `->`, aridade, tipo de retorno e de argumento, função não declarada) |

```sh
python jvc.py examples/iniciante/acerto.jvl --no-ir -o iniciante
./iniciante < examples/iniciante/acerto.in        # Windows (cmd): iniciante.exe < examples\iniciante\acerto.in
python jvc.py < examples/avancado/erro_semantico.jvl
```

```
erro semântico na linha 15, coluna 8: 'parcial' não declarado
erro semântico na linha 22, coluna 1: 'sinal' deve terminar em '-> valor' em todos os caminhos
erro semântico na linha 26, coluna 13: 'Ponto.soma' espera 0 argumento(s), recebeu 1
erro semântico na linha 27, coluna 16: inicialização de 'r': esperado string, encontrado int
erro semântico na linha 28, coluna 18: argumento 'v': esperado int arr, encontrado Ponto
erro semântico na linha 29, coluna 17: função 'fatorial' não declarada
```

### Exemplos com erro

**Erro léxico.** [examples/erros/lexico.jvl](examples/erros/lexico.jvl) usa um
caractere que não existe na linguagem:

```
function main() returns nil {
    int x = 10
    int y = x # 2
    outline y
}
```

```
$ python jvc.py < examples/erros/lexico.jvl
erro léxico na linha 3, coluna 15: caractere inválido '#'
```

**Erro sintático.** [examples/erros/sintatico.jvl](examples/erros/sintatico.jvl)
tem um parêntese que não fecha:

```
function main() returns nil {
    int x = 10
    if (x > 5 {
        outline "maior"
    }
}
```

```
$ python jvc.py < examples/erros/sintatico.jvl
erro sintático na linha 3, coluna 15: token inesperado '{'
```

**Erros semânticos.** [examples/erros/semantico.jvl](examples/erros/semantico.jvl)
traz três erros, e todos são listados de uma vez:

```
fixed int MAX = 3

function main() returns nil {
    int x = 1
    if x {
        outline "x"
    }
    MAX = 4
    string s = total + 1
}
```

```
$ python jvc.py < examples/erros/semantico.jvl
erro semântico na linha 5, coluna 8: condição do if deve ser bool, encontrado int
erro semântico na linha 8, coluna 5: 'MAX' é constante (fixed) e não pode ser alterada
erro semântico na linha 9, coluna 16: 'total' não declarado
```

**Hábitos de outras linguagens.** Três exemplos de código comum em outras
linguagens que aqui não compila. A última coluna indica a forma correta.

| Arquivo | Origem do hábito | Erro |
|---|---|---|
| [laco_for.jvl](examples/erros/laco_for.jvl) | `for (int i = 0; i < 3; i++)` de C/Java | sintático na linha 2: a linguagem não tem `for`; use `while i < 3 with i++ do { ... }` |
| [conversao_implicita.jvl](examples/erros/conversao_implicita.jvl) | `int metade = total / 2.0`, que em C trunca o valor | semântico na linha 3: `esperado int, encontrado fp` (fp nunca vira int implicitamente) |
| [chamada_sem_parenteses.jvl](examples/erros/chamada_sem_parenteses.jvl) | `n * fatorial n - 1` de Ruby/Haskell | sintático na linha 5: `chamada sem parênteses dentro de expressão: use fatorial(...)` |

```
$ python jvc.py < examples/erros/conversao_implicita.jvl
erro semântico na linha 3, coluna 18: inicialização de 'metade': esperado int, encontrado fp
```

### Erros em tempo de execução

Índice fora do vetor, divisão por zero e falha na conversão de `enter()` são
verificados durante a execução do programa gerado. A mensagem mostra a linha do
programa e o programa termina com código 1:

```
erro em tempo de execucao (linha 4): indice 3 fora do vetor de tamanho 3
```

## Editor: extensão do VS Code

A pasta [editor/vscode](editor/vscode) tem uma extensão que liga os arquivos `.jvl`
ao servidor de linguagem [jvl_lsp.py](jvl_lsp.py) e ao compilador `jvc.py`. O servidor reaproveita as fases de
análise do compilador (parse e visitors 1 e 2), sem gerar código:

| Recurso | Como usar |
| --- | --- |
| **Executar** | Botão ▶ no canto superior direito do editor, `Ctrl+F5` ou clique direito → *Executar arquivo*. Salva, compila e roda o programa num terminal integrado, onde você digita a entrada. Erros de compilação aparecem no mesmo terminal, e uma linha no fim mostra o resultado (sucesso, compilação falhou ou o código de saída do programa, por exemplo depois de um erro em tempo de execução). O terminal fica aberto até você apertar Enter. O executável vai para uma pasta temporária (`/tmp/joyful-vars` no Linux, `%TEMP%\joyful-vars` no Windows), sem sujar o repositório. |
| **Ver LLVM IR** | Ícone ao lado do ▶, `Ctrl+Alt+I` ou clique direito → *Ver LLVM IR*. Abre o IR ao lado do código (sem otimização por padrão; mude em `joyfulVars.irOptimization`). |
| **Detalhes ao passar o mouse** | Sobre uma função mostra a assinatura (`function fatorial(int n) returns int`); sobre um método, o type dele; sobre uma variável, o tipo, se é global, local, parâmetro, atributo ou constante (`fixed`, com o valor) e a linha da declaração; sobre um type, os atributos e métodos; sobre uma nativa, o que ela faz. Os comentários `//` logo acima da declaração (ou no fim da linha de uma variável) aparecem como documentação. Funciona também dentro de interpolação (`"@c.saldo"`). |
| **Erros no editor** | Erros léxicos, sintáticos e semânticos sublinhados em vermelho, com a mesma mensagem do `jvc`, enquanto você digita |
| **Ir para a definição** | `F12` ou `Ctrl`+clique em um nome |
| **Símbolos do arquivo** | `Ctrl+Shift+O` ou o painel *Estrutura* (*Outline*) |
| **Cores** | palavras-chave, tipos, `->`, strings com `@` interpolado, constantes em caixa alta |

Enquanto o código está com erro de sintaxe, o hover usa a última versão que passou do
parse. Com erro semântico, a análise continua e o hover funciona normalmente.

### Instalação

1. Crie o `.venv` na raiz do repositório e instale `requirements.txt` (seção
   [Bibliotecas Python](#2-bibliotecas-python)); ele inclui o `pygls`.
2. Instale a extensão já empacotada:

   ```sh
   code --install-extension editor/vscode/joyful-vars-0.2.3.vsix
   ```

   Ou, no VS Code: *Extensões* → `...` → *Instalar do VSIX...*.
3. Abra **a pasta do repositório** no VS Code (*Arquivo → Abrir Pasta*) e um `.jvl`.

A extensão acha sozinha o `jvl_lsp.py` (na pasta aberta ou acima do arquivo) e o
Python do `.venv` (`.venv/bin/python` no Linux/macOS, `.venv\Scripts\python.exe` no
Windows). Sem `.venv`, ela usa `python3` (Linux/macOS) ou `python` (Windows). Para
outro caminho, defina `joyfulVars.pythonPath` ou `joyfulVars.serverPath` nas
configurações. Se algo falhar, veja *Saída* → *Joyful Vars*.

### Reempacotar a extensão (precisa de Node.js)

```sh
cd editor/vscode
npm install
npx @vscode/vsce package --skip-license --allow-missing-repository
```

## Testes

```sh
python -m pytest tests -q
```

- `tests/programs/*.jvl`: programas compilados com `-O0` e `-O2`, executados e
  comparados com o `.out`. O `.in` opcional é a entrada padrão e o `.code` opcional
  é o código de saída esperado.
- `tests/test_errors.py`: erros léxicos, sintáticos e semânticos, com a linha
  esperada de cada um.
- `tests/test_cli.py`: a linha de comando (entrada padrão, IR na saída, executável
  gerado, mensagens de erro).
- `tests/test_niveis.py`: os exemplos por nível (acerto com saída esperada e
  cada erro com tipo e linha).
- `tests/test_ide.py`: hover, definição, símbolos e erros da análise para o editor,
  e uma conversa completa com o servidor LSP pela entrada/saída padrão.
- Os exemplos de `examples/` também são testados.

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
  ide.py                 análise para o editor: hover, definição, símbolos, erros
examples/                exemplos (soma, circulo, aluno, erros/ e os níveis
                         iniciante/, intermediario/, avancado/)
docs/                    especificação em PDF (e o HTML de origem) e as regras do
                         compilador (REGRAS.md e regras_compilador.pdf)
runtime/runtime.c        E/S, strings, conversões e erros de execução
jvc.py                   linha de comando
jvl_lsp.py               servidor de linguagem (LSP) para o editor
editor/vscode/           extensão do VS Code (cores e cliente do LSP)
scripts/gen_parser.py    regenera o parser
```

### Fases

As regras léxicas, sintáticas e semânticas e as regras de tradução para LLVM estão
detalhadas, com exemplos de erro e trechos de IR, em [docs/REGRAS.md](docs/REGRAS.md)
(também em PDF: [docs/regras_compilador.pdf](docs/regras_compilador.pdf)).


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
- **Linux e Windows.** No Linux (e em outros Unix) o objeto é gerado como código
  independente de posição (`reloc=pic`), porque o `gcc` liga executáveis PIE por
  padrão. No Windows o modelo de realocação padrão do LLVM é mantido.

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
