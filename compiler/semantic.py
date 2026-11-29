"""Visitor 2 — análise semântica.

Verifica tipos, escopo, constantes e retornos, e anota a árvore (dicionários
indexados por ctx) para o gerador de código:

  ann.type[ctx]     tipo de cada expressão
  ann.conv[ctx]     conversão implícita a aplicar no valor de ctx (tipo destino)
  ann.optype[ctx]   tipo dos operandos de operadores binários / atribuições compostas
  ann.sym[ctx]      VarSymbol resolvido (IdRef, MemberExpr de atributo)
  ann.call[ctx]     CallInfo das chamadas (CallExpr, freeCall, chamadas sem parênteses)
  ann.replace[ctx]  freeCall reinterpretado como expressão comum (ex.: 'x -1')
  ann.callee[ctx]   expressão do chamado de um freeCall
  ann.interp[ctx]   partes de uma string interpolada
  ann.lv[ctx]       (base, passos) de um lvalue
  ann.decl[ctx]     VarSymbol criado por uma declaração
  ann.func[ctx]     FuncInfo de uma função/método
  ann.loop[ctx]     informações de laço
"""
from . import types as T
from .errors import LEXICO
from .consteval import ConstEvaluator, NotConst, convert
from .generated.LangParser import LangParser as P
from .generated.LangVisitor import LangVisitor
from .interp import LiteralError, decode_char, split_string
from .parsing import parse_expr, source_text
from .symtab import BUILTINS, Scope, VarSymbol

ERR = T.ERR


class CallInfo:
    def __init__(self, kind, name, func=None, recv=None, args=(), ret=T.NIL):
        self.kind = kind          # 'builtin' | 'func' | 'method'
        self.name = name
        self.func = func          # FuncInfo
        self.recv = recv          # expr ctx do objeto, 'own' ou None
        self.args = list(args)    # ctxs dos argumentos
        self.arg_types = []
        self.ret = ret
        self.enter_type = None    # tipo pedido a enter()


class LoopInfo:
    def __init__(self):
        self.has_break = False


class Ann:
    def __init__(self):
        for k in ("type", "conv", "optype", "sym", "call", "replace", "callee",
                  "interp", "lv", "decl", "func", "loop", "char"):
            setattr(self, k, {})


class Analyzer(LangVisitor):
    def __init__(self, diag, symtab, type_names):
        self.diag = diag
        self.st = symtab
        self.type_names = type_names
        self.ann = Ann()
        self.globals = Scope(kind="global")
        self.scope = self.globals
        self.func = None          # FuncInfo atual
        self.cur_type = None      # TypeInfo do método atual
        self.loops = []
        self._member = {}

    # ================================================================ util
    def err(self, where, msg, kind=None):
        if kind is None:
            self.diag.error(where, msg)
        else:
            self.diag.error(where, msg, kind)
        return ERR

    def reparse(self, text, tok, column_offset=0):
        return parse_expr(text, self.diag, self.type_names, tok.line, tok.column + column_offset)

    def coerce(self, ctx, src, dst, what="valor"):
        """Verifica que src pode ser usado onde dst é esperado; anota conversão."""
        if src is ERR or dst is ERR or src == dst:
            return True
        if src.is_nil:
            self.err(ctx, f"{what}: a chamada não devolve valor (returns nil)")
            return False
        if T.implicit_ok(src, dst):
            self.ann.conv[ctx] = dst
            return True
        if src.is_arr and dst.is_arr:
            self.err(ctx, f"{what}: vetores não podem ser atribuídos nem convertidos")
        else:
            self.err(ctx, f"{what}: esperado {dst}, encontrado {src}")
        return False

    def lookup_var(self, name):
        return self.scope.lookup(name)

    def check_new_name(self, name, tok):
        if name in BUILTINS:
            self.err(tok, f"'{name}' é uma função nativa e não pode ser redeclarada")
            return False
        if name in self.st.funcs or name in self.st.types:
            self.err(tok, f"'{name}' já é nome de função ou type")
            return False
        return True

    def declare(self, sym, tok):
        if not self.scope.declare(sym):
            self.err(tok, f"'{sym.name}' já declarado neste bloco")

    def const_eval(self, ctx):
        """Avalia ctx como constante usando as globais fixed visíveis; levanta NotConst."""
        def lookup(name):
            s = self.globals.lookup(name)
            return s if s is not None and s.fixed and s.const is not None else None

        def sub(src, tok, off):
            return self.reparse(src, tok, off)

        return ConstEvaluator(lookup, sub).eval(ctx)

    def own_method(self, name):
        if self.cur_type is not None and name in self.cur_type.methods:
            return self.cur_type.methods[name]
        return None

    def is_callable_name(self, name):
        if self.lookup_var(name) is not None:
            return False
        return self.own_method(name) is not None or name in self.st.funcs or name in BUILTINS

    # ================================================================ programa
    def run(self, tree):
        for top in tree.topDecl():
            if top.typeDecl():
                self.type_decl(top.typeDecl())
            elif top.funcDecl():
                ctx = top.funcDecl()
                f = self.st.funcs.get(ctx.ID().getText())
                if f is not None and f.ctx is ctx:
                    self.function(f, None)
            else:
                self.global_decl(top.varDecl())
        return self.ann

    def type_decl(self, ctx):
        info = self.st.types.get(ctx.ID().getText())
        if info is None or info.ctx is not ctx:
            return
        for m in ctx.member():
            md = m.methodDecl()
            if md is not None:
                f = info.methods.get(md.ID().getText())
                if f is not None and f.ctx is md:
                    self.function(f, info)

    def global_decl(self, vd):
        name = vd.ID().getText()
        tok = vd.ID().symbol
        base = self.resolve_type(vd.typeSpec())
        fixed = vd.FIXED() is not None
        if isinstance(vd, P.ArrayDeclContext):
            if fixed:
                self.err(vd, "vetores não podem ser fixed")
            sym = VarSymbol(name, T.Arr(base), "global", ctx=vd)
            try:
                st, size = self.const_eval(vd.expr())
                if st == T.CHR:
                    size = ord(size)
                elif st != T.INT:
                    self.err(vd.expr(), f"tamanho do vetor deve ser int, encontrado {st}")
                    size = 1
                if size <= 0:
                    self.err(vd.expr(), "tamanho do vetor deve ser maior que zero")
                    size = 1
            except NotConst as e:
                self.err(e.ctx, f"tamanho de vetor global deve ser constante: {e.msg}")
                size = 1
            sym.arr_size = size
        else:
            sym = VarSymbol(name, base, "global", fixed=fixed, ctx=vd)
            rhs = vd.rhs()
            if rhs is None:
                if fixed:
                    self.err(tok, f"constante '{name}' sem valor")
            elif base.is_struct:
                self.err(rhs, f"global '{name}' de type não aceita valor inicial")
            elif rhs.expr() is None:
                self.err(rhs, f"valor inicial da global '{name}' deve ser constante")
            else:
                try:
                    vt, v = self.const_eval(rhs.expr())
                    if T.implicit_ok(vt, base):
                        sym.const = convert(vt, v, base)
                    else:
                        self.err(rhs, f"valor inicial de '{name}': esperado {base}, encontrado {vt}")
                except NotConst as e:
                    self.err(e.ctx, f"valor inicial da global '{name}' deve ser constante: {e.msg}")
        if self.check_new_name(name, tok):
            self.declare(sym, tok)
        self.st.globals_.append(sym)
        self.ann.decl[vd] = sym

    def resolve_type(self, ts):
        text = ts.getText()
        if text in T.BASIC_BY_NAME:
            return T.BASIC_BY_NAME[text]
        info = self.st.types.get(text)
        return info.struct if info else ERR

    # ================================================================ funções
    def function(self, f, owner):
        self.ann.func[f.ctx] = f
        self.func = f
        self.cur_type = owner
        scope = self.globals
        if owner is not None and f.has_own:
            scope = Scope(scope, kind="attrs")
            for a in owner.attrs.values():
                scope.declare(a)
        scope = Scope(scope, kind="func")
        for p in f.params:
            scope.declare(p)
        self.scope = scope
        falls = self.block_body(f.ctx.block())
        if falls and f.ret != T.NIL:
            self.err(f.ctx.block().stop,
                     f"'{f.display}' deve terminar em '-> valor' em todos os caminhos")
        self.scope = self.globals
        self.func = None
        self.cur_type = None

    def block_body(self, block):
        """Analisa as sentenças no escopo atual; devolve True se o fim é alcançável."""
        falls = True
        for s in block.stmt():
            r = self.visit(s)
            if r is False:
                falls = False
        return falls

    def block(self, block):
        saved = self.scope
        self.scope = Scope(saved)
        falls = self.block_body(block)
        self.scope = saved
        return falls

    # ================================================================ sentenças
    # Cada visitXxx de sentença devolve True se a execução pode seguir adiante.

    def visitDeclStmt(self, ctx):
        vd = ctx.varDecl()
        name = vd.ID().getText()
        tok = vd.ID().symbol
        base = self.resolve_type(vd.typeSpec())
        fixed = vd.FIXED() is not None
        if isinstance(vd, P.ArrayDeclContext):
            if fixed:
                self.err(vd, "vetores não podem ser fixed")
            st = self.visit(vd.expr())
            self.coerce(vd.expr(), st, T.INT, "tamanho do vetor")
            sym = VarSymbol(name, T.Arr(base), "local", ctx=vd)
        else:
            sym = VarSymbol(name, base, "local", fixed=fixed, ctx=vd)
            rhs = vd.rhs()
            if rhs is not None:
                rt = self.rhs(rhs, base)
                self.coerce(rhs, rt, base, f"inicialização de '{name}'")
            elif fixed:
                self.err(tok, f"constante '{name}' sem valor")
        if self.check_new_name(name, tok):
            self.declare(sym, tok)
        self.ann.decl[vd] = sym
        return True

    def visitAssignStmt(self, ctx):
        self.assignment(ctx, ctx.lvalue(), ctx.op.getText(), ctx.rhs(), is_rhs=True)
        return True

    def visitAssignAction(self, ctx):
        self.assignment(ctx, ctx.lvalue(), ctx.op.getText(), ctx.expr(), is_rhs=False)

    def assignment(self, ctx, lv, op, value, is_rhs):
        tx, sym = self.lvalue(lv)
        if tx is ERR:
            self.visit_value(value, is_rhs, None)
            return
        if tx.is_arr:
            self.visit_value(value, is_rhs, None)
            self.err(lv, "não há atribuição entre vetores inteiros")
            return
        if op == "=":
            vt = self.visit_value(value, is_rhs, tx)
            self.coerce(value, vt, tx, "atribuição")
            return
        vt = self.visit_value(value, is_rhs, None)
        if vt is ERR:
            return
        bop = op[:-1]
        if bop == "+" and tx == T.STRING:
            if not vt.is_basic:
                self.err(value, f"concatenação com {vt}")
            self.ann.optype[ctx] = T.STRING
            return
        if not (T.is_numeric(tx) and T.is_numeric(vt)):
            self.err(ctx, f"'{op}' inválido entre {tx} e {vt}")
            return
        if bop == "%":
            res = T.INT
            self.coerce(value, vt, T.INT, "'%='")
        elif bop == "^":
            if vt == T.FP or tx == T.FP or self._negative_const(value):
                res = T.FP
            else:
                res = T.INT
        else:
            res = T.FP if T.FP in (tx, vt) else T.INT
        if res != tx:
            self.err(ctx, f"'{op}': resultado {res} não pode ser guardado em {tx}")
            return
        self.coerce(value, vt, res, f"'{op}'")
        self.ann.optype[ctx] = res

    def visitIncStmt(self, ctx):
        self.increment(ctx.lvalue(), ctx.op.text)
        return True

    def visitIncAction(self, ctx):
        self.increment(ctx.lvalue(), ctx.op.text)

    def increment(self, lv, op):
        tx, _ = self.lvalue(lv)
        if tx is not ERR and tx not in (T.INT, T.FP):
            self.err(lv, f"'{op}' exige int ou fp, encontrado {tx}")

    def visitExprAction(self, ctx):
        self.expr_statement(ctx.expr())

    def visitIfStmtAlt(self, ctx):
        return self.if_stmt(ctx.ifStmt())

    def if_stmt(self, ctx):
        self.condition(ctx.expr(), "if")
        falls = self.block(ctx.block(0))
        if ctx.ELSE() is None:
            return True
        if ctx.ifStmt() is not None:
            other = self.if_stmt(ctx.ifStmt())
        else:
            other = self.block(ctx.block(1))
        return falls or other

    def condition(self, expr, what):
        t = self.visit(expr)
        if t is not ERR and t != T.BOOL:
            self.err(expr, f"condição do {what} deve ser bool, encontrado {t}")

    def visitWhileStmt(self, ctx):
        self.condition(ctx.expr(), "while")
        info = LoopInfo()
        self.ann.loop[ctx] = info
        self.loops.append(info)
        for a in ctx.action():
            self.visit(a)
        self.block(ctx.block())
        self.loops.pop()
        cond = ctx.expr()
        infinite = (isinstance(cond, P.PrimaryExprContext)
                    and isinstance(cond.primary(), P.BoolLitContext)
                    and cond.getText() == "true")
        return not (infinite and not info.has_break)

    def visitReturnStmt(self, ctx):
        f = self.func
        rhs = ctx.rhs()
        if f.ret == T.NIL:
            if rhs is not None:
                self.rhs(rhs, None)
                self.err(rhs, f"'{f.display}' returns nil: use '->' sem valor")
        elif rhs is None:
            self.err(ctx, f"'{f.display}' deve devolver {f.ret}")
        else:
            rt = self.rhs(rhs, None)
            self.coerce(rhs, rt, f.ret, "valor de retorno")
        return False

    def visitBreakStmt(self, ctx):
        if not self.loops:
            self.err(ctx, "'break' fora de laço")
        else:
            self.loops[-1].has_break = True
        return False

    def visitContinueStmt(self, ctx):
        if not self.loops:
            self.err(ctx, "'continue' fora de laço")
        return False

    def visitFreeCallStmt(self, ctx):
        self.free_call(ctx.freeCall(), None, as_stmt=True)
        return True

    def visitExprStmt(self, ctx):
        self.expr_statement(ctx.expr())
        return True

    def expr_statement(self, e):
        """Uma expressão isolada só vale se for chamada (com ou sem parênteses)."""
        if isinstance(e, P.CallExprContext) or self.bare_call_target(e) is not None:
            self.visit_value_expr(e, None)
        else:
            self.visit(e)
            self.err(e, "expressão não é uma sentença (esperada chamada ou atribuição)")

    # ================================================================ lvalue
    def lvalue(self, lv):
        """Devolve (tipo, VarSymbol base). Anota ann.lv[lv] = (base, passos)."""
        base_tok = lv.getChild(0)
        steps = []
        if base_tok.symbol.type == P.OWN:
            if not (self.func and self.func.has_own):
                return self.err(lv, "'own' só existe em método com own"), None
            if not lv.lvalueSuffix():
                return self.err(lv, "não é possível atribuir a 'own'"), None
            base = "own"
            t = self.cur_type.struct
            sym = None
        else:
            name = base_tok.getText()
            sym = self.lookup_var(name)
            if sym is None:
                return self.err(lv, f"'{name}' não declarado"), None
            base = sym
            t = sym.type
        last_sym = sym
        for suf in lv.lvalueSuffix():
            if suf.ID() is not None:
                mname = suf.ID().getText()
                if not t.is_struct:
                    return self.err(suf, f"'.{mname}' aplicado a {t}"), None
                a = t.info.attrs.get(mname)
                if a is None:
                    return self.err(suf, f"'{t.info.name}' não tem atributo '{mname}'"), None
                steps.append(("attr", a))
                t = a.type
                last_sym = a
            else:
                it = self.visit(suf.expr())
                self.coerce(suf.expr(), it, T.INT, "índice")
                if not t.is_arr:
                    return self.err(suf, f"índice aplicado a {t}"), None
                steps.append(("index", suf.expr(), t.elem))
                t = t.elem
                last_sym = None
        if last_sym is not None and last_sym.fixed:
            self.err(lv, f"'{last_sym.name}' é constante (fixed) e não pode ser alterada")
        self.ann.lv[lv] = (base, steps)
        return t, sym

    # ================================================================ rhs e chamadas
    def visit_value(self, ctx, is_rhs, target):
        if is_rhs:
            return self.rhs(ctx, target)
        return self.visit_value_expr(ctx, target)

    def rhs(self, ctx, target):
        if ctx.freeCall() is not None:
            t = self.free_call(ctx.freeCall(), target, as_stmt=False)
            e = ctx.freeCall()
        else:
            e = ctx.expr()
            t = self.visit_value_expr(e, target)
        # o rhs "vale" o valor do filho; o gerador usa ann.replace[rhs]
        self.ann.replace[ctx] = e
        self.ann.type[ctx] = t
        return t

    def visit_value_expr(self, e, target):
        """Expressão em posição de lado direito inteiro: aceita chamada sem parênteses
        de função sem parâmetros e dá contexto a enter()."""
        tgt = self.bare_call_target(e)
        if tgt is not None:
            return self.call(e, e, [], target)
        if isinstance(e, P.CallExprContext):
            return self.call(e, e.expr(), e.args().expr() if e.args() else [], target)
        return self.visit(e)

    def bare_call_target(self, e):
        """Se `e` é um nome de função/método sem parênteses, devolve-o; senão None."""
        if isinstance(e, P.PrimaryExprContext) and isinstance(e.primary(), P.IdRefContext):
            return e if self.is_callable_name(e.getText()) else None
        if isinstance(e, P.MemberExprContext):
            kind = self.member_target(e)[0]
            return e if kind == "method" else None
        return None

    def member_target(self, e):
        """Classifica obj.nome: ('attr', sym, objtype) | ('method', FuncInfo, recv) | ('err',)."""
        if e in self._member:
            return self._member[e]
        obj = e.expr()
        name = e.ID().getText()
        res = ("err",)
        # Tipo.metodo (método sem own chamado pelo nome do type)
        if (isinstance(obj, P.PrimaryExprContext) and isinstance(obj.primary(), P.IdRefContext)
                and self.lookup_var(obj.getText()) is None and obj.getText() in self.st.types):
            info = self.st.types[obj.getText()]
            m = info.methods.get(name)
            if m is None:
                self.err(e, f"'{info.name}' não tem método '{name}'")
            elif m.has_own:
                self.err(e, f"'{info.name}.{name}' usa own e precisa de uma instância")
            else:
                res = ("method", m, None)
        else:
            ot = self.visit(obj)
            if ot is ERR:
                pass
            elif not ot.is_struct:
                self.err(e, f"'.{name}' aplicado a {ot}")
            elif name in ot.info.attrs:
                res = ("attr", ot.info.attrs[name], ot)
            elif name in ot.info.methods:
                m = ot.info.methods[name]
                res = ("method", m, obj if m.has_own else None)
            else:
                self.err(e, f"'{ot.info.name}' não tem membro '{name}'")
        self._member[e] = res
        return res

    def peek_callable(self, callee):
        """Decide, sem anotar nada, se a cadeia de um freeCall nomeia algo chamável."""
        base = callee.getChild(0)
        sufs = callee.lvalueSuffix()
        if not sufs:
            return base.symbol.type == P.ID and self.is_callable_name(base.getText())
        if sufs[-1].ID() is None:
            return False
        if base.symbol.type == P.OWN:
            if not (self.func and self.func.has_own):
                return False
            t = self.cur_type.struct
        else:
            name = base.getText()
            sym = self.lookup_var(name)
            if sym is None:
                if name in self.st.types and len(sufs) == 1:
                    return sufs[0].ID().getText() in self.st.types[name].methods
                return False
            t = sym.type
        for s in sufs[:-1]:
            if s.ID() is not None:
                if not t.is_struct or s.ID().getText() not in t.info.attrs:
                    return False
                t = t.info.attrs[s.ID().getText()].type
            else:
                if not t.is_arr:
                    return False
                t = t.elem
        return t.is_struct and sufs[-1].ID().getText() in t.info.methods

    def free_call(self, fc, target, as_stmt):
        args = fc.freeArgs().expr()
        callee = fc.callee()
        # 'f(a) + 1' (parêntese colado ao nome) é chamada comum dentro de uma
        # expressão; 'f (a) + 1' (com espaço) passa '(a) + 1' como argumento.
        first = args[0].start
        glued = first.type == P.LPAREN and first.start == callee.stop.stop + 1
        if self.peek_callable(callee) and not glued:
            cexpr = self.reparse(source_text(callee), callee.start)
            if cexpr is None:
                return ERR
            self.ann.callee[fc] = cexpr
            return self.call(fc, cexpr, args, target)
        new = self.reparse(source_text(fc), fc.start)
        if new is None:
            return ERR
        self.ann.replace[fc] = new
        if as_stmt:
            self.expr_statement(new)
            return T.NIL
        t = self.visit_value_expr(new, target)
        self.ann.type[fc] = t
        return t

    def call(self, call_ctx, callee, args, target):
        """Analisa uma chamada. `callee` é IdRef (via PrimaryExpr) ou MemberExpr."""
        info = None
        if isinstance(callee, P.PrimaryExprContext) and isinstance(callee.primary(), P.IdRefContext):
            name = callee.getText()
            if self.lookup_var(name) is not None:
                for a in args:
                    self.visit(a)
                return self.err(callee, f"'{name}' é variável, não função")
            m = self.own_method(name)
            if m is not None:
                if m.has_own and not self.func.has_own:
                    return self.err(callee, f"'{name}' usa own; não pode ser chamado de método sem own")
                info = CallInfo("method", name, m, "own" if m.has_own else None)
            elif name in self.st.funcs:
                info = CallInfo("func", name, self.st.funcs[name])
            elif name in BUILTINS:
                info = CallInfo("builtin", name)
            else:
                for a in args:
                    self.visit(a)
                return self.err(callee, f"função '{name}' não declarada")
        elif isinstance(callee, P.MemberExprContext):
            res = self.member_target(callee)
            if res[0] == "err":
                for a in args:
                    self.visit(a)
                return ERR
            if res[0] == "attr":
                for a in args:
                    self.visit(a)
                return self.err(callee, f"'{callee.ID().getText()}' é atributo, não método")
            info = CallInfo("method", res[1].name, res[1], res[2])
        else:
            for a in args:
                self.visit(a)
            return self.err(callee, "esta expressão não pode ser chamada")

        info.args = list(args)
        self.ann.call[call_ctx] = info
        if info.kind == "builtin":
            t = self.builtin(info, call_ctx, args, target)
        else:
            f = info.func
            if len(args) != len(f.params):
                self.err(call_ctx, f"'{f.display}' espera {len(f.params)} argumento(s), recebeu {len(args)}")
            for a, p in zip(args, f.params):
                at = self.visit(a)
                info.arg_types.append(at)
                if p.type.is_arr:
                    if at is not ERR and at != p.type:
                        self.err(a, f"argumento '{p.name}': esperado {p.type}, encontrado {at}")
                else:
                    self.coerce(a, at, p.type, f"argumento '{p.name}'")
            for a in args[len(f.params):]:
                self.visit(a)
            t = f.ret
            info.ret = t
        self.ann.type[call_ctx] = t
        return t

    # ---------------------------------------------------------------- nativas
    def builtin(self, info, ctx, args, target):
        name = info.name
        types = [self.visit(a) for a in args]
        info.arg_types = types
        if any(t is ERR for t in types):
            return ERR

        def arity(*ns):
            if len(args) not in ns:
                self.err(ctx, f"'{name}' espera {' ou '.join(map(str, ns))} argumento(s), recebeu {len(args)}")
                return False
            return True

        def basic(i):
            if not types[i].is_basic:
                self.err(args[i], f"'{name}' não aceita {types[i]}")
                return False
            return True

        def want(i, *allowed):
            t = types[i]
            if t in allowed:
                return t
            for a in allowed:
                if T.implicit_ok(t, a):
                    self.ann.conv[args[i]] = a
                    types[i] = a
                    return a
            self.err(args[i], f"'{name}': argumento {i + 1} deve ser {' ou '.join(map(str, allowed))}, encontrado {t}")
            return None

        if name == "enter":
            if not arity(0):
                return ERR
            et = target if target is not None and target.is_basic and target is not ERR else T.STRING
            info.enter_type = et
            return et
        if name in ("out", "outline"):
            if not (arity(1) if name == "out" else arity(0, 1)):
                return ERR
            if args:
                basic(0)
            return T.NIL
        if not arity({"bxor": 2, "substr": 3}.get(name, 1)):
            return ERR
        if name == "len":
            if types[0] != T.STRING and not types[0].is_arr:
                self.err(args[0], f"'len' aceita string ou arr, encontrado {types[0]}")
            return T.INT
        if name == "toint":
            want(0, T.FP, T.STRING, T.CHR, T.INT)
            return T.INT
        if name == "tofp":
            want(0, T.INT, T.STRING, T.FP)
            return T.FP
        if name == "tostr":
            basic(0)
            return T.STRING
        if name == "tochr":
            want(0, T.INT)
            return T.CHR
        if name == "abs":
            t = want(0, T.INT, T.FP)
            return t or ERR
        if name == "sqrt":
            want(0, T.FP)
            return T.FP
        if name == "bxor":
            want(0, T.INT)
            want(1, T.INT)
            return T.INT
        if name == "substr":
            want(0, T.STRING)
            want(1, T.INT)
            want(2, T.INT)
            return T.STRING
        return ERR

    # ================================================================ expressões
    def visit(self, ctx):
        t = super().visit(ctx)
        if isinstance(ctx, P.ExprContext) or isinstance(ctx, P.PrimaryContext):
            self.ann.type[ctx] = t
        return t

    def visitPrimaryExpr(self, ctx):
        return self.visit(ctx.primary())

    def visitParenExpr(self, ctx):
        return self.visit(ctx.expr())

    def visitIntLit(self, ctx):
        if int(ctx.getText()) > 2**31 - 1:
            return self.err(ctx, f"literal inteiro {ctx.getText()} fora do intervalo de int", LEXICO)
        return T.INT

    def visitFpLit(self, ctx):
        return T.FP

    def visitBoolLit(self, ctx):
        return T.BOOL

    def visitChrLit(self, ctx):
        try:
            c = decode_char(ctx.getText())
        except LiteralError as e:
            return self.err(ctx, e.msg, LEXICO)
        if ord(c) > 127:
            return self.err(ctx, "chr aceita só caracteres ASCII (8 bits)", LEXICO)
        self.ann.char[ctx] = c
        return T.CHR

    def visitStringLit(self, ctx):
        tok = ctx.STRING_LIT().symbol
        try:
            raw = split_string(tok.text)
        except LiteralError as e:
            return self.err((tok.line, tok.column + e.offset), e.msg, LEXICO)
        parts = []
        for p in raw:
            if p[0] == "lit":
                parts.append(p[1])
                continue
            src, off = p[1], p[2]
            if (tok.text[off - 1] == "@" and src.isidentifier() and self.lookup_var(src) is None
                    and self.is_callable_name(src)):
                return self.err((tok.line, tok.column + off - 1),
                                f"'@{src}' é função e a interpolação termina no espaço; "
                                f"use '@{src}(...)' ou '@{{{src}(...)}}'")
            sub = self.reparse(src, tok, off)
            if sub is None:
                return ERR
            t = self.visit(sub)
            if t is not ERR and not t.is_basic:
                self.err(sub, f"interpolação exige tipo básico, encontrado {t}")
            parts.append(sub)
        self.ann.interp[ctx] = parts
        return T.STRING

    def visitIdRef(self, ctx):
        name = ctx.getText()
        sym = self.lookup_var(name)
        if sym is None:
            if self.is_callable_name(name):
                return self.err(ctx, f"'{name}' é função; dentro de expressões use '{name}(...)'")
            if name in self.st.types:
                return self.err(ctx, f"'{name}' é um type, não um valor")
            return self.err(ctx, f"'{name}' não declarado")
        self.ann.sym[ctx] = sym
        return sym.type

    def visitOwnRef(self, ctx):
        if not (self.func and self.func.has_own):
            return self.err(ctx, "'own' só existe em método com own")
        return self.cur_type.struct

    def visitMemberExpr(self, ctx):
        res = self.member_target(ctx)
        if res[0] == "attr":
            self.ann.sym[ctx] = res[1]
            return res[1].type
        if res[0] == "method":
            return self.err(ctx, f"método '{ctx.ID().getText()}' usado como valor; dentro de expressões use '()'")
        return ERR

    def visitIndexExpr(self, ctx):
        at = self.visit(ctx.expr(0))
        it = self.visit(ctx.expr(1))
        self.coerce(ctx.expr(1), it, T.INT, "índice")
        if at is ERR:
            return ERR
        if not at.is_arr:
            return self.err(ctx, f"índice aplicado a {at}")
        return at.elem

    def visitCallExpr(self, ctx):
        return self.call(ctx, ctx.expr(), ctx.args().expr() if ctx.args() else [], None)

    # ---- operadores
    def _negative_const(self, e):
        try:
            t, v = self.const_eval(e)
        except NotConst:
            return False
        return t in (T.INT, T.FP) and v < 0

    def numeric_pair(self, ctx, l, r, tl, tr, opname):
        if not (T.is_numeric(tl) and T.is_numeric(tr)):
            return self.err(ctx, f"'{opname}' exige números, encontrado {tl} e {tr}")
        res = T.FP if T.FP in (tl, tr) else T.INT
        self.coerce(l, tl, res)
        self.coerce(r, tr, res)
        self.ann.optype[ctx] = res
        return res

    def int_pair(self, ctx, l, r, tl, tr, opname):
        for e, t in ((l, tl), (r, tr)):
            if t not in (T.INT, T.CHR):
                return self.err(e, f"'{opname}' exige int, encontrado {t}")
            self.coerce(e, t, T.INT)
        self.ann.optype[ctx] = T.INT
        return T.INT

    def _bin(self, ctx):
        l, r = ctx.expr(0), ctx.expr(1)
        tl, tr = self.visit(l), self.visit(r)
        return l, r, tl, tr

    def visitPowExpr(self, ctx):
        l, r, tl, tr = self._bin(ctx)
        if ERR in (tl, tr):
            return ERR
        if not (T.is_numeric(tl) and T.is_numeric(tr)):
            return self.err(ctx, f"'^' exige números, encontrado {tl} e {tr}")
        if T.FP in (tl, tr) or self._negative_const(r):
            res = T.FP
        else:
            res = T.INT
        self.coerce(l, tl, res)
        self.coerce(r, tr, res)
        self.ann.optype[ctx] = res
        return res

    def visitUnaryExpr(self, ctx):
        op = ctx.op.text
        e = ctx.expr()
        t = self.visit(e)
        if t is ERR:
            return ERR
        if op == "!":
            if t != T.BOOL:
                return self.err(ctx, f"'!' exige bool, encontrado {t}")
            return T.BOOL
        if op == "~":
            if t not in (T.INT, T.CHR):
                return self.err(ctx, f"'~' exige int, encontrado {t}")
            self.coerce(e, t, T.INT)
            return T.INT
        if not T.is_numeric(t):
            return self.err(ctx, f"'{op}' unário exige número, encontrado {t}")
        if t == T.CHR:
            self.coerce(e, t, T.INT)
            t = T.INT
        return t

    def visitMulExpr(self, ctx):
        l, r, tl, tr = self._bin(ctx)
        if ERR in (tl, tr):
            return ERR
        if ctx.op.text == "%":
            return self.int_pair(ctx, l, r, tl, tr, "%")
        return self.numeric_pair(ctx, l, r, tl, tr, ctx.op.text)

    def visitAddExpr(self, ctx):
        l, r, tl, tr = self._bin(ctx)
        if ERR in (tl, tr):
            return ERR
        if ctx.op.text == "+" and T.STRING in (tl, tr):
            for e, t in ((l, tl), (r, tr)):
                if not t.is_basic:
                    return self.err(e, f"concatenação com {t}")
            self.ann.optype[ctx] = T.STRING
            return T.STRING
        return self.numeric_pair(ctx, l, r, tl, tr, ctx.op.text)

    def visitShiftExpr(self, ctx):
        l, r, tl, tr = self._bin(ctx)
        return ERR if ERR in (tl, tr) else self.int_pair(ctx, l, r, tl, tr, ctx.op.text)

    def visitBandExpr(self, ctx):
        l, r, tl, tr = self._bin(ctx)
        return ERR if ERR in (tl, tr) else self.int_pair(ctx, l, r, tl, tr, "&")

    def visitBorExpr(self, ctx):
        l, r, tl, tr = self._bin(ctx)
        return ERR if ERR in (tl, tr) else self.int_pair(ctx, l, r, tl, tr, "|")

    def _compare(self, ctx, allow_bool):
        l, r, tl, tr = self._bin(ctx)
        if ERR in (tl, tr):
            return ERR
        op = ctx.op.text
        if tl == T.STRING and tr == T.STRING:
            self.ann.optype[ctx] = T.STRING
        elif allow_bool and tl == T.BOOL and tr == T.BOOL:
            self.ann.optype[ctx] = T.BOOL
        elif T.is_numeric(tl) and T.is_numeric(tr):
            self.numeric_pair(ctx, l, r, tl, tr, op)
        else:
            return self.err(ctx, f"'{op}' não compara {tl} com {tr}")
        return T.BOOL

    def visitRelExpr(self, ctx):
        return self._compare(ctx, allow_bool=False)

    def visitEqExpr(self, ctx):
        return self._compare(ctx, allow_bool=True)

    def _logic(self, ctx, op):
        l, r, tl, tr = self._bin(ctx)
        for e, t in ((l, tl), (r, tr)):
            if t is not ERR and t != T.BOOL:
                self.err(e, f"'{op}' exige bool, encontrado {t}")
        return T.BOOL

    def visitAndExpr(self, ctx):
        return self._logic(ctx, "&&")

    def visitOrExpr(self, ctx):
        return self._logic(ctx, "||")

    def visitCondExpr(self, ctx):
        c, a, b = ctx.expr(0), ctx.expr(1), ctx.expr(2)
        self.condition(c, "'?:'")
        ta, tb = self.visit(a), self.visit(b)
        if ERR in (ta, tb):
            return ERR
        if ta == tb and not ta.is_arr and not ta.is_nil:
            return ta
        if T.is_numeric(ta) and T.is_numeric(tb):
            res = T.FP if T.FP in (ta, tb) else T.INT
            self.coerce(a, ta, res)
            self.coerce(b, tb, res)
            return res
        return self.err(ctx, f"ramos do '?:' com tipos incompatíveis ({ta} e {tb})")
