"""Orquestra as fases: parse -> visitor 1 -> visitor 2 -> visitor 3 -> LLVM -> ligação."""
import os
import shutil
import subprocess
import sys
import tempfile

import llvmlite.binding as llvm

from .codegen import CodeGen
from .collect import Collector
from .errors import CompileError, Diagnostics
from .parsing import parse_expr, parse_program
from .semantic import Analyzer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNTIME_C = os.path.join(ROOT, "runtime", "runtime.c")

sys.setrecursionlimit(10000)


def compile_to_ir(text, filename=None):
    """Fonte -> llvmlite.ir.Module. Levanta CompileError com as mensagens."""
    diag = Diagnostics(filename)
    tree, type_names = parse_program(text, diag)

    def parse_sub(src, tok, offset):
        return parse_expr(src, diag, type_names, tok.line, tok.column + offset)

    symtab = Collector(diag, parse_sub).run(tree)
    diag.check()
    ann = Analyzer(diag, symtab, type_names).run(tree)
    diag.check()
    return CodeGen(symtab, ann, os.path.basename(filename or "stdin")).generate(tree)


# ---------------------------------------------------------------- ferramentas externas
def find_cc():
    for cand in (os.environ.get("CC"), "clang", "gcc", "cc"):
        if cand and shutil.which(cand):
            return shutil.which(cand)
    raise CompileError(["nenhum compilador C encontrado (instale clang ou gcc, ou defina CC)"])


def target_triple(cc):
    try:
        out = subprocess.run([cc, "-dumpmachine"], capture_output=True, text=True).stdout.strip()
    except OSError:
        out = ""
    out = out or llvm.get_default_triple()
    # o LLVM do llvmlite não reconhece o nome "mingw32" do gcc do MSYS2/MinGW
    arch = out.split("-")[0]
    if "mingw" in out or "windows-gnu" in out:
        return f"{arch}-w64-windows-gnu"
    return out


def optimize(text_ir, triple, opt):
    llvm.initialize_native_target()
    llvm.initialize_native_asmprinter()
    mod = llvm.parse_assembly(text_ir)
    mod.triple = triple
    mod.verify()
    target = llvm.Target.from_triple(triple)
    # Linux (e outros Unix) ligam executáveis PIE por padrão: o objeto precisa
    # de código independente de posição. No Windows o modelo padrão continua.
    reloc = "default" if "windows" in triple else "pic"
    tm = target.create_target_machine(opt=opt, codemodel="small", reloc=reloc)
    mod.data_layout = str(tm.target_data)
    if opt > 0:
        pto = llvm.create_pipeline_tuning_options(speed_level=opt)
        pb = llvm.create_pass_builder(tm, pto)
        pb.getModulePassManager().run(mod, pb)
    return mod, tm


_runtime_cache = {}


def runtime_object(cc):
    """Compila runtime.c uma vez por processo (por compilador C)."""
    obj = _runtime_cache.get(cc)
    if obj and os.path.exists(obj):
        return obj
    obj = os.path.join(tempfile.mkdtemp(prefix="jv-rt-"), "runtime.o")
    cmd = [cc, "-c", "-O2", RUNTIME_C, "-o", obj]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise CompileError([f"falha ao compilar o runtime ({' '.join(cmd)}):\n{r.stderr}"])
    _runtime_cache[cc] = obj
    return obj


def exe_name(base):
    return base + (".exe" if os.name == "nt" else "")


def build_source(text, filename=None, exe_path="programa", opt=2, cc=None):
    """Compila o código-fonte `text` e gera o executável `exe_path`.

    Devolve (caminho do executável, texto do LLVM IR usado para gerá-lo).
    Levanta CompileError com as mensagens de erro.
    """
    module = compile_to_ir(text, filename)
    cc = cc or find_cc()
    mod, tm = optimize(str(module), target_triple(cc), opt)
    ir_text = str(mod)
    with tempfile.TemporaryDirectory() as tmp:
        obj = os.path.join(tmp, "prog.o")
        with open(obj, "wb") as f:
            f.write(tm.emit_object(mod))
        cmd = [cc, obj, runtime_object(cc), "-o", exe_path, "-lm"]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            raise CompileError([f"falha na ligação ({' '.join(cmd)}):" + chr(10) + r.stderr])
    return exe_path, ir_text


def build(src_path, out_path=None, opt=2, cc=None):
    """Compila o arquivo `src_path`; devolve o caminho do executável."""
    with open(src_path, encoding="utf-8-sig") as f:
        text = f.read()
    exe = out_path or exe_name(os.path.splitext(src_path)[0])
    return build_source(text, src_path, exe, opt, cc)[0]
