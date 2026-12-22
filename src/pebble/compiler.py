"""Compiler: syntax tree -> bytecode.

The interesting part is deciding where each variable lives:

* `let` at the top level of a script  -> global (looked up by name at run time)
* `let` inside any { block } or function, and function parameters
                                     -> local slot (looked up by number, fast)

Locals are resolved here, at compile time, by walking a stack of scopes. That's
why `GET_LOCAL 2` needs no name lookup when the program runs.

A third kind of variable appears with nested functions:

* a name that is a local of an *enclosing* function -> upvalue

    fn counter() {
      let n = 0;
      fn next() { n = n + 1; return n; }   # n is an upvalue of next
      return next;
    }

The compiler records, for each function, which outer variables it captures
(`Function.upvalues`). When the VM creates the closure (CLOSURE opcode) it
grabs a reference to the enclosing call's locals storage, so the closure and
the enclosing function share the *same* variable, and it outlives the call.
"""

from __future__ import annotations

from . import ast
from .bytecode import Chunk, Function, Op
from .errors import CompileError

BINARY_OPS = {
    "+": Op.ADD,
    "-": Op.SUB,
    "*": Op.MUL,
    "/": Op.DIV,
    "%": Op.MOD,
    "==": Op.EQ,
    "!=": Op.NE,
    "<": Op.LT,
    "<=": Op.LE,
    ">": Op.GT,
    ">=": Op.GE,
}


class FunctionCompiler:
    def __init__(self, name: str, params: list[str], parent: FunctionCompiler | None, is_script: bool):
        self.fn = Function(name=name, arity=len(params), chunk=Chunk())
        self.parent = parent
        self.is_script = is_script
        # Script top level has no local scope (everything there is global).
        # A function starts with one scope holding its parameters.
        self.scopes: list[dict[str, int]] = [] if is_script else [{}]
        # One entry per enclosing while loop: (start of condition, jumps to patch on break).
        self.loops: list[tuple[int, list[int]]] = []
        for p in params:
            self.declare_local(p, 0, 0)

    # ---- helpers ----

    @property
    def chunk(self) -> Chunk:
        return self.fn.chunk

    def emit(self, op: Op, arg: int = 0, node: ast.Node | None = None) -> int:
        return self.chunk.emit(op, arg, node.line if node else 0)

    def patch(self, at: int, target: int | None = None) -> None:
        op, _ = self.chunk.code[at]
        self.chunk.code[at] = (op, len(self.chunk.code) if target is None else target)

    def declare_local(self, name: str, line: int, col: int) -> int:
        scope = self.scopes[-1]
        if name in scope:
            raise CompileError(f"'{name}' is already declared in this block", line, col)
        slot = self.fn.num_locals
        scope[name] = slot
        self.fn.num_locals += 1
        self.fn.local_names.append(name)
        return slot

    def resolve_local(self, name: str) -> int | None:
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        return None

    def resolve_upvalue(self, name: str) -> int | None:
        """Find `name` in an enclosing function. Returns this function's upvalue index, or None (= global)."""
        if self.parent is None:
            return None
        slot = self.parent.resolve_local(name)
        if slot is not None:
            return self._add_upvalue(True, slot, name)
        outer = self.parent.resolve_upvalue(name)  # captured by the parent from further out
        if outer is not None:
            return self._add_upvalue(False, outer, name)
        return None

    def _add_upvalue(self, is_local: bool, index: int, name: str) -> int:
        entry = (is_local, index)
        if entry in self.fn.upvalues:  # capture each variable once, however often it's used
            return self.fn.upvalues.index(entry)
        self.fn.upvalues.append(entry)
        self.fn.upvalue_names.append(name)
        return len(self.fn.upvalues) - 1

    # ---- statements ----

    def stmt(self, node) -> None:
        method = getattr(self, "stmt_" + type(node).__name__)
        method(node)

    def stmt_ExprStmt(self, node: ast.ExprStmt):
        self.expr(node.expr)
        self.emit(Op.POP, node=node)

    def stmt_Let(self, node: ast.Let):
        self.expr(node.value)  # compile the value first, so `let x = x + 1` reads the outer x
        if not self.scopes:
            self.emit(Op.DEF_GLOBAL, self.chunk.add_constant(node.name), node)
        else:
            slot = self.declare_local(node.name, node.line, node.col)
            self.emit(Op.SET_LOCAL, slot, node)
            self.emit(Op.POP, node=node)

    def stmt_FnDecl(self, node: ast.FnDecl):
        sub = FunctionCompiler(node.name, node.params, parent=self, is_script=False)
        if self.scopes:
            # Declare the name before compiling the body, so a local function can call
            # itself: inside the body its own name resolves to an upvalue of this slot.
            slot = self.declare_local(node.name, node.line, node.col)
        for s in node.body.body:
            sub.stmt(s)
        sub.emit(Op.NIL, node=node)
        sub.emit(Op.RETURN, node=node)
        self.emit(Op.CLOSURE, self.chunk.add_constant(sub.fn), node)
        if self.scopes:
            self.emit(Op.SET_LOCAL, slot, node)
            self.emit(Op.POP, node=node)
        else:
            self.emit(Op.DEF_GLOBAL, self.chunk.add_constant(node.name), node)

    def stmt_Block(self, node: ast.Block):
        self.scopes.append({})
        for s in node.body:
            self.stmt(s)
        self.scopes.pop()

    def stmt_If(self, node: ast.If):
        self.expr(node.cond)
        to_else = self.emit(Op.JUMP_IF_FALSE, node=node)
        self.stmt(node.then)
        if node.otherwise is None:
            self.patch(to_else)
            return
        to_end = self.emit(Op.JUMP, node=node)
        self.patch(to_else)
        self.stmt(node.otherwise)
        self.patch(to_end)

    def stmt_While(self, node: ast.While):
        start = len(self.chunk.code)
        self.expr(node.cond)
        to_end = self.emit(Op.JUMP_IF_FALSE, node=node)
        breaks: list[int] = []
        self.loops.append((start, breaks))
        self.stmt(node.body)
        self.loops.pop()
        self.emit(Op.JUMP, start, node)
        self.patch(to_end)
        for b in breaks:  # every `break` jumps here, just past the loop
            self.patch(b)

    def stmt_Break(self, node: ast.Break):
        if not self.loops:
            raise CompileError("'break' outside a loop", node.line, node.col)
        self.loops[-1][1].append(self.emit(Op.JUMP, node=node))

    def stmt_Continue(self, node: ast.Continue):
        if not self.loops:
            raise CompileError("'continue' outside a loop", node.line, node.col)
        self.emit(Op.JUMP, self.loops[-1][0], node)

    def stmt_Return(self, node: ast.Return):
        if self.is_script:
            raise CompileError("'return' outside a function", node.line, node.col)
        if node.value is None:
            self.emit(Op.NIL, node=node)
        else:
            self.expr(node.value)
        self.emit(Op.RETURN, node=node)

    # ---- expressions ----

    def expr(self, node) -> None:
        method = getattr(self, "expr_" + type(node).__name__)
        method(node)

    def expr_Literal(self, node: ast.Literal):
        v = node.value
        if v is None:
            self.emit(Op.NIL, node=node)
        elif v is True:
            self.emit(Op.TRUE, node=node)
        elif v is False:
            self.emit(Op.FALSE, node=node)
        else:
            self.emit(Op.CONST, self.chunk.add_constant(v), node)

    def expr_Name(self, node: ast.Name):
        slot = self.resolve_local(node.name)
        if slot is not None:
            self.emit(Op.GET_LOCAL, slot, node)
            return
        up = self.resolve_upvalue(node.name)
        if up is not None:
            self.emit(Op.GET_UPVALUE, up, node)
            return
        self.emit(Op.GET_GLOBAL, self.chunk.add_constant(node.name), node)

    def expr_Assign(self, node: ast.Assign):
        self.expr(node.value)
        slot = self.resolve_local(node.name)
        if slot is not None:
            self.emit(Op.SET_LOCAL, slot, node)
        elif (up := self.resolve_upvalue(node.name)) is not None:
            self.emit(Op.SET_UPVALUE, up, node)
        else:
            self.emit(Op.SET_GLOBAL, self.chunk.add_constant(node.name), node)

    def expr_Unary(self, node: ast.Unary):
        self.expr(node.operand)
        self.emit(Op.NEG if node.op == "-" else Op.NOT, node=node)

    def expr_Binary(self, node: ast.Binary):
        self.expr(node.left)
        self.expr(node.right)
        self.emit(BINARY_OPS[node.op], node=node)

    def expr_Logical(self, node: ast.Logical):
        # `a and b`: if a is falsy the answer is a, and b is never evaluated.
        self.expr(node.left)
        jump = self.emit(Op.JUMP_IF_FALSE_KEEP if node.op == "and" else Op.JUMP_IF_TRUE_KEEP, node=node)
        self.expr(node.right)
        self.patch(jump)

    def expr_Call(self, node: ast.Call):
        self.expr(node.callee)
        for a in node.args:
            self.expr(a)
        if len(node.args) > 255:
            raise CompileError("too many arguments (max 255)", node.line, node.col)
        self.emit(Op.CALL, len(node.args), node)

    def expr_ListExpr(self, node: ast.ListExpr):
        for item in node.items:
            self.expr(item)
        self.emit(Op.LIST, len(node.items), node)

    def expr_Index(self, node: ast.Index):
        self.expr(node.target)
        self.expr(node.index)
        self.emit(Op.INDEX_GET, node=node)

    def expr_IndexAssign(self, node: ast.IndexAssign):
        self.expr(node.target)
        self.expr(node.index)
        self.expr(node.value)
        self.emit(Op.INDEX_SET, node=node)


def compile_program(program: ast.Program, name: str = "<script>", echo_last: bool = False) -> Function:
    """echo_last: used by the REPL. If the last statement is an expression, return its
    value instead of discarding it, so typing `1 + 2` shows 3."""
    try:
        return _compile(program, name, echo_last)
    except RecursionError:
        raise CompileError("code is nested too deeply") from None


def _compile(program: ast.Program, name: str, echo_last: bool) -> Function:
    fc = FunctionCompiler(name, [], parent=None, is_script=True)
    body = program.body
    last = body[-1] if body else None
    echoed = None
    if echo_last and isinstance(last, ast.ExprStmt) and not isinstance(last.expr, (ast.Assign, ast.IndexAssign)):
        echoed = last
    for s in body[:-1] if echoed else body:
        fc.stmt(s)
    if echoed:
        fc.expr(echoed.expr)
        fc.emit(Op.RETURN, node=echoed)
    else:
        end_line = last.line if last is not None else 0
        fc.chunk.emit(Op.NIL, 0, end_line)
        fc.chunk.emit(Op.RETURN, 0, end_line)
    return fc.fn
