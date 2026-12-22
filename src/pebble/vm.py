"""The virtual machine: runs bytecode.

State:
    stack   one shared value stack for the whole program
    frames  one CallFrame per active function call (its own ip and locals)
    globals dict of top-level names

The main loop fetches (op, arg) at the current frame's ip, advances ip, and
does what the opcode says. Truthiness: only `false` and `nil` are falsy.
Every other value, including 0 and "", is truthy (same rule as Lua and Ruby).

Closures: every call gets a fresh Python list for its local variables. A
closure created during that call keeps references (Upvalue objects) into that
list, so it can read and write those variables even after the call returns.
Python's garbage collector keeps the list alive for as long as any closure
needs it; that is the main reason this VM can be so much simpler than a C one,
which has to copy captured variables off the stack when a function returns.
"""

from __future__ import annotations

import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from .bytecode import Function, Op
from .errors import PebbleRuntimeError

MAX_FRAMES = 2000
MAX_LENGTH = 10_000_000  # longest string or list `+` may build, so a doubling loop fails fast


@dataclass
class Builtin:
    name: str
    arity: int | None  # None = any number of arguments
    fn: Callable

    def __repr__(self) -> str:
        return f"<builtin {self.name}>"


@dataclass(eq=False)
class Upvalue:
    """A reference to one variable: slot `index` of some call's locals list."""

    cells: list
    index: int

    def get(self):
        return self.cells[self.index]

    def set(self, value) -> None:
        self.cells[self.index] = value


@dataclass(eq=False)
class Closure:
    """A function value: compiled code plus the variables it captured."""

    fn: Function
    upvalues: list[Upvalue] = field(default_factory=list)

    @property
    def name(self) -> str:
        return self.fn.name

    def __repr__(self) -> str:
        return f"<fn {self.fn.name}>"


@dataclass
class CallFrame:
    closure: Closure
    ip: int
    locals: list

    @property
    def function(self) -> Function:
        return self.closure.fn


def type_name(v) -> str:
    if v is None:
        return "nil"
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, (int, float)):
        return "number"
    if isinstance(v, str):
        return "string"
    if isinstance(v, list):
        return "list"
    if isinstance(v, (Closure, Function, Builtin)):
        return "function"
    return type(v).__name__


def is_number(v) -> bool:
    # bool is a subclass of int in Python; pebble keeps them separate.
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def truthy(v) -> bool:
    return v is not None and v is not False


def equal(a, b) -> bool:
    if type_name(a) != type_name(b):
        return False  # so 1 == true is false, unlike Python
    try:
        return a == b
    except RecursionError:  # two lists that contain themselves
        raise PebbleRuntimeError("can't compare lists that contain themselves") from None


def show(v, nested: bool = False, _seen: frozenset = frozenset()) -> str:
    """How print() displays a value. Strings are quoted only inside lists.
    A list that contains itself prints as [...] instead of recursing forever."""
    if v is None:
        return "nil"
    if v is True:
        return "true"
    if v is False:
        return "false"
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() and abs(v) < 1e16 else repr(v)
    if isinstance(v, str):
        return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"' if nested else v
    if isinstance(v, list):
        if id(v) in _seen:
            return "[...]"
        inner = _seen | {id(v)}
        return "[" + ", ".join(show(x, True, inner) for x in v) + "]"
    return repr(v)


class VM:
    def __init__(self, out=None, max_steps: int | None = None):
        self.out = out or sys.stdout.write
        self.max_steps = max_steps  # safety valve for tests and the playground
        self.globals: dict[str, object] = {}
        self.frames: list[CallFrame] = []
        self.stack: list = []
        self._install_builtins()

    # ---- builtins ----

    def _install_builtins(self):
        def b_print(*args):
            self.out(" ".join(show(a) for a in args) + "\n")

        def b_len(x):
            if isinstance(x, (str, list)):
                return len(x)
            raise PebbleRuntimeError(f"len() needs a string or list, got {type_name(x)}")

        def b_push(lst, value):
            if not isinstance(lst, list):
                raise PebbleRuntimeError(f"push() needs a list, got {type_name(lst)}")
            lst.append(value)
            return lst

        def b_pop(lst):
            if not isinstance(lst, list):
                raise PebbleRuntimeError(f"pop() needs a list, got {type_name(lst)}")
            if not lst:
                raise PebbleRuntimeError("pop() from an empty list")
            return lst.pop()

        def b_floor(x):
            if not is_number(x):
                raise PebbleRuntimeError(f"floor() needs a number, got {type_name(x)}")
            return int(x // 1)

        for b in (
            Builtin("print", None, b_print),
            Builtin("len", 1, b_len),
            Builtin("str", 1, lambda x: show(x)),
            Builtin("type", 1, type_name),
            Builtin("push", 2, b_push),
            Builtin("pop", 1, b_pop),
            Builtin("floor", 1, b_floor),
            Builtin("clock", 0, time.perf_counter),
        ):
            self.globals[b.name] = b

    # ---- errors ----

    def error(self, message: str) -> PebbleRuntimeError:
        frame = self.frames[-1]
        line = frame.function.chunk.lines[frame.ip - 1]
        err = PebbleRuntimeError(message, line, 0)
        # A short traceback, innermost call first, like Python's but upside down.
        trace = []
        for f in reversed(self.frames):
            ln = f.function.chunk.lines[max(f.ip - 1, 0)]
            trace.append(f"  in {f.function.name} at line {ln}")
        err.trace.extend(trace)
        return err

    # ---- arithmetic ----

    def check_length(self, a, b) -> None:
        if len(a) + len(b) > MAX_LENGTH:
            raise self.error(f"result would be longer than {MAX_LENGTH:,} items")

    def arith(self, op: Op, a, b):
        if op == Op.ADD:
            if is_number(a) and is_number(b):
                return a + b
            if isinstance(a, str) and isinstance(b, str):
                self.check_length(a, b)
                return a + b
            if isinstance(a, list) and isinstance(b, list):
                self.check_length(a, b)
                return a + b
            raise self.error(
                f"can't add {type_name(a)} and {type_name(b)}"
                + (". Use str() to convert first" if isinstance(a, str) or isinstance(b, str) else "")
            )
        if not (is_number(a) and is_number(b)):
            raise self.error(f"'{op.name.lower()}' needs two numbers, got {type_name(a)} and {type_name(b)}")
        if op == Op.SUB:
            return a - b
        if op == Op.MUL:
            return a * b
        if op in (Op.DIV, Op.MOD) and b == 0:
            raise self.error("division by zero")
        if op == Op.DIV:
            q = a / b
            return int(q) if isinstance(a, int) and isinstance(b, int) and a % b == 0 else q
        return a % b

    def compare(self, op: Op, a, b) -> bool:
        if not ((is_number(a) and is_number(b)) or (isinstance(a, str) and isinstance(b, str))):
            raise self.error(f"can't compare {type_name(a)} with {type_name(b)}")
        if op == Op.LT:
            return a < b
        if op == Op.LE:
            return a <= b
        if op == Op.GT:
            return a > b
        return a >= b

    # ---- calls ----

    def call(self, callee, argc: int):
        args_start = len(self.stack) - argc
        if isinstance(callee, Closure):
            fn = callee.fn
            if argc != fn.arity:
                s = "s" if fn.arity != 1 else ""
                raise self.error(f"{fn.name}() takes {fn.arity} argument{s}, got {argc}")
            if len(self.frames) >= MAX_FRAMES:
                raise self.error(f"stack overflow: more than {MAX_FRAMES} nested calls (infinite recursion?)")
            local_vars = self.stack[args_start:] + [None] * (fn.num_locals - argc)
            del self.stack[args_start - 1 :]  # remove args and the callee itself
            self.frames.append(CallFrame(callee, 0, local_vars))
            return
        if isinstance(callee, Builtin):
            if callee.arity is not None and argc != callee.arity:
                raise self.error(f"{callee.name}() takes {callee.arity} argument(s), got {argc}")
            args = self.stack[args_start:]
            del self.stack[args_start - 1 :]
            try:
                result = callee.fn(*args)
            except PebbleRuntimeError as e:
                raise self.error(e.message) from None
            self.stack.append(result)
            return
        raise self.error(f"can't call a {type_name(callee)}")

    # ---- main loop ----

    def run(self, script: Function):
        self.stack = []
        self.frames = [CallFrame(Closure(script), 0, [None] * script.num_locals)]
        steps = 0
        stack = self.stack
        push, pop = stack.append, stack.pop

        while True:
            frame = self.frames[-1]
            code = frame.function.chunk.code
            consts = frame.function.chunk.constants
            op, arg = code[frame.ip]
            frame.ip += 1

            if self.max_steps is not None:
                steps += 1
                if steps > self.max_steps:
                    raise self.error(f"stopped after {self.max_steps} steps (infinite loop?)")

            if op == Op.CONST:
                push(consts[arg])
            elif op == Op.NIL:
                push(None)
            elif op == Op.TRUE:
                push(True)
            elif op == Op.FALSE:
                push(False)
            elif op == Op.POP:
                pop()

            elif op == Op.GET_LOCAL:
                push(frame.locals[arg])
            elif op == Op.SET_LOCAL:
                frame.locals[arg] = stack[-1]
            elif op == Op.GET_GLOBAL:
                name = consts[arg]
                if name not in self.globals:
                    raise self.error(f"undefined variable '{name}'")
                push(self.globals[name])
            elif op == Op.SET_GLOBAL:
                name = consts[arg]
                if name not in self.globals:
                    raise self.error(f"undefined variable '{name}'. Declare it with 'let' first")
                self.globals[name] = stack[-1]
            elif op == Op.DEF_GLOBAL:
                self.globals[consts[arg]] = pop()
            elif op == Op.GET_UPVALUE:
                push(frame.closure.upvalues[arg].get())
            elif op == Op.SET_UPVALUE:
                frame.closure.upvalues[arg].set(stack[-1])

            elif Op.ADD <= op <= Op.MOD:
                b = pop()
                a = pop()
                push(self.arith(op, a, b))
            elif op == Op.NEG:
                v = pop()
                if not is_number(v):
                    raise self.error(f"can't negate a {type_name(v)}")
                push(-v)
            elif op == Op.NOT:
                push(not truthy(pop()))
            elif op == Op.EQ:
                b = pop()
                push(equal(pop(), b))
            elif op == Op.NE:
                b = pop()
                push(not equal(pop(), b))
            elif Op.LT <= op <= Op.GE:
                b = pop()
                push(self.compare(op, pop(), b))

            elif op == Op.JUMP:
                frame.ip = arg
            elif op == Op.JUMP_IF_FALSE:
                if not truthy(pop()):
                    frame.ip = arg
            elif op == Op.JUMP_IF_FALSE_KEEP:
                if truthy(stack[-1]):
                    pop()
                else:
                    frame.ip = arg
            elif op == Op.JUMP_IF_TRUE_KEEP:
                if truthy(stack[-1]):
                    frame.ip = arg
                else:
                    pop()

            elif op == Op.CLOSURE:
                fn = consts[arg]
                captured = [
                    Upvalue(frame.locals, i) if is_local else frame.closure.upvalues[i] for is_local, i in fn.upvalues
                ]
                push(Closure(fn, captured))
            elif op == Op.CALL:
                self.call(stack[-1 - arg], arg)
            elif op == Op.RETURN:
                result = pop()
                self.frames.pop()
                if not self.frames:
                    return result
                push(result)

            elif op == Op.LIST:
                items = stack[len(stack) - arg :] if arg else []
                del stack[len(stack) - arg :]
                push(items)
            elif op == Op.INDEX_GET:
                index = pop()
                target = pop()
                container, i = self._index(target, index)
                push(container[i])
            elif op == Op.INDEX_SET:
                value = pop()
                index = pop()
                target = pop()
                if not isinstance(target, list):
                    raise self.error(f"can only assign into a list, not a {type_name(target)}")
                container, i = self._index(target, index)
                container[i] = value
                push(value)
            else:  # pragma: no cover - the compiler never emits unknown opcodes
                raise self.error(f"unknown opcode {op}")

    def _index(self, target, index):
        if not isinstance(target, (list, str)):
            raise self.error(f"can't index a {type_name(target)}")
        if not is_number(index) or int(index) != index:
            raise self.error(f"index must be a whole number, got {show(index, True)}")
        i = int(index)
        if not -len(target) <= i < len(target):
            raise self.error(f"index {i} out of range for {type_name(target)} of length {len(target)}")
        return target, i
