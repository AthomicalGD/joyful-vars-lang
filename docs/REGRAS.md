# Regras do compilador Joyful Vars

Este documento descreve as regras léxicas, sintáticas e semânticas do compilador
`jvc` e as regras de tradução da árvore sintática para LLVM IR (itens **a** e **b** da
etapa de desenvolvimento). Cada regra aponta para o arquivo que a implementa.

## 0. Visão geral das fases

```
código .jvl (entrada padrão)
   │
   ├─ 1. léxico ........ JoyLexer (compiler/lexer.py) sobre o lexer gerado de grammar/Lang.g4
   ├─ 2. sintático ..... LangParser gerado pelo ANTLR 4 (grammar/Lang.g4) → árvore sintática
   ├─ 3. semântico ..... visitor 1: compiler/collect.py  (types, funções, assinaturas)
   │                     visitor 2: compiler/semantic.py (tipos, escopo, constantes, retornos)
   ├─ 4. tradução ...... visitor 3: compiler/codegen.py  → LLVM IR (llvmlite)
   └─ 5. back-end ...... compiler/driver.py: otimização LLVM → objeto .o → gcc/clang
                         liga com runtime/runtime.c → executável
```

Cada fase só começa se a anterior terminou sem erro. Dentro de uma fase, todos os
erros são acumulados e impressos juntos, na **saída padrão**, no formato:

```
erro <léxico|sintático|semântico> na linha L, coluna C: mensagem
```

---

## 1. Regras léxicas

Implementação: regras em maiúsculas no fim de [grammar/Lang.g4](../grammar/Lang.g4),
mais o tratamento de quebras de linha em [compiler/lexer.py](../compiler/lexer.py).

### 1.1 Tokens

| Categoria | Tokens / expressão regular |
| --- | --- |
| Palavras reservadas | `int fp string bool chr arr fixed type method function returns nil own if else while with do break continue true false` |
| Identificador (`ID`) | `[A-Za-z_][A-Za-z0-9_]*` (sensível a maiúsculas) |
| Inteiro (`INT_LIT`) | `[0-9]+` |
| Real (`FP_LIT`) | `[0-9]+ '.' [0-9]+ ([eE] [+-]? [0-9]+)?` (exige dígito dos dois lados do ponto) |
| String (`STRING_LIT`) | `'"' ( '\\' . \| ~["\\\r\n] )* '"'` (não atravessa linha) |
| Caractere (`CHR_LIT`) | `'\'' ( '\\' . \| ~['\\\r\n] ) '\''` |
| Operadores de 2 caracteres | `-> ++ -- += -= *= /= %= ^= << >> <= >= == != && \|\|` |
| Operadores de 1 caractere | `< > = + - * / % ^ ! ~ & \| ? :` |
| Pontuação | `. , ; ( ) { } [ ]` |
| Quebra de linha (`NL`) | `'\r'? '\n'` (fim de sentença, ver 1.2) |
| Ignorados | espaços e tabulações; `// …` e `/* … */` (canal oculto) |
| `ERROR_CHAR` | qualquer outro caractere → **erro léxico** |

Como no ANTLR vale a regra do **casamento mais longo** e, no empate, a regra que vem
primeiro, `->` vira um token só (e não `-` seguido de `>`), `3.14` é `FP_LIT` (e não
`3` `.` `14`) e `while` é palavra reservada (e não `ID`).

### 1.2 Quebra de linha como fim de sentença

O `JoyLexer` sobrescreve `nextToken()` e **descarta** o `NL` nos casos em que a
sentença claramente continua:

1. dentro de `(` ou `[` ainda abertos;
2. depois de um operador binário, `=`, `op=`, `,`, `.`, `!` ou `~` (a linha termina "pedindo" um operando);
3. quando o `NL` repete o anterior (linhas em branco) ou vem antes do primeiro token;
4. quando o próximo token significativo é `else` (permite `}` numa linha e `else` na seguinte).

Um comentário de bloco que contém quebra de linha conta como `NL`. Assim a gramática
usa `sep` (= `NL` ou `;`) só entre sentenças, sem `NL*` espalhado.

### 1.3 Erros léxicos

| Situação | Mensagem |
| --- | --- |
| Caractere fora do alfabeto | `caractere inválido '#'` |
| String sem `"` final na mesma linha | `string não terminada (falta '"' antes do fim da linha)` |
| Literal `chr` vazio, com 2+ caracteres ou sem `'` final | `literal chr inválido ou não terminado` |
| Escape desconhecido em string ou chr | `escape inválido '\q'` |
| `@` sozinho dentro de string | `'@' solto na string; use '\@' para o caractere` |
| `@{` sem `}` | `'{' sem '}' correspondente na interpolação` |
| Literal inteiro que não cabe em 32 bits | `literal inteiro 3000000000 fora do intervalo de int` |

A interpolação (`"Total: @{a + b}"`, `"@c.saldo"`) é separada em
[compiler/interp.py](../compiler/interp.py). Cada trecho `@…` é analisado de novo pelo
lexer e pelo parser (regra `exprOnly`), com as posições ajustadas para a linha e a
coluna originais. Por isso os erros dentro de uma interpolação apontam para o lugar
certo do arquivo.

---

## 2. Regras sintáticas

Implementação: regras em minúsculas de [grammar/Lang.g4](../grammar/Lang.g4); parser
gerado pelo ANTLR 4.13.2 em `compiler/generated/`; montagem em
[compiler/parsing.py](../compiler/parsing.py).

### 2.1 Gramática (resumida, notação EBNF)

```ebnf
program     = sep* [ topDecl { sep+ topDecl } ] sep* EOF ;
sep         = NL | ";" ;
topDecl     = typeDecl | funcDecl | varDecl ;

typeDecl    = "type" ID "{" sep* [ member { sep+ member } ] sep* "}" ;
member      = methodDecl | varDecl { "," varDecl } ;
methodDecl  = "method" ID "(" [ "own" { "," param } | param { "," param } ] ")"
              "returns" retType block ;
funcDecl    = "function" ID "(" [ param { "," param } ] ")" "returns" retType block ;
param       = typeSpec [ "arr" ] ID ;
retType     = typeSpec | "nil" ;
typeSpec    = "int" | "fp" | "string" | "bool" | "chr" | ID  (* ID só se for nome de type *) ;

varDecl     = [ "fixed" ] typeSpec "arr" ID "=" expr          (* vetor: tamanho *)
            | [ "fixed" ] typeSpec ID [ "=" rhs ] ;           (* escalar ou instância *)

block       = "{" sep* [ stmt { sep+ stmt } ] sep* "}" ;
stmt        = varDecl
            | lvalue assignOp rhs
            | lvalue ( "++" | "--" )
            | ifStmt
            | "while" expr [ "with" action { "," action } ] "do" block
            | "->" [ rhs ]
            | "break" | "continue"
            | freeCall
            | expr ;
ifStmt      = "if" expr block [ "else" ( ifStmt | block ) ] ;
assignOp    = "=" | "+=" | "-=" | "*=" | "/=" | "%=" | "^=" ;
action      = lvalue assignOp expr | lvalue ( "++" | "--" ) | expr ;
lvalue      = ( ID | "own" ) { "." ID | "[" expr "]" } ;

rhs         = freeCall | expr ;
freeCall    = ( ID | "own" ) { "." ID | "[" expr "]" } expr { "," expr } ;  (* f a, b *)

expr        = expr "." ID | expr "[" expr "]" | expr "(" [ expr { "," expr } ] ")"
            | expr "^" expr                         (* associativo à direita *)
            | ( "-" | "+" | "!" | "~" ) expr
            | expr ( "*" | "/" | "%" ) expr
            | expr ( "+" | "-" ) expr
            | expr ( "<<" | ">>" ) expr
            | expr ( "<" | "<=" | ">" | ">=" ) expr
            | expr ( "==" | "!=" ) expr
            | expr "&" expr | expr "|" expr
            | expr "&&" expr | expr "||" expr
            | expr "?" expr ":" expr                (* associativo à direita *)
            | primary ;
primary     = INT_LIT | FP_LIT | STRING_LIT | CHR_LIT | "true" | "false"
            | ID | "own" | "(" expr ")" ;
```

### 2.2 Precedência e associatividade

No ANTLR 4, a **ordem das alternativas** de uma regra recursiva à esquerda define a
precedência: a primeira alternativa é a mais forte. A regra `expr` foi escrita em
ordem, da maior para a menor precedência:

| Nível | Operadores | Associatividade |
| --- | --- | --- |
| 1 | `()` `[]` `.` | esquerda |
| 2 | `^` | **direita** (`<assoc=right>`): `2^3^2 = 2^9` |
| 3 | `-` `+` `!` `~` (unários) | direita |
| 4 | `*` `/` `%` | esquerda |
| 5 | `+` `-` | esquerda |
| 6 | `<<` `>>` | esquerda |
| 7 | `<` `<=` `>` `>=` | esquerda |
| 8 | `==` `!=` | esquerda |
| 9 | `&` | esquerda |
| 10 | `\|` | esquerda |
| 11 | `&&` | esquerda |
| 12 | `\|\|` | esquerda |
| 13 | `? :` | **direita** |

Como `^` está acima do menos unário, `-2^2` é analisado como `-(2^2)` e vale `-4`.
Atribuição não aparece em `expr`: ela só existe como sentença (`stmt`), então
`a = b = 0` e `if x = 1 { }` são erros sintáticos.

### 2.3 Ambiguidades e como foram resolvidas

| Ambiguidade | Solução |
| --- | --- |
| `Circulo y` é uma declaração ou a chamada `Circulo(y)` sem parênteses? | Uma **pré-varredura dos tokens** coleta todo `type Nome` do arquivo, e o predicado semântico `{self.isTypeName()}?` em `typeSpec` só aceita `ID` se ele for nome de type (como o `typedef` em C). |
| `f -1` é `f(-1)` ou `f - 1`? | `stmt` e `rhs` tentam primeiro `freeCall`. O visitor 2 consulta a tabela de símbolos: se `f` é função, é a chamada `f(-1)`; se é variável, o trecho é **reanalisado** como expressão comum (`f - 1`). |
| `f (a) + 1`: o argumento é `(a)` ou `(a) + 1`? | Parêntese **colado** ao nome (`f(a)`) é chamada comum dentro de expressão. Com espaço, segue o estilo Ruby: o argumento é `(a) + 1`. |
| `}` e `else` em linhas diferentes | O lexer descarta o `NL` antes de `else` (regra 1.2.4). |

### 2.4 Erros sintáticos

O `ErrorListener` próprio (`_Listener` em `parsing.py`) troca as mensagens do ANTLR por:

| Situação | Mensagem |
| --- | --- |
| Token fora do lugar | `token inesperado '{'` (ou `quebra de linha`, `fim do arquivo`) |
| Chamada sem parênteses dentro de expressão (`n * fatorial n - 1`) | `chamada sem parênteses dentro de expressão: use fatorial(...); sem parênteses só em sentença isolada ou no lado direito inteiro de '=' ou '->'` |

Depois da dica de chamada sem parênteses, os erros em cascata da mesma linha são
omitidos.

---

## 3. Regras semânticas

Implementação: duas passagens sobre a árvore.

- **Visitor 1** — [compiler/collect.py](../compiler/collect.py): registra os nomes de
  todos os types e funções, depois as assinaturas (atributos, métodos, parâmetros,
  retornos). Por isso types e funções podem ser usados antes da declaração.
- **Visitor 2** — [compiler/semantic.py](../compiler/semantic.py): percorre os corpos
  com uma pilha de escopos, calcula o tipo de cada expressão e anota a árvore para o
  gerador de código (tipo de cada nó, símbolo resolvido, conversões implícitas,
  chamadas).
- Expressões constantes são avaliadas em tempo de compilação por
  [compiler/consteval.py](../compiler/consteval.py).

Um tipo especial de erro (`<erro>`) é propagado pelas expressões com problema, para
que um único erro não gere uma cascata de mensagens.

### 3.1 Declarações, nomes e escopo

| # | Regra | Exemplo de erro |
| --- | --- | --- |
| S1 | Todo nome usado precisa estar declarado e visível. | `'total' não declarado` |
| S2 | Um nome não pode ser declarado duas vezes no mesmo bloco. | `'a' já declarado neste bloco` |
| S3 | Busca do nome: bloco mais interno → blocos externos → parâmetros → atributos (método com `own`) → globais. Uma local pode sombrear um nome de fora. | — |
| S4 | Variáveis e parâmetros não podem ter nome de função, type ou nativa. | `'len' é uma função nativa e não pode ser redeclarada` |
| S5 | Funções e types têm nomes únicos no programa (sem sobrecarga). | `função 'f' já declarado como função` |
| S6 | Globais são visíveis só a partir da declaração; seu valor inicial deve ser constante. | `valor inicial da global 'x' deve ser constante` |
| S7 | Nome de type usado como tipo precisa existir. Como o parser só aceita como tipo os nomes coletados na pré-varredura (seção 2.3), `Ponto3D p` com `Ponto3D` inexistente já falha na sintaxe. | erro sintático: `token inesperado 'p'` |

### 3.2 Tipos e conversões

Conversões **implícitas** permitidas (em atribuição, inicialização, argumento,
retorno e operandos): somente `int → fp`, `chr → int` e `chr → fp`. Qualquer outra
exige `toint`, `tofp`, `tostr` ou `tochr`.

| # | Regra | Exemplo de erro |
| --- | --- | --- |
| T1 | O valor atribuído deve ter o tipo do alvo ou uma conversão implícita para ele. | `inicialização de 'metade': esperado int, encontrado fp` |
| T2 | Aritméticos `+ - * /`: operandos numéricos; o resultado é `fp` se houver um `fp`, senão `int`. | `'-' exige números, encontrado string e int` |
| T3 | `%` e operadores de bits `& \| << >> ~`: só `int`. | `'%' exige int, encontrado fp` |
| T4 | `^`: numéricos; `int ^ int` com expoente constante negativo vira `fp` (`2^-1 = 0.5`). | `'^' exige números, encontrado bool e int` |
| T5 | `string + x`: concatenação; `x` deve ser de tipo básico. | `concatenação com Ponto` |
| T6 | Relacionais `< <= > >=`: dois números, dois `chr` ou duas strings. | `'<' não compara string com int` |
| T7 | `==` e `!=`: como T6, e também dois `bool`. | `'!=' não compara string com int` |
| T8 | `! && \|\|` exigem e devolvem `bool`. | `'!' exige bool, encontrado int` |
| T9 | `-` e `+` unários: só números. | `'-' unário exige número, encontrado bool` |
| T10 | `?:`: condição `bool` e ramos de tipos compatíveis. | `ramos do '?:' com tipos incompatíveis (int e string)` |
| T11 | Atribuição composta: a operação deve ser válida e o resultado caber no alvo. | `'+=' inválido entre int e string` |
| T12 | Interpolação `@` só aceita valores de tipo básico. | `interpolação exige tipo básico, encontrado Ponto` |

### 3.3 Constantes (`fixed`)

| # | Regra | Exemplo de erro |
| --- | --- | --- |
| C1 | Constante precisa de valor inicial. | `constante 'LIMITE' sem valor` |
| C2 | Constante (global, local ou atributo) não pode ser alterada, nem por `++`, `op=` ou ação do `with`. | `'MAX' é constante (fixed) e não pode ser alterada` |
| C3 | Vetores não podem ser `fixed`. | `vetores não podem ser fixed` |
| C4 | Expressões constantes (valor de global, tamanho de vetor global, valor de atributo) são avaliadas na compilação e só podem usar literais, constantes `fixed` e operadores. | `tamanho de vetor global deve ser constante: 'n' não é uma constante conhecida aqui` |

### 3.4 Vetores

| # | Regra | Exemplo de erro |
| --- | --- | --- |
| V1 | O tamanho é `int` e maior que zero (constante, se global ou atributo). | `tamanho do vetor deve ser maior que zero` |
| V2 | Índice deve ser `int` e só se aplica a vetor. | `índice aplicado a int` |
| V3 | Não há atribuição entre vetores inteiros nem conversão de vetor. | `não há atribuição entre vetores inteiros` |
| V4 | Função não devolve vetor (a gramática nem aceita `returns int arr`). | erro sintático |

### 3.5 Types (classes)

| # | Regra | Exemplo de erro |
| --- | --- | --- |
| P1 | Atributos e métodos têm nomes únicos dentro do type; método não repete nome de atributo. | `método 'm' repetido em 'Conta' (não há sobrecarga)` |
| P2 | Acesso `obj.nome` exige que `obj` seja instância e que o membro exista. | `'Ponto' não tem atributo 'z'` |
| P3 | Um type não pode conter a si mesmo, nem indiretamente (`A → B → C → A`). | `type 'A' contém a si mesmo (A -> B -> C -> A)` |
| P4 | `own` só existe em método declarado com `own`; não se atribui a `own`. | `'own' só existe em método com own` |
| P5 | Método com `own` precisa de instância; `Tipo.m()` só para método sem `own`. | `'Conta.depositar' usa own e precisa de uma instância` |
| P6 | Método não é valor: dentro de expressão precisa de `()` (`2.0 * c.area`). | `método 'area' usado como valor; dentro de expressões use '()'` |

### 3.6 Funções, chamadas e retornos

| # | Regra | Exemplo de erro |
| --- | --- | --- |
| F1 | Chamar só o que é função, método ou nativa. | `'x' é variável, não função` · `função 'fatorial' não declarada` |
| F2 | Número de argumentos igual ao de parâmetros. | `'Ponto.soma' espera 0 argumento(s), recebeu 1` |
| F3 | Cada argumento compatível com o parâmetro (vetor: mesmo tipo de elemento). | `argumento 'v': esperado int arr, encontrado Ponto` |
| F4 | Função com retorno: todo caminho termina em `-> valor` do tipo declarado. `while true` sem `break` conta como caminho que não chega ao fim. | `'sinal' deve terminar em '-> valor' em todos os caminhos` |
| F5 | Função `returns nil` não devolve valor e não pode ser usada como valor. | `'linha' returns nil: use '->' sem valor` · `inicialização de 'x': a chamada não devolve valor (returns nil)` |
| F6 | Nativas têm aridade e tipos fixos (`len` aceita `string` ou `arr`, `sqrt` aceita `fp`...). | `'outline' espera 0 ou 1 argumento(s), recebeu 2` |
| F7 | `enter()` recebe o tipo do alvo da atribuição; fora disso devolve `string`. | — |
| F8 | Função usada sem `()` dentro de expressão é erro (`2 * f`); sem parênteses, só em sentença isolada ou no lado direito inteiro. Atenção: `int x = f + 1` não é erro, é a chamada `f(+1)` no estilo Ruby. | `'f' é função; dentro de expressões use 'f(...)'` |

### 3.7 Controle de fluxo e sentenças

| # | Regra | Exemplo de erro |
| --- | --- | --- |
| L1 | Condição de `if`, `while` e `?:` deve ser `bool` (um `int` não vale como condição). | `condição do if deve ser bool, encontrado int` |
| L2 | `break` e `continue` só dentro de laço. | `'break' fora de laço` |
| L3 | Uma expressão solta só vale como sentença se for chamada. | `expressão não é uma sentença (esperada chamada ou atribuição)` |

### 3.8 Programa

| # | Regra | Exemplo de erro |
| --- | --- | --- |
| M1 | Existe exatamente uma `function main()`. | `o programa não tem 'function main() returns nil'` |
| M2 | `main` não recebe parâmetros e devolve `nil` ou `int` (código de saída). | `'main' não recebe parâmetros` · `'main' deve retornar nil ou int` |

### 3.9 Verificações em tempo de execução

O que não dá para decidir na compilação vira código de verificação no executável
(mensagem na saída de erro, código de saída 1):

| Verificação | Mensagem |
| --- | --- |
| Índice fora do vetor | `erro em tempo de execucao (linha 4): indice 3 fora do vetor de tamanho 3` |
| Divisão ou resto inteiro por zero | `... divisao por zero` |
| Tamanho de vetor local ≤ 0 | `... tamanho de vetor invalido: 0` |
| `enter()`, `toint`, `tofp` com texto inválido | `... nao foi possivel converter "abc" para int` |
| Expoente negativo em `int ^ int` calculado em execução | `... 2 ^ -1: expoente negativo em potencia int` |

---

## 4. Regras de tradução para LLVM IR

Implementação: [compiler/codegen.py](../compiler/codegen.py) (visitor 3), usando a
biblioteca **llvmlite**. O gerador não faz análise: ele lê as anotações deixadas
pelo visitor 2 (tipo de cada nó, símbolo, conversões, chamadas). Os trechos abaixo
são IR real, gerado com `python jvc.py -O0` (sem otimização).

### 4.1 Tipos

| Joyful Vars | LLVM | Observação |
| --- | --- | --- |
| `int` | `i32` | |
| `fp` | `double` | |
| `bool` | `i1` | |
| `chr` | `i8` | |
| `string` | `ptr` (para `i8`, terminada em `\0`) | alocada com `malloc` no runtime |
| `T arr` (local ou parâmetro) | `{ ptr, i64 }` | "visão": ponteiro para os dados e tamanho |
| `T arr` (global ou atributo) | `[N x T]` | guardado *inline* |
| `type Ponto` | `%T.Ponto = type { i32, i32 }` | struct identificada, atributos na ordem |
| `nil` | `void` | |

### 4.2 Estrutura do programa

| Construção | Tradução |
| --- | --- |
| variável global `int total = 0` | `@g.total = internal global i32 0` (constantes `fixed` viram `constant`) |
| `function dobro(int n) returns int` | `define internal i32 @fn.dobro(i32 %n)` |
| `method soma(own)` de `Ponto` | `define internal i32 @Ponto_soma(ptr %own)`: `own` vira o 1º parâmetro |
| ponto de entrada | `define i32 @main()` do C chama `@rt_init`, `@fn.main`, `@rt_exit` e devolve 0 (ou o `int` de `main`) |
| literal string | constante global `@.str.N = private unnamed_addr constant [k x i8] c"...\00"` |
| variável local / parâmetro | `alloca` no bloco `entry` + `store`/`load` (o `mem2reg` do `-O2` promove para registradores) |

```llvm
define internal i32 @fn.dobro(i32 %n) {
entry:
  %n.1 = alloca i32, align 4
  br label %body
body:
  store i32 %n, ptr %n.1, align 4
  %.4 = load i32, ptr %n.1, align 4
  %.5 = mul i32 %.4, 2
  ret i32 %.5
}
```

### 4.3 Expressões

| Construção | Tradução |
| --- | --- |
| `a + b` (int) / (fp) | `add` / `fadd` (idem `sub`, `mul`; `fsub`, `fmul`) |
| `a / b`, `a % b` (int) | teste `icmp eq b, 0` → bloco `div.zero` (chama `rt_div_zero`) ou `div.ok` com `sdiv` / `srem` |
| `a / b` (fp) | `fdiv` |
| `a ^ b` (int) / (fp) | `call @rt_ipow(a, b, linha)` / `call @llvm.pow.f64(a, b)` |
| `-x`, `!b`, `~x` | `sub 0, x` ou `fneg`; `xor b, true`; `xor x, -1` |
| `<< >> & \|` | `shl`, `ashr`, `and`, `or` (deslocamento mascarado com `& 31`) |
| comparação int / fp / string | `icmp slt…` / `fcmp olt…` / `call @rt_strcmp` + `icmp` com 0 |
| conversão implícita `int → fp` | `sitofp i32 … to double` (`chr → int`: `zext`) |
| `string + x` | `x` vira texto (`rt_int_to_str`, `rt_fp_to_str`…) e `call @rt_concat` |
| `"@a e @{b}"` | concatenação das partes, como acima |
| `p.x` | `getelementptr %T.Ponto, ptr %p, i32 0, i32 0` + `load` |
| `v[i]` | teste `icmp ult i, tamanho` → `idx.ok` (`getelementptr`) ou `idx.err` (`rt_index_error`) |
| `a && b`, `a \|\| b` | curto-circuito com desvios e `phi` (ver abaixo) |
| `c ? x : y` | blocos `cond.then` / `cond.else` / `cond.end` com `phi` |

Curto-circuito de `total > 4 && i == 3`: o lado direito só é avaliado se o esquerdo
for verdadeiro, e o `phi` escolhe o resultado conforme o bloco de onde veio.

```llvm
  %.18 = icmp sgt i32 %.17, 4
  br i1 %.18, label %and.rhs.6, label %and.end.7
and.rhs.6:
  %.20 = load i32, ptr %i, align 4
  %.21 = icmp eq i32 %.20, 3
  br label %and.end.7
and.end.7:
  %.23 = phi i1 [ false, %while.end.5 ], [ %.21, %and.rhs.6 ]
```

### 4.4 Sentenças e controle de fluxo

| Construção | Tradução |
| --- | --- |
| `x = e` | `store` do valor (já convertido) no endereço de `x` |
| `x += e`, `x++` | `load` → operação → `store` |
| `if c { A } else { B }` | `br i1 c, %if.then, %if.else`; os dois terminam em `br %if.end` |
| `else if` | um novo `if` dentro do bloco `if.else` |
| `while c with a do { B }` | blocos `while.cond → while.body → while.step → while.cond`, saída em `while.end` |
| `while c do { B }` (sem `with`) | o corpo volta direto para `while.cond` |
| `break` / `continue` | `br %while.end` / `br %while.step` (o `continue` ainda executa a ação do `with`) |
| `-> e` / `->` | `ret tipo e` / `ret void` |

```llvm
; int i = 0
; while i < 3 with i++ do { total += dobro(i) }
  store i32 0, ptr %i, align 4
  br label %while.cond.2
while.cond.2:
  %.4 = load i32, ptr %i, align 4
  %.5 = icmp slt i32 %.4, 3
  br i1 %.5, label %while.body.3, label %while.end.5
while.body.3:
  %.7 = load i32, ptr @g.total, align 4
  %.8 = load i32, ptr %i, align 4
  %.9 = call i32 @fn.dobro(i32 %.8)
  %.10 = add i32 %.7, %.9
  store i32 %.10, ptr @g.total, align 4
  br label %while.step.4
while.step.4:                         ; ação do with: i++
  %.13 = load i32, ptr %i, align 4
  %.14 = add i32 %.13, 1
  store i32 %.14, ptr %i, align 4
  br label %while.cond.2
while.end.5:
```

### 4.5 Chamadas, métodos e passagem de parâmetros

| Construção | Tradução |
| --- | --- |
| `f(a, b)` ou `f a, b` | `call @fn.f(a, b)` (os dois estilos geram o mesmo código) |
| `p.soma()` | `call @Ponto_soma(ptr %p)`: o endereço da instância é o `own` |
| parâmetro básico ou instância | por valor (cópia) |
| parâmetro vetor | por referência: passa a visão `{ ptr, i64 }` |
| atributo dentro de método | `getelementptr` a partir de `%own` |

```llvm
define internal i32 @Ponto_soma(ptr %own) {
body:
  %.3 = getelementptr %T.Ponto, ptr %own, i32 0, i32 0     ; x
  %.4 = load i32, ptr %.3, align 4
  %.5 = getelementptr %T.Ponto, ptr %own, i32 0, i32 1     ; y
  %.6 = load i32, ptr %.5, align 4
  %.7 = add i32 %.4, %.6
  ret i32 %.7
}
```

### 4.6 Funções nativas → runtime

As nativas viram chamadas a funções C de [runtime/runtime.c](../runtime/runtime.c),
ligado ao programa no fim. Funções que podem falhar recebem o número da linha, para a
mensagem de erro de execução.

| Nativa | Tradução |
| --- | --- |
| `int n = enter()` | `call @rt_read_line()` + `call @rt_str_to_int(ptr, linha)` (conforme o tipo do alvo: `rt_str_to_fp`, `rt_str_to_bool`, `rt_str_to_chr`) |
| `out x` / `outline x` | `rt_out_int`, `rt_out_fp`, `rt_out_str`, `rt_out_bool`, `rt_out_chr` (+ `rt_out_nl`) |
| `len(s)` / `len(v)` | `rt_strlen` / campo de tamanho da visão do vetor |
| `toint`, `tofp`, `tostr`, `tochr` | `fptosi` (fp→int), `sitofp` (int→fp), `trunc` (int→chr), ou `rt_str_to_*` / `rt_*_to_str` para strings |
| `sqrt(x)`, `abs(x)` | `call @llvm.sqrt.f64`; `abs` com comparação e `select` |
| `substr(s, i, n)` | `rt_substr(s, i, n, linha)` |
| vetor local `int arr v = n` | `rt_alloc_array(n, tamanho_do_elemento, linha)` |

### 4.7 Do IR ao executável

[compiler/driver.py](../compiler/driver.py):

1. o IR é validado (`verify`) e otimizado pelo *pass builder* do LLVM (`-O2` por
   padrão; `-O0` desliga);
2. o LLVM emite um objeto `.o` para o sistema atual (no Linux, com código
   independente de posição, porque o `gcc` liga executáveis PIE por padrão);
3. `gcc` (ou `clang`) liga o objeto ao `runtime.o` e à biblioteca matemática (`-lm`),
   gerando `programa` (Linux/macOS) ou `programa.exe` (Windows);
4. o IR final é impresso na saída padrão.
