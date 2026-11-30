# Especificação da Linguagem — estilo C

Nov 27, 2026 · João Pedro Saleh e Lucas Vilarinho

## Visão geral e convenções léxicas

A linguagem é imperativa, estaticamente tipada e com sintaxe derivada de C, mas sem ponto e vírgula, sem parênteses em condições e com chamadas de função no estilo Ruby. Todo programa é um único arquivo-fonte com uma função `main`.

**Compilação em duas passagens.** Na primeira passagem, o compilador registra na tabela de símbolos todos os `type`s (com atributos e assinaturas de métodos) e todas as `function`s. Na segunda, analisa os corpos e gera o código. Por isso `type`s e `function`s podem ser declarados em qualquer ponto do arquivo, em qualquer ordem, e usados antes da declaração, sem protótipos; variáveis globais continuam visíveis só a partir da declaração, como em C.

**Fim de sentença.** Cada sentença termina na quebra de linha. O `;` é opcional e serve apenas para pôr duas sentenças na mesma linha. Uma expressão continua na linha seguinte quando a linha termina em operador binário, `,` ou `(` aberto.

**Comentários.** `// até o fim da linha` e `/* bloco */`, como em C.

**Identificadores.** `[A-Za-z_][A-Za-z0-9_]*`, sensíveis a maiúsculas. Por convenção, nomes de `type` começam com maiúscula (`Circulo`) e constantes são escritas em caixa alta (`MAX`).

**Palavras reservadas.**

```
int  fp  string  bool  chr  arr  fixed  type  method  function
returns  nil  own  if  else  while  with  do  break  continue
true  false
```

Nomes de funções nativas (`enter`, `out`, `len` etc.) não são reservados, mas não podem ser redeclarados.

**Literais.**

| Tipo | Exemplos | Observação |
| --- | --- | --- |
| `int` | `0`, `42`, `1000` | Decimal |
| `fp` | `3.14`, `0.5`, `1.0e-3` | Exige dígito antes e depois do ponto |
| `string` | `"Olá"`, `"Area = @y.area()"` | Escapes `\n \t \" \\ \@`; aceita interpolação com `@` (seção III) |
| `chr` | `'a'`, `'\n'` | Um caractere entre aspas simples |
| `bool` | `true`, `false` | — |
| ausência de retorno | `nil` | Só como tipo de retorno de subprogramas |

**Símbolos.** `-> ( ) { } [ ] , . ? :` e os operadores da seção II.

## I. Tipos e declarações

Toda variável é declarada com `tipo nome`, e a inicialização com `= valor` é opcional. Sem inicialização, a variável recebe o valor padrão do tipo.

```
int idade = 20
fp saldo            // recebe 0.0
string nome = "Ana"
bool ativo = true
chr letra = 'x'
```

### Tipos básicos

| Tipo | Representa | Valor padrão |
| --- | --- | --- |
| `int` | Inteiro com sinal de 32 bits | `0` |
| `fp` | Ponto flutuante IEEE 754 de 64 bits | `0.0` |
| `string` | Cadeia de caracteres de tamanho dinâmico | `""` |
| `bool` | `true` ou `false` | `false` |
| `chr` | Um caractere de 8 bits | `'\0'` |

**Conversões implícitas.** `int` → `fp` e `chr` → `int` acontecem automaticamente em expressões e atribuições. Qualquer outra conversão (por exemplo `fp` → `int`) exige uma função nativa (`toint`, `tofp`, `tostr`, `tochr`).

### Vetores (`arr`)

Um vetor é declarado com `tipo arr nome = tam`, onde `tam` é uma expressão `int` maior que zero. Vetores não têm inicialização literal: todos os elementos começam com o valor padrão do tipo.

```
int arr notas = 10        // notas[0] .. notas[9], todos 0
Circulo arr discos = 3    // vetor de instâncias
notas[2] = 7
out len(notas)            // 10
```

- O índice começa em `0`; acesso fora do intervalo é erro em tempo de execução.
- O tamanho de um vetor global deve ser uma expressão constante; o de um vetor local pode ser qualquer expressão `int`.
- Não há vetor de vetor nem atribuição entre vetores inteiros (`a = b` é erro), como em C.

### Classes (`type`)

Um `type` agrupa atributos e métodos, declarados em qualquer ordem dentro das chaves.

```
type Conta {
    string titular, fp saldo

    method depositar(own, fp valor) returns nil {
        saldo += valor
    }

    fixed fp TAXA = 0.02

    method saldoLiquido(own) returns fp {
        -> saldo * (1 - TAXA)
    }
}
```

- **Atributos**: `tipo nome`, separados por vírgula ou por linha. Um atributo pode ter valor inicial constante; sem ele, recebe o padrão do tipo. Atributos `arr` e `fixed` seguem as mesmas regras das variáveis.
- **Métodos**: `method nome(own, tipo p1, tipo p2, ...) returns tipo_ret { ... }`. O parâmetro `own`, quando presente, é sempre o primeiro, não tem tipo escrito e referencia a instância que chamou o método.
- **Acesso a membros**: dentro de um método com `own`, os atributos e os outros métodos da instância podem ser usados pelo nome (`saldo`) ou por `own.saldo`. Um método sem `own` não acessa atributos.
- **Retorno**: `-> expressão` devolve um valor do tipo declarado em `returns`. Um método `returns nil` é um subprograma e não devolve valor.
- **Instâncias**: declarar `Conta c` já cria a instância, com todos os atributos nos valores iniciais. Instâncias têm semântica de valor, como `struct` em C: `c2 = c` copia todos os atributos.
- **Visibilidade**: todos os membros são públicos. Um `type` pode conter atributos de outro `type`, mas não de si mesmo.

```
Conta c
c.titular = "Ana"
c.depositar 100.0          // own = c
out c.saldoLiquido()       // 98.0
```

## II. Operadores e precedência

Os operadores e a precedência são os de C, com uma única mudança: `^` é exponenciação, associativa à direita e mais forte que o menos unário. Assim, `-x^2` vale `-(x^2)` e `2^3^2` vale `2^(3^2) = 512`.

### Tabela de precedência (da maior para a menor)

| Nível | Operadores | Aridade | Associatividade | Descrição |
| --- | --- | --- | --- | --- |
| 1 | `()` `[]` `.` | pós-fixo | esquerda | Chamada, índice, acesso a membro |
| 2 | `^` | binário | direita | Exponenciação |
| 3 | `-` `+` `!` `~` | unário | direita | Negação, identidade, não lógico, complemento bit a bit |
| 4 | `*` `/` `%` | binário | esquerda | Multiplicação, divisão, resto |
| 5 | `+` `-` | binário | esquerda | Soma (e concatenação de string), subtração |
| 6 | `<<` `>>` | binário | esquerda | Deslocamento de bits |
| 7 | `<` `<=` `>` `>=` | binário | esquerda | Relacionais |
| 8 | `==` `!=` | binário | esquerda | Igualdade |
| 9 | `&` | binário | esquerda | E bit a bit |
| 10 | `\|` | binário | esquerda | OU bit a bit |
| 11 | `&&` | binário | esquerda | E lógico (curto-circuito) |
| 12 | `\|\|` | binário | esquerda | OU lógico (curto-circuito) |
| 13 | `? :` | ternário | direita | Condicional |
| 14 | `=` `+=` `-=` `*=` `/=` `%=` `^=` `++` `--` | sentença | — | Atribuição (só como sentença, ver seção IV) |

Como `^` virou potência, o XOU bit a bit de C não tem operador; ele fica disponível como a função nativa `bxor(a, b)`.

### Regras de tipo

- **Aritméticos** (`+ - * / %` e `^`): com dois `int`, o resultado é `int`; se houver um `fp`, o outro é promovido e o resultado é `fp`. `int / int` trunca em direção a zero, como em C. `%` aceita só `int`.
- **Potência**: `int ^ int` com expoente não negativo dá `int`; qualquer outro caso dá `fp` (`2 ^ -1` vale `0.5`).
- **Concatenação**: `string + x` converte `x` (de qualquer tipo básico) para texto e concatena.
- **Relacionais e igualdade**: comparam números, `chr` e `string` (ordem lexicográfica); o resultado é `bool`.
- **Lógicos** (`! && ||`): exigem e devolvem `bool`. Diferente de C, um `int` não vale como condição.
- **Bit a bit** (`~ & | << >>`): só `int`.

```
int a = 7 / 2            // 3
fp  b = 7 / 2.0          // 3.5
fp  area = pi * r^2      // ^ antes de *
bool ok = !(a > 2) || b == 3.5
string s = "a = " + a    // "a = 3"
```

## III. Funções nativas

A entrada é feita por `enter()` e a saída por `out(x)`; as demais nativas cobrem tamanho, conversão e matemática básica. Todas podem ser chamadas sem parênteses nas mesmas condições das funções do usuário (seção IV).

### Entrada: `enter()`

`enter()` lê uma linha do teclado (sem o `\n` final) e a converte para o tipo esperado pelo contexto.

```
fp x = enter()        // lê e converte para fp
int n = enter()       // lê e converte para int
notas[i] = enter()    // converte para o tipo do elemento
string s = enter()    // texto puro
```

- O contexto é o tipo do alvo da inicialização ou atribuição. Fora desse caso (dentro de outra expressão), `enter()` devolve `string`.
- Se o texto não puder ser convertido (por exemplo `"abc"` para `int`), ocorre erro em tempo de execução.
- Para `bool`, são aceitos `true` e `false`; para `chr`, o primeiro caractere da linha.

### Saída: `out(x)`

`out(x)` imprime o valor de qualquer tipo básico no terminal, sem quebra de linha automática. `outline(x)` faz o mesmo e acrescenta `\n`.

```
out("Escreva o raio: ")
out "Olá\n"            // mesma coisa, sem parênteses
outline 3.5               // imprime 3.5 e quebra a linha
```

Um `fp` é impresso com a menor representação que preserva o valor (`3.5`, `0.1`, `1e+20`); um `bool` como `true`/`false`.

### Interpolação em strings

Dentro de qualquer literal de string, `@` insere o valor de uma expressão convertido para texto.

| Forma | O que captura | Exemplo |
| --- | --- | --- |
| `@nome` | Um identificador seguido de `.membro`, `[índice]` e `(args)` encadeados | `"Area = @y.area()"`, `"Nota: @notas[i]"` |
| `@{expressão}` | Qualquer expressão | `"Total: @{a + b}"` |
| `\@` | O caractere `@` literal | `"joao\@email.com"` |

A forma curta para no primeiro caractere que não continua a cadeia: em `"@nome: ok"`, só `nome` é interpolado.

### Utilidades

| Função | Recebe | Devolve | Descrição |
| --- | --- | --- | --- |
| `len(x)` | `string` ou `arr` | `int` | Número de caracteres ou de elementos |
| `toint(x)` | `fp`, `string`, `chr` | `int` | Converte; `fp` é truncado |
| `tofp(x)` | `int`, `string` | `fp` | Converte |
| `tostr(x)` | qualquer tipo básico | `string` | Converte para texto |
| `tochr(x)` | `int` | `chr` | Caractere de código `x` |
| `abs(x)` | `int` ou `fp` | mesmo tipo | Valor absoluto |
| `sqrt(x)` | `fp` | `fp` | Raiz quadrada |
| `bxor(a, b)` | `int`, `int` | `int` | XOU bit a bit |
| `substr(s, i, n)` | `string`, `int`, `int` | `string` | `n` caracteres a partir da posição `i` |

## IV. Sentenças

Há quatro tipos de sentença: atribuição, seleção (`if`), repetição (`while`) e chamada de função, além de `->`, `break` e `continue`. Condições não levam parênteses e todo bloco é delimitado por `{ }`, mesmo com uma única sentença.

### Atribuição

```
x = 10
x += 2          // também -= *= /= %= ^=
x++             // incremento
notas[i] = 7
y.raio = 2.5
```

Atribuição é sentença, não expressão: `a = b = 0` e `if x = 1 { }` são erros. O lado esquerdo deve ser variável, elemento de vetor ou atributo, e não pode ser `fixed`. O valor é convertido para o tipo do alvo quando a conversão implícita existe (seção I).

### Seleção: `if`, `else if`, `else`

```
if media >= 7.0 {
    out "Aprovado\n"
} else if media >= 5.0 {
    out "Recuperação\n"
} else {
    out "Reprovado\n"
}
```

A condição vai de `if` até a `{`, que deve ficar na mesma linha, e precisa ser `bool`. O `else` pode vir na mesma linha da `}` anterior ou na seguinte.

### Repetição: `while ... with ... do`

```
while condicao with acao do {
    corpo
}
```

1. Avalia `condicao`; se for `false`, o laço termina.
2. Executa `corpo`.
3. Executa `acao`, se houver, e volta ao passo 1.

O `with acao` pode ser omitido, e o laço vira um `while` comum. A ação é uma atribuição ou chamada com parênteses; várias ações são separadas por vírgula.

```
int i = 0
while i < 10 with i++ do {          // equivale ao for de C
    out "@i "
}

while i > 0 && j < n with i--, j++ do {
    ...
}

string r = ""
while r != "sair" do {              // sem ação
    r = enter()
}
```

`break` sai do laço mais interno. `continue` pula o resto do corpo, mas ainda executa a ação do `with`, como o incremento de um `for` em C.

### Chamada de função e método

As chamadas seguem o estilo Ruby: os parênteses são opcionais em duas posições.

| Posição | Sem parênteses | Com parênteses |
| --- | --- | --- |
| Sentença isolada | `out "Oi"`, `c.depositar 50.0, "pix"` | `out("Oi")` |
| Lado direito inteiro de declaração, atribuição ou `->` | `fp m = media notas, 10` | `fp m = media(notas, 10)` |
| Dentro de uma expressão maior, condição ou ação de `with` | não permitido | `if fat(5) > 100 { }` |

- Os argumentos começam na mesma linha do nome e são separados por vírgula.
- Uma função sem parâmetros pode ser chamada só pelo nome nas posições acima (`limpar`, `fp a = y.area`).
- Como funções não são valores, um nome de função nunca é operando: `f -1` é sempre a chamada `f(-1)`. O compilador resolve isso pela tabela de símbolos.
- Em métodos, a instância antes do `.` é passada como `own`; ela não aparece na lista de argumentos.

## V. Funções, escopo e constantes

Funções têm a mesma forma dos métodos, trocando `method` por `function`, sem `own` e sempre fora de qualquer `type`. O escopo segue C: globais no nível do arquivo, locais por bloco.

### Declaração de função

```
function nome(tipo p1, tipo p2, ...) returns tipo_ret {
    ...
    -> valor
}
```

- **Com retorno**: `returns int`, `returns Circulo` etc. `->` pode aparecer em qualquer ponto do corpo e encerra a função; todo caminho de execução precisa terminar em `-> expressão`, senão há erro de compilação.
- **Subprograma**: `returns nil` e nenhum `-> valor`. Um `->` sozinho é permitido para sair mais cedo.
- **Parâmetros**: `tipo nome`. Tipos básicos e instâncias de `type` são passados por valor (cópia). Vetores são declarados sem tamanho (`int arr v`) e passados por referência, como em C.
- **Retorno de vetor**: não permitido; funções devolvem tipos básicos ou instâncias.
- **Recursão** é permitida. Não há sobrecarga: cada nome de função é único no programa.
- **Visibilidade**: funções e `type`s podem ser declarados em qualquer ponto do arquivo e usados antes da declaração, graças à compilação em duas passagens; não há protótipos.

```
function fatorial(int n) returns int {
    if n <= 1 {
        -> 1
    }
    -> n * fatorial(n - 1)
}

function linha(int n) returns nil {
    if n <= 0 {
        ->                      // saída antecipada
    }
    while n > 0 with n-- do {
        out "-"
    }
    outline ""
}
```

### Escopo de variáveis

| Onde é declarada | Visível em | Tempo de vida |
| --- | --- | --- |
| Fora de funções e `type`s (global) | Da declaração até o fim do arquivo, em todas as funções e métodos | Programa inteiro |
| Parâmetro | Corpo da função ou método | Uma chamada |
| Dentro de um bloco `{ }` (local) | Da declaração até a `}` do bloco | Até sair do bloco |
| Atributo de `type` | Métodos com `own` (pelo nome) e qualquer código via `instância.atributo` | Igual ao da instância |

- Um nome é resolvido nesta ordem: local do bloco mais interno → blocos externos → parâmetros → atributos (só em método com `own`) → globais.
- Uma local pode sombrear uma global com o mesmo nome. Redeclarar um nome no mesmo bloco é erro.
- Locais não podem ter o nome de uma função ou `type`.
- O valor inicial de uma global deve ser uma expressão constante (literais, outras constantes e operadores). Locais aceitam qualquer expressão.

### Constantes (`fixed`)

`fixed` antes do tipo declara uma constante. A inicialização passa a ser obrigatória e qualquer atribuição posterior é erro de compilação.

```
fixed fp PI = 3.14159
fixed int MAX = 100
fixed string VERSAO = "1.0"

fixed int LIMITE          // erro: constante sem valor
PI = 3                    // erro: atribuição a constante
```

Constantes podem ser globais, locais ou atributos. Vetores não podem ser `fixed`, já que não têm inicialização.

### A função `main`

Todo programa tem exatamente uma `function main() returns nil` (ou `returns int`, cujo valor vira o código de saída do processo). Ela não recebe parâmetros. A execução inicializa as globais na ordem em que aparecem e depois chama `main`.

## Exemplos e decisões de projeto

O exemplo original é válido nesta especificação depois de fechar a chave do `type Circulo` antes de `main`. O segundo programa exercita todos os itens de I a V.

### Exemplo original (corrigido)

```
fp pi = 3.14

type Circulo {
    fp raio, fp centro

    method area(own) returns fp {
        -> pi * raio^2
    }
}                                   // chave que faltava

function main() returns nil {
    out("Escreva o raio: ")
    fp x = enter()
    out("Escreva o centro do circulo")
    fp c = enter()
    Circulo y
    y.raio = x
    y.centro = c
    out("Area = @y.area()")
}
```

### Exemplo completo

```
fixed int MAX = 3                   // constante global
int chamadas = 0                    // variável global

type Aluno {
    string nome
    fp arr notas = 3

    method media(own) returns fp {
        fp soma                     // local, começa em 0.0
        int i = 0
        while i < len(notas) with i++ do {
            soma += notas[i]
        }
        -> soma / len(notas)
    }

    method situacao(own) returns string {
        fp m = media()
        if m >= 7.0 {
            -> "aprovado"
        } else if m >= 5.0 {
            -> "recuperação"
        } else {
            -> "reprovado"
        }
    }
}

function fatorial(int n) returns int {
    chamadas++                      // altera a global
    if n <= 1 {
        -> 1
    }
    -> n * fatorial(n - 1)
}

function main() returns nil {
    Aluno a
    out "Nome: "
    a.nome = enter()

    int i = 0
    while i < MAX with i++ do {
        out "Nota @{i + 1}: "
        a.notas[i] = enter()
    }

    outline "@a.nome: média @a.media(), @a.situacao()"

    int f = fatorial 5              // chamada sem parênteses
    outline "5! = @f em @chamadas chamadas"
    outline "2^10 = @{2 ^ 10}, -2^2 = @{-2 ^ 2}"   // 1024 e -4
    bool par = f % 2 == 0 && !(f < 0)
    outline par ? "par" : "ímpar"
}
```

### Decisões tomadas onde o enunciado não definia

| # | Ponto em aberto | Decisão nesta especificação |
| --- | --- | --- |
| 1 | Fim de sentença | Quebra de linha; `;` opcional |
| 2 | Tipo do valor lido por `enter()` | Definido pelo alvo da atribuição; `string` nos demais casos |
| 3 | `@` dentro de `"..."` no exemplo | Interpolação: `@nome.cadeia` ou `@{expressão}`; `\@` para o caractere |
| 4 | XOU bit a bit (`^` em C) | Sem operador; função `bxor(a, b)` |
| 5 | Condições com `int` | Não permitido; condição deve ser `bool` |
| 6 | Semântica de objetos | Por valor, como `struct`; `own` é referência à instância que chamou |
| 7 | Atribuição como expressão | Não; atribuição, `++` e `--` são apenas sentenças |
| 8 | Saída antecipada em `returns nil` | `->` sem valor é permitido |
| 9 | Onde omitir parênteses | Só em sentença isolada ou no lado direito inteiro de `=` / `->` |
| 10 | Retorno de `main` | `nil` ou `int` (código de saída) |
