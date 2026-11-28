"""jvc — compilador da linguagem Joyful Vars.

Uso:
  python jvc.py programa.jv                 gera o executável (programa / programa.exe)
  python jvc.py programa.jv -o saida        escolhe o nome do executável
  python jvc.py programa.jv --emit-llvm     grava programa.ll (IR otimizado com -O)
  python jvc.py programa.jv -O0 --run       compila sem otimização e executa
"""
import argparse
import os
import subprocess
import sys

from compiler.driver import build
from compiler.errors import CompileError


def main(argv=None):
    ap = argparse.ArgumentParser(prog="jvc", description="Compilador Joyful Vars (ANTLR + llvmlite)")
    ap.add_argument("source", help="arquivo-fonte (.jv)")
    ap.add_argument("-o", dest="output", help="arquivo de saída")
    ap.add_argument("-O", dest="opt", type=int, default=2, choices=range(0, 4), help="nível de otimização (0-3)")
    ap.add_argument("--emit-llvm", action="store_true", help="grava o LLVM IR (.ll) em vez do executável")
    ap.add_argument("--run", action="store_true", help="executa o programa depois de compilar")
    args = ap.parse_args(argv)

    try:
        out = build(args.source, args.output, opt=args.opt, emit_llvm=args.emit_llvm)
    except CompileError as e:
        for m in e.messages:
            print(m, file=sys.stderr)
        return 1
    except OSError as e:
        print(f"jvc: {e}", file=sys.stderr)
        return 1

    if args.run and not args.emit_llvm:
        return subprocess.run([os.path.abspath(out)]).returncode
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
