"""jvc — compilador da linguagem Joyful Vars (arquivos .jvl).

Uso principal (código-fonte pela entrada padrão):

  python jvc.py < programa.jvl

  * erro de compilação: imprime na saída padrão cada erro léxico, sintático ou
    semântico com a linha e a coluna onde ocorreu, e termina com código 1;
  * sucesso: gera o executável (programa.exe no Windows, ./programa nos demais
    sistemas) a partir do LLVM IR, imprime o LLVM IR na saída padrão e termina
    com código 0. O nome do executável gerado vai para a saída de erro.

Outras formas:

  python jvc.py programa.jvl            lê do arquivo; o executável recebe o nome dele
  python jvc.py < prog.jvl -o saida     escolhe o nome do executável
  python jvc.py < prog.jvl -O0          sem otimização (padrão: -O2)
  python jvc.py < prog.jvl --ll p.ll    também grava o IR num arquivo
  python jvc.py prog.jvl --no-ir        não imprime o IR
  python jvc.py prog.jvl --run          executa o programa depois de compilar
"""
import argparse
import os
import subprocess
import sys

from compiler.driver import build_source, exe_name
from compiler.errors import CompileError


def _utf8_streams():
    # Em pipes/arquivos no Windows o Python usaria cp1252; o compilador fala UTF-8.
    for stream in (sys.stdout, sys.stderr):
        if not stream.isatty():
            stream.reconfigure(encoding="utf-8")


def main(argv=None):
    _utf8_streams()
    ap = argparse.ArgumentParser(
        prog="jvc", description="Compilador Joyful Vars (ANTLR + llvmlite). "
                                "Sem arquivo, lê o código-fonte da entrada padrão.")
    ap.add_argument("source", nargs="?", default="-",
                    help="arquivo-fonte .jvl (padrão: '-', a entrada padrão)")
    ap.add_argument("-o", dest="output", help="nome do executável gerado")
    ap.add_argument("-O", dest="opt", type=int, default=2, choices=range(0, 4),
                    help="nível de otimização do LLVM (0-3, padrão 2)")
    ap.add_argument("--ll", dest="ll", help="também grava o LLVM IR neste arquivo")
    ap.add_argument("--no-ir", action="store_true", help="não imprime o LLVM IR")
    ap.add_argument("--run", action="store_true", help="executa o programa depois de compilar")
    args = ap.parse_args(argv)

    if args.source == "-":
        text = sys.stdin.buffer.read().decode("utf-8-sig", errors="replace")
        filename = None
        exe = args.output or exe_name("programa")
    else:
        try:
            with open(args.source, encoding="utf-8-sig") as f:
                text = f.read()
        except OSError as e:
            print(f"jvc: não foi possível ler {args.source}: {e.strerror}")
            return 1
        filename = args.source
        exe = args.output or exe_name(os.path.splitext(args.source)[0])

    try:
        exe, ir_text = build_source(text, filename, exe, opt=args.opt)
    except CompileError as e:
        for m in e.messages:
            print(m)
        print(f"compilação falhou: {len(e.messages)} erro(s)", file=sys.stderr)
        return 1

    if args.ll:
        with open(args.ll, "w", encoding="utf-8") as f:
            f.write(ir_text)
    if not args.no_ir:
        sys.stdout.write(ir_text)
        sys.stdout.flush()
    print(f"executável gerado: {exe}", file=sys.stderr)

    if args.run:
        return subprocess.run([os.path.abspath(exe)]).returncode
    return 0


if __name__ == "__main__":
    sys.exit(main())
