# Generated from C:/Documentos Locais/Codigos Locais/UFPI/Compiladores/joyful-vars-lang/grammar/Lang.g4 by ANTLR 4.13.2
from antlr4 import *
if "." in __name__:
    from .LangParser import LangParser
else:
    from LangParser import LangParser

# This class defines a complete generic visitor for a parse tree produced by LangParser.

class LangVisitor(ParseTreeVisitor):

    # Visit a parse tree produced by LangParser#program.
    def visitProgram(self, ctx:LangParser.ProgramContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#sep.
    def visitSep(self, ctx:LangParser.SepContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#topDecl.
    def visitTopDecl(self, ctx:LangParser.TopDeclContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#typeDecl.
    def visitTypeDecl(self, ctx:LangParser.TypeDeclContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#member.
    def visitMember(self, ctx:LangParser.MemberContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#attrList.
    def visitAttrList(self, ctx:LangParser.AttrListContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#methodDecl.
    def visitMethodDecl(self, ctx:LangParser.MethodDeclContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#methodParams.
    def visitMethodParams(self, ctx:LangParser.MethodParamsContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#funcDecl.
    def visitFuncDecl(self, ctx:LangParser.FuncDeclContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#params.
    def visitParams(self, ctx:LangParser.ParamsContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#param.
    def visitParam(self, ctx:LangParser.ParamContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#retType.
    def visitRetType(self, ctx:LangParser.RetTypeContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#typeSpec.
    def visitTypeSpec(self, ctx:LangParser.TypeSpecContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#arrayDecl.
    def visitArrayDecl(self, ctx:LangParser.ArrayDeclContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#scalarDecl.
    def visitScalarDecl(self, ctx:LangParser.ScalarDeclContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#block.
    def visitBlock(self, ctx:LangParser.BlockContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#declStmt.
    def visitDeclStmt(self, ctx:LangParser.DeclStmtContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#assignStmt.
    def visitAssignStmt(self, ctx:LangParser.AssignStmtContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#incStmt.
    def visitIncStmt(self, ctx:LangParser.IncStmtContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#ifStmtAlt.
    def visitIfStmtAlt(self, ctx:LangParser.IfStmtAltContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#whileStmt.
    def visitWhileStmt(self, ctx:LangParser.WhileStmtContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#returnStmt.
    def visitReturnStmt(self, ctx:LangParser.ReturnStmtContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#breakStmt.
    def visitBreakStmt(self, ctx:LangParser.BreakStmtContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#continueStmt.
    def visitContinueStmt(self, ctx:LangParser.ContinueStmtContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#freeCallStmt.
    def visitFreeCallStmt(self, ctx:LangParser.FreeCallStmtContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#exprStmt.
    def visitExprStmt(self, ctx:LangParser.ExprStmtContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#ifStmt.
    def visitIfStmt(self, ctx:LangParser.IfStmtContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#assignOp.
    def visitAssignOp(self, ctx:LangParser.AssignOpContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#assignAction.
    def visitAssignAction(self, ctx:LangParser.AssignActionContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#incAction.
    def visitIncAction(self, ctx:LangParser.IncActionContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#exprAction.
    def visitExprAction(self, ctx:LangParser.ExprActionContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#lvalue.
    def visitLvalue(self, ctx:LangParser.LvalueContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#lvalueSuffix.
    def visitLvalueSuffix(self, ctx:LangParser.LvalueSuffixContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#rhs.
    def visitRhs(self, ctx:LangParser.RhsContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#freeCall.
    def visitFreeCall(self, ctx:LangParser.FreeCallContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#callee.
    def visitCallee(self, ctx:LangParser.CalleeContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#freeArgs.
    def visitFreeArgs(self, ctx:LangParser.FreeArgsContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#memberExpr.
    def visitMemberExpr(self, ctx:LangParser.MemberExprContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#condExpr.
    def visitCondExpr(self, ctx:LangParser.CondExprContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#orExpr.
    def visitOrExpr(self, ctx:LangParser.OrExprContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#bandExpr.
    def visitBandExpr(self, ctx:LangParser.BandExprContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#borExpr.
    def visitBorExpr(self, ctx:LangParser.BorExprContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#shiftExpr.
    def visitShiftExpr(self, ctx:LangParser.ShiftExprContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#indexExpr.
    def visitIndexExpr(self, ctx:LangParser.IndexExprContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#eqExpr.
    def visitEqExpr(self, ctx:LangParser.EqExprContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#unaryExpr.
    def visitUnaryExpr(self, ctx:LangParser.UnaryExprContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#primaryExpr.
    def visitPrimaryExpr(self, ctx:LangParser.PrimaryExprContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#addExpr.
    def visitAddExpr(self, ctx:LangParser.AddExprContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#mulExpr.
    def visitMulExpr(self, ctx:LangParser.MulExprContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#powExpr.
    def visitPowExpr(self, ctx:LangParser.PowExprContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#relExpr.
    def visitRelExpr(self, ctx:LangParser.RelExprContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#callExpr.
    def visitCallExpr(self, ctx:LangParser.CallExprContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#andExpr.
    def visitAndExpr(self, ctx:LangParser.AndExprContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#intLit.
    def visitIntLit(self, ctx:LangParser.IntLitContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#fpLit.
    def visitFpLit(self, ctx:LangParser.FpLitContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#stringLit.
    def visitStringLit(self, ctx:LangParser.StringLitContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#chrLit.
    def visitChrLit(self, ctx:LangParser.ChrLitContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#boolLit.
    def visitBoolLit(self, ctx:LangParser.BoolLitContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#idRef.
    def visitIdRef(self, ctx:LangParser.IdRefContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#ownRef.
    def visitOwnRef(self, ctx:LangParser.OwnRefContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#parenExpr.
    def visitParenExpr(self, ctx:LangParser.ParenExprContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#args.
    def visitArgs(self, ctx:LangParser.ArgsContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by LangParser#exprOnly.
    def visitExprOnly(self, ctx:LangParser.ExprOnlyContext):
        return self.visitChildren(ctx)



del LangParser