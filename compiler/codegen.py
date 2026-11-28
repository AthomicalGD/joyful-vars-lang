"""Visitor 3 — geração de LLVM IR com llvmlite.

Consulta as anotações do visitor 2 (semantic.Ann). Mapeamento:
  int/fp/chr/bool -> i32/double/i8/i1      string -> i8* (texto com '\\0')
  arr             -> visão {T*, i64} (dados, tamanho); vetores globais e atributos
                     são guardados inline como [N x T]; locais via rt_alloc_array
  type            -> struct identificada; método Tipo_metodo(%Tipo* own, ...)
  locais          -> alloca no bloco de entrada (mem2reg no otimizador)
"""
from llvmlite import ir

from . import types as T
from .generated.LangParser import LangParser as P
from .generated.LangVisitor import LangVisitor

I1 = ir.IntType(1)
I8 = ir.IntType(8)
I32 = ir.IntType(32)
I64 = ir.IntType(64)
F64 = ir.DoubleType()
VOID = ir.VoidType()
I8P = I8.as_pointer()

RUNTIME = {
    "rt_init": (VOID, []),
    "rt_exit": (VOID, []),
    "rt_concat": (I8P, [I8P, I8P]),
    "rt_strcmp": (I32, [I8P, I8P]),
    "rt_strlen": (I32, [I8P]),
    "rt_substr": (I8P, [I8P, I32, I32, I32]),
    "rt_int_to_str": (I8P, [I32]),
    "rt_fp_to_str": (I8P, [F64]),
    "rt_bool_to_str": (I8P, [I32]),
    "rt_chr_to_str": (I8P, [I8]),
    "rt_str_to_int": (I32, [I8P, I32]),
    "rt_str_to_fp": (F64, [I8P, I32]),
    "rt_str_to_bool": (I32, [I8P, I32]),
    "rt_str_to_chr": (I8, [I8P, I32]),
    "rt_read_line": (I8P, []),
    "rt_out_str": (VOID, [I8P]),
    "rt_out_int": (VOID, [I32]),
    "rt_out_fp": (VOID, [F64]),
    "rt_out_bool": (VOID, [I32]),
    "rt_out_chr": (VOID, [I8]),
    "rt_out_nl": (VOID, []),
    "rt_ipow": (I32, [I32, I32, I32]),
    "rt_div_zero": (VOID, [I32]),
    "rt_index_error": (VOID, [I32, I64, I32]),
    "rt_alloc_array": (I8P, [I32, I64, I32]),
}
NORETURN = {"rt_div_zero", "rt_index_error"}


def line(ctx):
    return ir.Constant(I32, ctx.start.line if ctx is not None else 0)


class CodeGen(LangVisitor):
    def __init__(self, symtab, ann, module_name="programa"):
        self.st = symtab
        self.ann = ann
        self.context = ir.Context()   # contexto próprio: nomes de struct não vazam entre programas
        self.module = ir.Module(name=module_name, context=self.context)
        self.structs = {}
        self.strings = {}
        self.runtime = {}
        self.intrinsics = {}
        self.funcs = {}        # FuncInfo -> ir.Function
        self.slots = {}        # VarSymbol -> ponteiro (alloca ou global)
        self.builder = None
        self.loops = []        # (bloco do continue, bloco do break)
        self._ids = 0

    # ================================================================ tipos
    def ll(self, t):
        if t == T.INT:
            return I32
        if t == T.FP:
            return F64
        if t == T.BOOL:
            return I1
        if t == T.CHR:
            return I8
        if t == T.STRING:
            return I8P
        if t.is_struct:
            return self.structs[t.name]
        if t.is_arr:
            return ir.LiteralStructType([self.ll(t.elem).as_pointer(), I64])
        if t.is_nil:
            return VOID
        raise AssertionError(f"tipo sem representação: {t}")

    def storage(self, sym):
        """Tipo de armazenamento: vetores globais/atributos ficam inline."""
        if sym.type.is_arr and sym.arr_size is not None:
            return ir.ArrayType(self.ll(sym.type.elem), sym.arr_size)
        return self.ll(sym.type)

    def _declare_structs(self):
        for name in self.st.types:
            self.structs[name] = self.context.get_identified_type(f"T.{name}")
        for name, info in self.st.types.items():
            self.structs[name].set_body(*[self.storage(a) for a in info.attrs.values()])

    # ================================================================ constantes
    def cstr(self, text):
        """Ponteiro i8* constante para um literal (deduplicado)."""
        if text in self.strings:
            return self.strings[text]
        data = bytearray(text.encode("utf-8")) + b"\0"
        arr = ir.ArrayType(I8, len(data))
        gv = ir.GlobalVariable(self.module, arr, name=f".str.{len(self.strings)}")
        gv.linkage = "private"
        gv.global_constant = True
        gv.unnamed_addr = True
        gv.initializer = ir.Constant(arr, data)
        ptr = gv.gep([ir.Constant(I32, 0), ir.Constant(I32, 0)])
        self.strings[text] = ptr
        return ptr

    def const(self, t, v):
        if t == T.INT:
            return ir.Constant(I32, v)
        if t == T.FP:
            return ir.Constant(F64, float(v))
        if t == T.BOOL:
            return ir.Constant(I1, 1 if v else 0)
        if t == T.CHR:
            return ir.Constant(I8, ord(v) if isinstance(v, str) else v)
        if t == T.STRING:
            return self.cstr(v)
        raise AssertionError(t)

    def is_zero_default(self, t):
        return t in (T.INT, T.FP, T.BOOL, T.CHR)

    def default(self, t):
        """Valor padrão (constante) de um tipo escalar ou struct."""
        if t.is_basic:
            return self.const(t, {"int": 0, "fp": 0.0, "bool": False, "chr": "\0", "string": ""}[t.name])
        if t.is_struct:
            vals = []
            for a in t.info.attrs.values():
                if a.type.is_arr:
                    vals.append(self.default_array(a.type.elem, a.arr_size))
                elif a.const is not None:
                    vals.append(self.const(a.type, a.const))
                else:
                    vals.append(self.default(a.type))
            return ir.Constant(self.structs[t.name], vals)
        raise AssertionError(t)

    def default_array(self, elem, n):
        at = ir.ArrayType(self.ll(elem), n)
        if self.is_zero_default(elem):
            return ir.Constant(at, None)
        return ir.Constant(at, [self.default(elem)] * n)

    # ================================================================ runtime
    def rt(self, name):
        if name not in self.runtime:
            ret, args = RUNTIME[name]
            f = ir.Function(self.module, ir.FunctionType(ret, args), name=name)
            if name in NORETURN:
                f.attributes.add("noreturn")
            self.runtime[name] = f
        return self.runtime[name]

    def intrinsic(self, name, ret, args):
        if name not in self.intrinsics:
            self.intrinsics[name] = ir.Function(self.module, ir.FunctionType(ret, args), name=name)
        return self.intrinsics[name]

    def call_rt(self, name, *args):
        return self.builder.call(self.rt(name), list(args))

    # ================================================================ módulo
    def generate(self, tree):
        self._declare_structs()
        self._declare_globals()
        self._declare_functions()
        for f in self.st.funcs.values():
            self._function_body(f)
        for info in self.st.types.values():
            for m in info.methods.values():
                self._function_body(m)
        self._c_main()
        return self.module

    def _declare_globals(self):
        for sym in self.st.globals_:
            gv = ir.GlobalVariable(self.module, self.storage(sym), name=f"g.{sym.name}")
            gv.linkage = "internal"
            if sym.type.is_arr:
                gv.initializer = self.default_array(sym.type.elem, sym.arr_size)
            elif sym.const is not None:
                gv.initializer = self.const(sym.type, sym.const)
            else:
                gv.initializer = self.default(sym.type)
            gv.global_constant = sym.fixed
            self.slots[sym] = gv

    def _signature(self, f):
        args = []
        if f.is_method and f.has_own:
            args.append(self.structs[f.owner.name].as_pointer())
        for p in f.params:
            args.append(self.ll(p.type))
        return ir.FunctionType(self.ll(f.ret), args)

    def _declare_functions(self):
        for f in self.st.funcs.values():
            fn = ir.Function(self.module, self._signature(f), name=f"fn.{f.name}")
            fn.linkage = "internal"
            self.funcs[f] = fn
        for info in self.st.types.values():
            for m in info.methods.values():
                fn = ir.Function(self.module, self._signature(m), name=f"{info.name}_{m.name}")
                fn.linkage = "internal"
                self.funcs[m] = fn

    def _c_main(self):
        user = self.funcs[self.st.funcs["main"]]
        fn = ir.Function(self.module, ir.FunctionType(I32, []), name="main")
        b = ir.IRBuilder(fn.append_basic_block("entry"))
        b.call(self.rt("rt_init"), [])
        r = b.call(user, [])
        b.call(self.rt("rt_exit"), [])
        b.ret(r if self.st.funcs["main"].ret == T.INT else ir.Constant(I32, 0))

    # ================================================================ funções
    def _function_body(self, f):
        fn = self.funcs[f]
        self.fn = fn
        self.func = f
        self.entry = fn.append_basic_block("entry")
        self.alloca_b = ir.IRBuilder(self.entry)
        body = fn.append_basic_block("body")
        self.builder = ir.IRBuilder(body)
        args = list(fn.args)
        self.own_ptr = None
        if f.is_method and f.has_own:
            self.own_ptr = args.pop(0)
            self.own_ptr.name = "own"
        for p, a in zip(f.params, args):
            a.name = p.name
            slot = self.alloca(self.ll(p.type), p.name)
            self.builder.store(a, slot)
            self.slots[p] = slot
        self.gen_block(f.ctx.block())
        if not self.builder.block.is_terminated:
            if f.ret == T.NIL:
                self.builder.ret_void()
            else:
                self.builder.unreachable()
        self.alloca_b.branch(body)

    def alloca(self, ty, name=""):
        return self.alloca_b.alloca(ty, name=name)

    def new_block(self, name):
        self._ids += 1
        return self.fn.append_basic_block(f"{name}.{self._ids}")

    def gen_block(self, block):
        for s in block.stmt():
            self.visit(s)
            if self.builder.block.is_terminated:
                # o que vier depois de '->', break ou continue é inalcançável
                self.builder.position_at_end(self.new_block("dead"))

    # ================================================================ valores
    def etype(self, ctx):
        """Tipo efetivo do valor de ctx (depois da conversão implícita)."""
        return self.ann.conv.get(ctx) or self.ann.type[ctx]

    def val(self, ctx):
        if ctx in self.ann.replace:
            v = self.val(self.ann.replace[ctx])
        elif ctx in self.ann.call:
            v = self.gen_call(ctx)
        else:
            v = self.visit(ctx)
        tgt = self.ann.conv.get(ctx)
        if tgt is not None:
            v = self.convert(v, self.ann.type[ctx], tgt)
        return v

    def convert(self, v, src, dst):
        b = self.builder
        if src == dst:
            return v
        if src == T.INT and dst == T.FP:
            return b.sitofp(v, F64)
        if src == T.CHR and dst == T.INT:
            return b.zext(v, I32)
        if src == T.CHR and dst == T.FP:
            return b.uitofp(v, F64)
        raise AssertionError(f"conversão {src} -> {dst}")

    def to_str(self, v, t):
        if t == T.STRING:
            return v
        if t == T.INT:
            return self.call_rt("rt_int_to_str", v)
        if t == T.FP:
            return self.call_rt("rt_fp_to_str", v)
        if t == T.BOOL:
            return self.call_rt("rt_bool_to_str", self.builder.zext(v, I32))
        if t == T.CHR:
            return self.call_rt("rt_chr_to_str", v)
        raise AssertionError(t)

    # ---------------------------------------------------------------- endereços
    def sym_ptr(self, sym):
        if sym.kind == "attr":
            return self.builder.gep(self.own_ptr, [ir.Constant(I32, 0), ir.Constant(I32, sym.index)])
        return self.slots[sym]

    def view_of(self, ptr, sym_or_attr):
        """Visão {T*, i64} de um vetor a partir do seu armazenamento."""
        if sym_or_attr.arr_size is None:
            return self.builder.load(ptr)
        b = self.builder
        data = b.gep(ptr, [ir.Constant(I32, 0), ir.Constant(I32, 0)])
        vt = self.ll(sym_or_attr.type)
        v = b.insert_value(ir.Constant(vt, ir.Undefined), data, 0)
        return b.insert_value(v, ir.Constant(I64, sym_or_attr.arr_size), 1)

    def elem_ptr(self, view, idx, ctx):
        b = self.builder
        data = b.extract_value(view, 0)
        size = b.extract_value(view, 1)
        i64 = b.sext(idx, I64)
        ok = b.icmp_unsigned("<", i64, size)
        good = self.new_block("idx.ok")
        bad = self.new_block("idx.err")
        b.cbranch(ok, good, bad)
        b.position_at_end(bad)
        self.call_rt("rt_index_error", idx, size, line(ctx))
        b.unreachable()
        b.position_at_end(good)
        return b.gep(data, [i64])

    def arr_view(self, ctx):
        """Visão de uma expressão de tipo arr (IdRef ou MemberExpr de atributo)."""
        if isinstance(ctx, P.PrimaryExprContext):
            return self.arr_view(ctx.primary())
        if isinstance(ctx, P.ParenExprContext):
            return self.arr_view(ctx.expr())
        if isinstance(ctx, P.IdRefContext):
            sym = self.ann.sym[ctx]
            return self.view_of(self.sym_ptr(sym), sym)
        if isinstance(ctx, P.MemberExprContext):
            attr = self.ann.sym[ctx]
            base = self.addr(ctx.expr())
            ptr = self.builder.gep(base, [ir.Constant(I32, 0), ir.Constant(I32, attr.index)])
            return self.view_of(ptr, attr)
        raise AssertionError(f"vetor inesperado: {ctx.getText()}")

    def addr(self, ctx):
        """Ponteiro para o valor de uma expressão endereçável (cria temporário se preciso)."""
        if ctx in self.ann.replace:
            return self.addr(self.ann.replace[ctx])
        if ctx not in self.ann.call and ctx not in self.ann.conv:
            if isinstance(ctx, P.PrimaryExprContext):
                return self.addr(ctx.primary())
            if isinstance(ctx, P.ParenExprContext):
                return self.addr(ctx.expr())
            if isinstance(ctx, P.IdRefContext):
                return self.sym_ptr(self.ann.sym[ctx])
            if isinstance(ctx, P.OwnRefContext):
                return self.own_ptr
            if isinstance(ctx, P.MemberExprContext) and ctx in self.ann.sym:
                attr = self.ann.sym[ctx]
                base = self.addr(ctx.expr())
                return self.builder.gep(base, [ir.Constant(I32, 0), ir.Constant(I32, attr.index)])
            if isinstance(ctx, P.IndexExprContext):
                view = self.arr_view(ctx.expr(0))
                return self.elem_ptr(view, self.val(ctx.expr(1)), ctx)
        v = self.val(ctx)
        tmp = self.alloca(v.type, "tmp")
        self.builder.store(v, tmp)
        return tmp

    def lv_addr(self, lv):
        base, steps = self.ann.lv[lv]
        b = self.builder
        if base == "own":
            ptr, holder = self.own_ptr, None
        else:
            ptr, holder = self.sym_ptr(base), base
        for step in steps:
            if step[0] == "attr":
                a = step[1]
                ptr = b.gep(ptr, [ir.Constant(I32, 0), ir.Constant(I32, a.index)])
                holder = a
            else:
                view = self.view_of(ptr, holder)
                ptr = self.elem_ptr(view, self.val(step[1]), step[1])
                holder = None
        return ptr

    # ================================================================ sentenças
    def visitDeclStmt(self, ctx):
        vd = ctx.varDecl()
        sym = self.ann.decl[vd]
        b = self.builder
        if isinstance(vd, P.ArrayDeclContext):
            elem = sym.type.elem
            ety = self.ll(elem)
            n = self.val(vd.expr())
            size = b.ptrtoint(b.gep(ir.Constant(ety.as_pointer(), None), [ir.Constant(I32, 1)]), I64)
            raw = self.call_rt("rt_alloc_array", n, size, line(vd))
            data = b.bitcast(raw, ety.as_pointer())
            if not self.is_zero_default(elem):
                self._fill(data, n, self.default(elem))
            vt = self.ll(sym.type)
            view = b.insert_value(ir.Constant(vt, ir.Undefined), data, 0)
            view = b.insert_value(view, b.sext(n, I64), 1)
            slot = self.alloca(vt, sym.name)
            b.store(view, slot)
        else:
            slot = self.alloca(self.ll(sym.type), sym.name)
            v = self.val(vd.rhs()) if vd.rhs() is not None else self.default(sym.type)
            self.builder.store(v, slot)
        self.slots[sym] = slot

    def _fill(self, data, n, value):
        b = self.builder
        i = self.alloca(I32, "i")
        b.store(ir.Constant(I32, 0), i)
        cond, body, end = self.new_block("fill.cond"), self.new_block("fill.body"), self.new_block("fill.end")
        b.branch(cond)
        b.position_at_end(cond)
        iv = b.load(i)
        b.cbranch(b.icmp_signed("<", iv, n), body, end)
        b.position_at_end(body)
        b.store(value, b.gep(data, [iv]))
        b.store(b.add(iv, ir.Constant(I32, 1)), i)
        b.branch(cond)
        b.position_at_end(end)

    def visitAssignStmt(self, ctx):
        self._assign(ctx, ctx.lvalue(), ctx.op.getText(), ctx.rhs())

    def visitAssignAction(self, ctx):
        self._assign(ctx, ctx.lvalue(), ctx.op.getText(), ctx.expr())

    def _assign(self, ctx, lv, op, value):
        ptr = self.lv_addr(lv)
        if op == "=":
            self.builder.store(self.val(value), ptr)
            return
        cur = self.builder.load(ptr)
        rhs = self.val(value)
        t = self.ann.optype[ctx]
        if t == T.STRING:
            res = self.call_rt("rt_concat", cur, self.to_str(rhs, self.etype(value)))
        else:
            res = self.arith(op[:-1], cur, rhs, t, ctx)
        self.builder.store(res, ptr)

    def visitIncStmt(self, ctx):
        self._inc(ctx.lvalue(), ctx.op.text)

    def visitIncAction(self, ctx):
        self._inc(ctx.lvalue(), ctx.op.text)

    def _inc(self, lv, op):
        ptr = self.lv_addr(lv)
        b = self.builder
        cur = b.load(ptr)
        if cur.type == F64:
            one = ir.Constant(F64, 1.0)
            res = b.fadd(cur, one) if op == "++" else b.fsub(cur, one)
        else:
            one = ir.Constant(cur.type, 1)
            res = b.add(cur, one) if op == "++" else b.sub(cur, one)
        b.store(res, ptr)

    def visitExprAction(self, ctx):
        self.val(ctx.expr())

    def visitIfStmtAlt(self, ctx):
        self._if(ctx.ifStmt())

    def _if(self, ctx):
        b = self.builder
        cond = self.val(ctx.expr())
        then = self.new_block("if.then")
        end = self.new_block("if.end")
        other = self.new_block("if.else") if ctx.ELSE() else end
        b.cbranch(cond, then, other)
        b.position_at_end(then)
        self.gen_block(ctx.block(0))
        if not b.block.is_terminated:
            b.branch(end)
        if ctx.ELSE():
            b.position_at_end(other)
            if ctx.ifStmt() is not None:
                self._if(ctx.ifStmt())
            else:
                self.gen_block(ctx.block(1))
            if not b.block.is_terminated:
                b.branch(end)
        b.position_at_end(end)

    def visitWhileStmt(self, ctx):
        b = self.builder
        cond = self.new_block("while.cond")
        body = self.new_block("while.body")
        step = self.new_block("while.step") if ctx.action() else cond
        end = self.new_block("while.end")
        b.branch(cond)
        b.position_at_end(cond)
        b.cbranch(self.val(ctx.expr()), body, end)
        b.position_at_end(body)
        self.loops.append((step, end))
        self.gen_block(ctx.block())
        self.loops.pop()
        if not b.block.is_terminated:
            b.branch(step)
        if ctx.action():
            b.position_at_end(step)
            for a in ctx.action():
                self.visit(a)
            b.branch(cond)
        b.position_at_end(end)

    def visitReturnStmt(self, ctx):
        if ctx.rhs() is None:
            self.builder.ret_void()
        else:
            self.builder.ret(self.val(ctx.rhs()))

    def visitBreakStmt(self, ctx):
        self.builder.branch(self.loops[-1][1])

    def visitContinueStmt(self, ctx):
        self.builder.branch(self.loops[-1][0])

    def visitFreeCallStmt(self, ctx):
        self.val(ctx.freeCall())

    def visitExprStmt(self, ctx):
        self.val(ctx.expr())

    # ================================================================ chamadas
    def gen_call(self, ctx):
        info = self.ann.call[ctx]
        if info.kind == "builtin":
            return self.builtin(info, ctx)
        f = info.func
        args = []
        if f.is_method and f.has_own:
            args.append(self.own_ptr if info.recv == "own" else self.addr(info.recv))
        for a, p in zip(info.args, f.params):
            args.append(self.val(a))
        r = self.builder.call(self.funcs[f], args)
        return None if f.ret == T.NIL else r

    def builtin(self, info, ctx):
        name = info.name
        b = self.builder
        args = [self.val(a) for a in info.args]
        types = [self.etype(a) for a in info.args]
        ln = line(ctx)
        if name == "enter":
            s = self.call_rt("rt_read_line")
            t = info.enter_type
            if t == T.STRING:
                return s
            if t == T.INT:
                return self.call_rt("rt_str_to_int", s, ln)
            if t == T.FP:
                return self.call_rt("rt_str_to_fp", s, ln)
            if t == T.BOOL:
                return b.trunc(self.call_rt("rt_str_to_bool", s, ln), I1)
            return self.call_rt("rt_str_to_chr", s, ln)
        if name in ("out", "outline"):
            if args:
                v, t = args[0], types[0]
                if t == T.STRING:
                    self.call_rt("rt_out_str", v)
                elif t == T.INT:
                    self.call_rt("rt_out_int", v)
                elif t == T.FP:
                    self.call_rt("rt_out_fp", v)
                elif t == T.BOOL:
                    self.call_rt("rt_out_bool", b.zext(v, I32))
                else:
                    self.call_rt("rt_out_chr", v)
            if name == "outline":
                self.call_rt("rt_out_nl")
            return None
        v, t = args[0], types[0]
        if name == "len":
            if t == T.STRING:
                return self.call_rt("rt_strlen", v)
            return b.trunc(b.extract_value(v, 1), I32)
        if name == "toint":
            if t == T.FP:
                return b.fptosi(v, I32)
            if t == T.STRING:
                return self.call_rt("rt_str_to_int", v, ln)
            if t == T.CHR:
                return b.zext(v, I32)
            return v
        if name == "tofp":
            if t == T.INT:
                return b.sitofp(v, F64)
            if t == T.STRING:
                return self.call_rt("rt_str_to_fp", v, ln)
            return v
        if name == "tostr":
            return self.to_str(v, t)
        if name == "tochr":
            return b.trunc(v, I8)
        if name == "abs":
            if t == T.FP:
                return b.call(self.intrinsic("llvm.fabs.f64", F64, [F64]), [v])
            neg = b.icmp_signed("<", v, ir.Constant(I32, 0))
            return b.select(neg, b.neg(v), v)
        if name == "sqrt":
            return b.call(self.intrinsic("llvm.sqrt.f64", F64, [F64]), [v])
        if name == "bxor":
            return b.xor(args[0], args[1])
        if name == "substr":
            return self.call_rt("rt_substr", args[0], args[1], args[2], ln)
        raise AssertionError(name)

    # ================================================================ expressões
    def visitPrimaryExpr(self, ctx):
        return self.val(ctx.primary())

    def visitParenExpr(self, ctx):
        return self.val(ctx.expr())

    def visitIntLit(self, ctx):
        return ir.Constant(I32, int(ctx.getText()))

    def visitFpLit(self, ctx):
        return ir.Constant(F64, float(ctx.getText()))

    def visitBoolLit(self, ctx):
        return ir.Constant(I1, 1 if ctx.getText() == "true" else 0)

    def visitChrLit(self, ctx):
        return ir.Constant(I8, ord(self.ann.char[ctx]))

    def visitStringLit(self, ctx):
        parts = self.ann.interp[ctx]
        if all(isinstance(p, str) for p in parts):
            return self.cstr("".join(parts))
        acc = None
        for p in parts:
            if isinstance(p, str):
                if not p:
                    continue
                s = self.cstr(p)
            else:
                s = self.to_str(self.val(p), self.etype(p))
            acc = s if acc is None else self.call_rt("rt_concat", acc, s)
        return acc

    def visitIdRef(self, ctx):
        sym = self.ann.sym[ctx]
        if sym.type.is_arr:
            return self.arr_view(ctx)
        return self.builder.load(self.sym_ptr(sym))

    def visitOwnRef(self, ctx):
        return self.builder.load(self.own_ptr)

    def visitMemberExpr(self, ctx):
        attr = self.ann.sym[ctx]
        if attr.type.is_arr:
            return self.arr_view(ctx)
        return self.builder.load(self.addr(ctx))

    def visitIndexExpr(self, ctx):
        return self.builder.load(self.addr(ctx))

    def visitCallExpr(self, ctx):
        return self.gen_call(ctx)

    # ---- aritmética
    def arith(self, op, l, r, t, ctx):
        b = self.builder
        if op == "^":
            if t == T.INT:
                return self.call_rt("rt_ipow", l, r, line(ctx))
            return b.call(self.intrinsic("llvm.pow.f64", F64, [F64, F64]), [l, r])
        if t == T.FP:
            return {"+": b.fadd, "-": b.fsub, "*": b.fmul, "/": b.fdiv}[op](l, r)
        if op in ("/", "%"):
            zero = b.icmp_signed("==", r, ir.Constant(I32, 0))
            bad = self.new_block("div.zero")
            ok = self.new_block("div.ok")
            b.cbranch(zero, bad, ok)
            b.position_at_end(bad)
            self.call_rt("rt_div_zero", line(ctx))
            b.unreachable()
            b.position_at_end(ok)
            return b.sdiv(l, r) if op == "/" else b.srem(l, r)
        return {"+": b.add, "-": b.sub, "*": b.mul}[op](l, r)

    def _binop(self, ctx):
        l = self.val(ctx.expr(0))
        r = self.val(ctx.expr(1))
        return l, r

    def visitPowExpr(self, ctx):
        l, r = self._binop(ctx)
        return self.arith("^", l, r, self.ann.optype[ctx], ctx)

    def visitMulExpr(self, ctx):
        l, r = self._binop(ctx)
        return self.arith(ctx.op.text, l, r, self.ann.optype[ctx], ctx)

    def visitAddExpr(self, ctx):
        t = self.ann.optype[ctx]
        l, r = self._binop(ctx)
        if t == T.STRING:
            ls = self.to_str(l, self.etype(ctx.expr(0)))
            rs = self.to_str(r, self.etype(ctx.expr(1)))
            return self.call_rt("rt_concat", ls, rs)
        return self.arith(ctx.op.text, l, r, t, ctx)

    def visitShiftExpr(self, ctx):
        l, r = self._binop(ctx)
        b = self.builder
        r = b.and_(r, ir.Constant(I32, 31))
        return b.shl(l, r) if ctx.op.text == "<<" else b.ashr(l, r)

    def visitBandExpr(self, ctx):
        l, r = self._binop(ctx)
        return self.builder.and_(l, r)

    def visitBorExpr(self, ctx):
        l, r = self._binop(ctx)
        return self.builder.or_(l, r)

    def _compare(self, ctx):
        op = ctx.op.text
        t = self.ann.optype[ctx]
        l, r = self._binop(ctx)
        b = self.builder
        if t == T.FP:
            if op == "!=":
                return b.fcmp_unordered("!=", l, r)
            return b.fcmp_ordered(op, l, r)
        if t == T.STRING:
            c = self.call_rt("rt_strcmp", l, r)
            return b.icmp_signed(op, c, ir.Constant(I32, 0))
        if t == T.BOOL:
            return b.icmp_unsigned(op, l, r)
        return b.icmp_signed(op, l, r)

    def visitRelExpr(self, ctx):
        return self._compare(ctx)

    def visitEqExpr(self, ctx):
        return self._compare(ctx)

    def _logic(self, ctx, is_and):
        b = self.builder
        l = self.val(ctx.expr(0))
        lblock = b.block
        rhs = self.new_block("and.rhs" if is_and else "or.rhs")
        end = self.new_block("and.end" if is_and else "or.end")
        if is_and:
            b.cbranch(l, rhs, end)
        else:
            b.cbranch(l, end, rhs)
        b.position_at_end(rhs)
        r = self.val(ctx.expr(1))
        rblock = b.block
        b.branch(end)
        b.position_at_end(end)
        phi = b.phi(I1)
        phi.add_incoming(ir.Constant(I1, 0 if is_and else 1), lblock)
        phi.add_incoming(r, rblock)
        return phi

    def visitAndExpr(self, ctx):
        return self._logic(ctx, True)

    def visitOrExpr(self, ctx):
        return self._logic(ctx, False)

    def visitUnaryExpr(self, ctx):
        v = self.val(ctx.expr())
        op = ctx.op.text
        b = self.builder
        if op == "+":
            return v
        if op == "-":
            return b.fneg(v) if v.type == F64 else b.neg(v)
        return b.not_(v)  # '!' em i1, '~' em i32

    def visitCondExpr(self, ctx):
        b = self.builder
        c = self.val(ctx.expr(0))
        then, other, end = self.new_block("cond.then"), self.new_block("cond.else"), self.new_block("cond.end")
        b.cbranch(c, then, other)
        b.position_at_end(then)
        v1 = self.val(ctx.expr(1))
        b1 = b.block
        b.branch(end)
        b.position_at_end(other)
        v2 = self.val(ctx.expr(2))
        b2 = b.block
        b.branch(end)
        b.position_at_end(end)
        phi = b.phi(v1.type)
        phi.add_incoming(v1, b1)
        phi.add_incoming(v2, b2)
        return phi
