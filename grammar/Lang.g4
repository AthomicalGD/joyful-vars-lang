// Gramática da linguagem Joyful Vars (estilo C, sem ';' obrigatório).
// Alvo: Python3. Gerar com:  python scripts/gen_parser.py
//
// Observações:
//  * As quebras de linha (NL) são filtradas pelo lexer próprio
//    (compiler/lexer.py): ele descarta NL depois de operador binário, ',',
//    '(' / '[' abertos, NLs repetidos e o NL antes de 'else'.
//  * O predicado {self.isTypeName()}? consulta os nomes de 'type' coletados
//    numa pré-varredura dos tokens (o mesmo truque do typedef em C). Ele
//    resolve 'Circulo y' (declaração) x 'out y' (chamada sem parênteses).
//  * 'rhs' e 'stmt' tentam primeiro a chamada sem parênteses (freeCall).
//    Quando o nome chamado é uma variável (ex.: 'x -1'), o visitor semântico
//    reinterpreta o trecho como expressão comum.

grammar Lang;

// ------------------------------------------------------------------ parser

program
    : sep* (topDecl (sep+ topDecl)*)? sep* EOF
    ;

sep : NL | SEMI ;

topDecl
    : typeDecl
    | funcDecl
    | varDecl
    ;

// ---- type
typeDecl
    : TYPE ID LBRACE sep* (member (sep+ member)*)? sep* RBRACE
    ;

member
    : methodDecl
    | attrList
    ;

attrList
    : varDecl (COMMA varDecl)*
    ;

methodDecl
    : METHOD ID LPAREN methodParams? RPAREN RETURNS retType block
    ;

methodParams
    : OWN (COMMA param)*
    | param (COMMA param)*
    ;

// ---- function
funcDecl
    : FUNCTION ID LPAREN params? RPAREN RETURNS retType block
    ;

params
    : param (COMMA param)*
    ;

param
    : typeSpec ARR? ID
    ;

retType
    : typeSpec
    | NIL
    ;

typeSpec
    : INT_T
    | FP_T
    | STRING_T
    | BOOL_T
    | CHR_T
    | {self.isTypeName()}? ID
    ;

// ---- declarações de variável
varDecl
    : FIXED? typeSpec ARR ID ASSIGN expr       # arrayDecl
    | FIXED? typeSpec ID (ASSIGN rhs)?         # scalarDecl
    ;

// ---- blocos e sentenças
block
    : LBRACE sep* (stmt (sep+ stmt)*)? sep* RBRACE
    ;

stmt
    : varDecl                                  # declStmt
    | lvalue op=assignOp rhs                   # assignStmt
    | lvalue op=(INC | DEC)                    # incStmt
    | ifStmt                                   # ifStmtAlt
    | WHILE expr (WITH action (COMMA action)*)? DO block   # whileStmt
    | ARROW rhs?                               # returnStmt
    | BREAK                                    # breakStmt
    | CONTINUE                                 # continueStmt
    | freeCall                                 # freeCallStmt
    | expr                                     # exprStmt
    ;

ifStmt
    : IF expr block (ELSE (ifStmt | block))?
    ;

assignOp
    : ASSIGN | ADD_ASSIGN | SUB_ASSIGN | MUL_ASSIGN
    | DIV_ASSIGN | MOD_ASSIGN | POW_ASSIGN
    ;

// ação do 'with': atribuição, ++/-- ou chamada com parênteses
action
    : lvalue op=assignOp expr                  # assignAction
    | lvalue op=(INC | DEC)                    # incAction
    | expr                                     # exprAction
    ;

lvalue
    : (ID | OWN) lvalueSuffix*
    ;

lvalueSuffix
    : DOT ID
    | LBRACK expr RBRACK
    ;

// ---- chamadas estilo Ruby (sem parênteses)
rhs
    : freeCall
    | expr
    ;

freeCall
    : callee freeArgs
    ;

callee
    : (ID | OWN) lvalueSuffix*
    ;

freeArgs
    : expr (COMMA expr)*
    ;

// ---- expressões (ordem = precedência, da maior para a menor)
expr
    : expr DOT ID                                  # memberExpr
    | expr LBRACK expr RBRACK                      # indexExpr
    | expr LPAREN args? RPAREN                     # callExpr
    | <assoc=right> expr POW expr                  # powExpr
    | op=(MINUS | PLUS | NOT | TILDE) expr         # unaryExpr
    | expr op=(STAR | SLASH | PERCENT) expr        # mulExpr
    | expr op=(PLUS | MINUS) expr                  # addExpr
    | expr op=(SHL | SHR) expr                     # shiftExpr
    | expr op=(LT | LE | GT | GE) expr             # relExpr
    | expr op=(EQ | NE) expr                       # eqExpr
    | expr BAND expr                               # bandExpr
    | expr BOR expr                                # borExpr
    | expr AND expr                                # andExpr
    | expr OR expr                                 # orExpr
    | <assoc=right> expr QUESTION expr COLON expr  # condExpr
    | primary                                      # primaryExpr
    ;

primary
    : INT_LIT                                  # intLit
    | FP_LIT                                   # fpLit
    | STRING_LIT                               # stringLit
    | CHR_LIT                                  # chrLit
    | (TRUE | FALSE)                           # boolLit
    | ID                                       # idRef
    | OWN                                      # ownRef
    | LPAREN expr RPAREN                       # parenExpr
    ;

args
    : expr (COMMA expr)*
    ;

// ponto de entrada para reparsear trechos (interpolação, reinterpretação)
exprOnly
    : expr EOF
    ;

// ------------------------------------------------------------------- lexer

INT_T     : 'int' ;
FP_T      : 'fp' ;
STRING_T  : 'string' ;
BOOL_T    : 'bool' ;
CHR_T     : 'chr' ;
ARR       : 'arr' ;
FIXED     : 'fixed' ;
TYPE      : 'type' ;
METHOD    : 'method' ;
FUNCTION  : 'function' ;
RETURNS   : 'returns' ;
NIL       : 'nil' ;
OWN       : 'own' ;
IF        : 'if' ;
ELSE      : 'else' ;
WHILE     : 'while' ;
WITH      : 'with' ;
DO        : 'do' ;
BREAK     : 'break' ;
CONTINUE  : 'continue' ;
TRUE      : 'true' ;
FALSE     : 'false' ;

ARROW      : '->' ;
INC        : '++' ;
DEC        : '--' ;
ADD_ASSIGN : '+=' ;
SUB_ASSIGN : '-=' ;
MUL_ASSIGN : '*=' ;
DIV_ASSIGN : '/=' ;
MOD_ASSIGN : '%=' ;
POW_ASSIGN : '^=' ;
SHL        : '<<' ;
SHR        : '>>' ;
LE         : '<=' ;
GE         : '>=' ;
EQ         : '==' ;
NE         : '!=' ;
AND        : '&&' ;
OR         : '||' ;
LT         : '<' ;
GT         : '>' ;
ASSIGN     : '=' ;
PLUS       : '+' ;
MINUS      : '-' ;
STAR       : '*' ;
SLASH      : '/' ;
PERCENT    : '%' ;
POW        : '^' ;
NOT        : '!' ;
TILDE      : '~' ;
BAND       : '&' ;
BOR        : '|' ;
QUESTION   : '?' ;
COLON      : ':' ;
DOT        : '.' ;
COMMA      : ',' ;
SEMI       : ';' ;
LPAREN     : '(' ;
RPAREN     : ')' ;
LBRACE     : '{' ;
RBRACE     : '}' ;
LBRACK     : '[' ;
RBRACK     : ']' ;

FP_LIT     : [0-9]+ '.' [0-9]+ ([eE] [+-]? [0-9]+)? ;
INT_LIT    : [0-9]+ ;
STRING_LIT : '"' ( '\\' . | ~["\\\r\n] )* '"' ;
CHR_LIT    : '\'' ( '\\' . | ~['\\\r\n] ) '\'' ;
ID         : [A-Za-z_] [A-Za-z0-9_]* ;

NL            : '\r'? '\n' ;
WS            : [ \t\f]+ -> skip ;
LINE_COMMENT  : '//' ~[\r\n]* -> channel(HIDDEN) ;
BLOCK_COMMENT : '/*' .*? '*/' -> channel(HIDDEN) ;

// qualquer outro caractere vira erro léxico tratado pelo listener
ERROR_CHAR : . ;
