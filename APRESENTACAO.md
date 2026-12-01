# Colinha da apresentação: desenvolvimento

Comandos na ordem dos itens **a–f** do enunciado (seção 3.2). Rode tudo **na raiz do
repositório**. Cada comando aparece em três versões:

- **Linux:** bash;
- **Windows (PowerShell):** o terminal padrão do Windows e do VS Code;
- **Windows (cmd):** o Prompt de Comando, que aceita `<` como no Linux.

> Com o ambiente virtual ativo, `python` funciona nos três. Sem ele, no Linux use `python3`.

---

## 0. Preparação (antes da aula)

**Linux**
```bash
sudo apt install gcc python3-venv
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m pytest tests -q
```

**Windows (PowerShell)**
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m pytest tests -q
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)   # acentos no pipe
```

**Windows (cmd)**
```bat
python -m venv .venv
.venv\Scripts\activate.bat
pip install -r requirements.txt
python -m pytest tests -q
```

O resultado esperado dos testes é `103 passed`.

Pré-requisito no Windows: `gcc` do MSYS2 no `PATH`. Confira com `gcc --version`.
Se o PowerShell bloquear o `Activate.ps1`, rode antes
`Set-ExecutionPolicy -Scope Process Bypass`.

---

## a) Regras léxicas, sintáticas e semânticas

Resumo de todas as regras, com exemplos de erro: `docs/REGRAS.md` (seções 1 a 3) ou
`docs/regras_compilador.pdf`.

Arquivos para mostrar:

| Regra | Arquivo |
| --- | --- |
| Léxica (tokens) | `grammar/Lang.g4`, parte final (regras em MAIÚSCULAS) |
| Quebra de linha como fim de sentença | `compiler/lexer.py` |
| Sintática (gramática e precedência) | `grammar/Lang.g4`, regras `program` … `expr` |
| Semântica, 1ª passagem (types e funções) | `compiler/collect.py` |
| Semântica, 2ª passagem (tipos, escopo, `fixed`, retornos) | `compiler/semantic.py` |

Um erro de cada tipo, com o código lido da **entrada padrão**:

**Linux / Windows (cmd)**
```bash
python jvc.py < examples/erros/lexico.jvl
python jvc.py < examples/erros/sintatico.jvl
python jvc.py < examples/erros/semantico.jvl
```

**Windows (PowerShell)**
```powershell
Get-Content -Raw -Encoding UTF8 examples\erros\lexico.jvl | python jvc.py
Get-Content -Raw -Encoding UTF8 examples\erros\sintatico.jvl | python jvc.py
Get-Content -Raw -Encoding UTF8 examples\erros\semantico.jvl | python jvc.py
```

## b) Tradução para LLVM IR

Regras de tradução com trechos reais de IR: `docs/REGRAS.md`, seção 4.

Arquivo para mostrar: `compiler/codegen.py`. A tabela "Mapeamento para LLVM" do
README cabe num slide. Para ver o IR **sem otimização**, que é mais fácil de ler:

**Linux / Windows (cmd)**
```bash
python jvc.py -O0 --ll soma.ll < examples/soma.jvl
```

**Windows (PowerShell)**
```powershell
Get-Content -Raw -Encoding UTF8 examples\soma.jvl | python jvc.py -O0 --ll soma.ll
```

Pontos para mostrar no IR:
- `alloca`/`store`/`load` das variáveis;
- as chamadas `@rt_read_line` e `@rt_str_to_int`, que são o `enter()`;
- os blocos `while.cond`, `while.body`, `while.step` e `while.end` (num exemplo com laço);
- o `phi` do `&&`.

## c) Execução em linha de comando

1. Ler o código da entrada padrão.
2. Em caso de erro, imprimir o erro e a linha.
3. Sem erro, gerar o executável e imprimir o IR.

**Linux**
```bash
python jvc.py < examples/soma.jvl          # imprime o IR e gera ./programa
./programa
echo $?                                    # código de saída 0
python jvc.py < examples/erros/semantico.jvl
echo $?                                    # código de saída 1, sem executável
```

**Windows (PowerShell)**
```powershell
Get-Content -Raw -Encoding UTF8 examples\soma.jvl | python jvc.py   # gera programa.exe
.\programa.exe
$LASTEXITCODE
Get-Content -Raw -Encoding UTF8 examples\erros\semantico.jvl | python jvc.py
$LASTEXITCODE
```

**Windows (cmd)**
```bat
python jvc.py < examples\soma.jvl
programa.exe
echo %ERRORLEVEL%
python jvc.py < examples\erros\semantico.jvl
echo %ERRORLEVEL%
```

Opções úteis:

| Opção | Efeito |
| --- | --- |
| `-o nome` | nome do executável |
| `--no-ir` | não imprime o IR (útil para a tela não rolar) |
| `--run` | compila e já executa |
| `-O0` | IR sem otimização |

Item **IV (manual)**: abrir o `README.md`, seções "Instalação dos pré-requisitos" e
"Execução".

---

## d) Iniciante: declaração, operações, entrada e saída

**Linux**
```bash
python jvc.py --no-ir -o iniciante < examples/iniciante/acerto.jvl
./iniciante < examples/iniciante/acerto.in
python jvc.py < examples/iniciante/erro_lexico.jvl
python jvc.py < examples/iniciante/erro_sintatico.jvl
python jvc.py < examples/iniciante/erro_semantico.jvl
```

**Windows (PowerShell)**
```powershell
Get-Content -Raw -Encoding UTF8 examples\iniciante\acerto.jvl | python jvc.py --no-ir -o iniciante.exe
Get-Content examples\iniciante\acerto.in | .\iniciante.exe
Get-Content -Raw -Encoding UTF8 examples\iniciante\erro_lexico.jvl | python jvc.py
Get-Content -Raw -Encoding UTF8 examples\iniciante\erro_sintatico.jvl | python jvc.py
Get-Content -Raw -Encoding UTF8 examples\iniciante\erro_semantico.jvl | python jvc.py
```

**Windows (cmd)**
```bat
python jvc.py --no-ir -o iniciante.exe < examples\iniciante\acerto.jvl
iniciante.exe < examples\iniciante\acerto.in
python jvc.py < examples\iniciante\erro_lexico.jvl
python jvc.py < examples\iniciante\erro_sintatico.jvl
python jvc.py < examples\iniciante\erro_semantico.jvl
```

Para digitar a entrada ao vivo, rode o executável sem `< ...acerto.in`.
Entrada sugerida, uma linha por vez: `Ana`, `20`, `1.65`, `A`, `true`.

## e) Intermediário: atribuições e controle de fluxo

**Linux**
```bash
python jvc.py --no-ir -o intermediario < examples/intermediario/acerto.jvl
./intermediario < examples/intermediario/acerto.in
python jvc.py < examples/intermediario/erro_sintatico.jvl
python jvc.py < examples/intermediario/erro_semantico.jvl
```

**Windows (PowerShell)**
```powershell
Get-Content -Raw -Encoding UTF8 examples\intermediario\acerto.jvl | python jvc.py --no-ir -o intermediario.exe
Get-Content examples\intermediario\acerto.in | .\intermediario.exe
Get-Content -Raw -Encoding UTF8 examples\intermediario\erro_sintatico.jvl | python jvc.py
Get-Content -Raw -Encoding UTF8 examples\intermediario\erro_semantico.jvl | python jvc.py
```

**Windows (cmd)**
```bat
python jvc.py --no-ir -o intermediario.exe < examples\intermediario\acerto.jvl
intermediario.exe < examples\intermediario\acerto.in
python jvc.py < examples\intermediario\erro_sintatico.jvl
python jvc.py < examples\intermediario\erro_semantico.jvl
```

Entrada ao vivo:
- `4` (quantidade de notas);
- as quatro notas: `8`, `5`, `10`, `6`;
- palpites até acertar a maior nota (`10`).

## f) Avançado: funções, tipos derivados, escopo local e global

**Linux**
```bash
python jvc.py --no-ir -o avancado < examples/avancado/acerto.jvl
./avancado < examples/avancado/acerto.in
python jvc.py < examples/avancado/erro_sintatico.jvl
python jvc.py < examples/avancado/erro_semantico.jvl
```

**Windows (PowerShell)**
```powershell
Get-Content -Raw -Encoding UTF8 examples\avancado\acerto.jvl | python jvc.py --no-ir -o avancado.exe
Get-Content examples\avancado\acerto.in | .\avancado.exe
Get-Content -Raw -Encoding UTF8 examples\avancado\erro_sintatico.jvl | python jvc.py
Get-Content -Raw -Encoding UTF8 examples\avancado\erro_semantico.jvl | python jvc.py
```

**Windows (cmd)**
```bat
python jvc.py --no-ir -o avancado.exe < examples\avancado\acerto.jvl
avancado.exe < examples\avancado\acerto.in
python jvc.py < examples\avancado\erro_sintatico.jvl
python jvc.py < examples\avancado\erro_semantico.jvl
```

Entrada ao vivo, uma linha por vez: `Ana`, `500`, `120.5`, `6`.

---

## Extras (se sobrar tempo ou alguém perguntar)

**Erros em tempo de execução**, por exemplo índice fora do vetor:

**Linux**
```bash
printf 'function main() returns nil {\n int arr v = 3\n v[3] = 1\n}\n' | python jvc.py --no-ir --run
```

**Windows (PowerShell)**
```powershell
"function main() returns nil {`n int arr v = 3`n v[3] = 1`n}" | python jvc.py --no-ir --run
```

**"Hábitos" de outras linguagens que não compilam** (`for` de C, conversão implícita e
chamada sem parênteses dentro de expressão):

**Linux / Windows (cmd)**
```bash
python jvc.py < examples/erros/laco_for.jvl
python jvc.py < examples/erros/conversao_implicita.jvl
python jvc.py < examples/erros/chamada_sem_parenteses.jvl
```

**Windows (PowerShell)**
```powershell
Get-Content -Raw -Encoding UTF8 examples\erros\laco_for.jvl | python jvc.py
```

**Limpar os executáveis gerados** (ficam na raiz; o `.gitignore` já ignora `*.exe` e `*.ll`):

**Linux**
```bash
rm -f programa iniciante intermediario avancado soma.ll
```

**Windows (PowerShell)**
```powershell
Remove-Item *.exe, soma.ll
```

**Extensão do VS Code** (executar, ver IR, hover, erros sublinhados, F12). Instale uma
vez (ou de novo, para atualizar) e abra a pasta do repositório:

**Linux / Windows**
```bash
code --install-extension editor/vscode/joyful-vars-0.2.2.vsix
code .
```

Na demonstração:
- com um `.jvl` aberto, aperte `Ctrl+F5` (ou o botão ▶): o programa compila e roda no
  terminal do VS Code, e a entrada é digitada ali mesmo;
- `Ctrl+Alt+I` abre o LLVM IR ao lado do código (bom para o item b);
- abra `examples/avancado/acerto.jvl` e passe o mouse sobre `fatorial`, `chamadas`,
  `TAXA` e `Conta`;
- abra `examples/avancado/erro_semantico.jvl` para mostrar os erros sublinhados.
