"""Bytecode: the instruction set of the pebble virtual machine, plus a disassembler.

The VM is a stack machine. Most instructions pop their inputs off a value
stack and push their result:

    1 + 2 * 3   compiles to   CONST 1, CONST 2, CONST 3, MUL, ADD

Each instruction is an (opcode, argument) pair. The argument is an index into
the constants table, a local slot number, a jump target, or an argument count,
depending on the opcode. Instructions that need no argument use 0.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum


class Op(IntEnum):
    CONST = 0  # push constants[arg]
    NIL = 1
    TRUE = 2
    FALSE = 3
    POP = 4

    GET_LOCAL = 10  # push locals[arg]
    SET_LOCAL = 11  # locals[arg] = top of stack (value stays on stack)
    GET_GLOBAL = 12  # push globals[constants[arg]]
    SET_GLOBAL = 13  # assign to an existing global
    DEF_GLOBAL = 14  # create a global (from `let` or `fn` at top level), pops value
    GET_UPVALUE = 15  # push the value of captured variable number arg
    SET_UPVALUE = 16  # assign to captured variable number arg (value stays on stack)

    ADD = 20
    SUB = 21
    MUL = 22
    DIV = 23
    MOD = 24
    NEG = 25
    NOT = 26
    EQ = 27
    NE = 28
    LT = 29
    LE = 30
    GT = 31
    GE = 32

    JUMP = 40  # ip = arg
    JUMP_IF_FALSE = 41  # pop; if falsy, ip = arg
    JUMP_IF_FALSE_KEEP = 42  # for `and`: if top is falsy jump and keep it, else pop it
    JUMP_IF_TRUE_KEEP = 43  # for `or`

    CALL = 50  # arg = number of arguments; callee sits below them on the stack
    RETURN = 51
    CLOSURE = 52  # push a new closure for the function constants[arg], capturing its upvalues

    LIST = 60  # pop arg items, push a list of them
    INDEX_GET = 61  # pop index, pop target, push target[index]
    INDEX_SET = 62  # pop value, index, target; target[index] = value; push value


# Opcodes whose argument refers to the constants table (shown in disassembly).
USES_CONSTANT = {Op.CONST, Op.GET_GLOBAL, Op.SET_GLOBAL, Op.DEF_GLOBAL, Op.CLOSURE}


@dataclass
class Chunk:
    code: list[tuple[Op, int]] = field(default_factory=list)
    lines: list[int] = field(default_factory=list)  # source line for each instruction
    constants: list = field(default_factory=list)

    def emit(self, op: Op, arg: int = 0, line: int = 0) -> int:
        self.code.append((op, arg))
        self.lines.append(line)
        return len(self.code) - 1

    def add_constant(self, value) -> int:
        # Reuse identical constants (but keep 1, 1.0 and True apart: they compare equal in Python).
        for i, c in enumerate(self.constants):
            if type(c) is type(value) and c == value:
                return i
        self.constants.append(value)
        return len(self.constants) - 1


@dataclass
class Function:
    """Compiled code for one function. Shared by every closure made from it."""

    name: str
    arity: int
    chunk: Chunk
    num_locals: int = 0
    local_names: list[str] = field(default_factory=list)
    # One entry per variable this function captures from an enclosing function:
    # (True, slot)  -> the enclosing function's local variable in that slot
    # (False, i)    -> the enclosing function's own upvalue number i (a capture of a capture)
    upvalues: list[tuple[bool, int]] = field(default_factory=list)
    upvalue_names: list[str] = field(default_factory=list)

    def __repr__(self) -> str:
        return f"<fn {self.name}>"


def disassemble(fn: Function) -> str:
    """Human-readable listing of a function and every function nested in its constants."""
    out = [f"== {fn.name} (params: {fn.arity}, locals: {fn.num_locals}) =="]
    prev_line = None
    for i, (op, arg) in enumerate(fn.chunk.code):
        line = fn.chunk.lines[i]
        line_col = "   |" if line == prev_line else f"{line:4d}"
        prev_line = line
        note = ""
        if op == Op.CLOSURE:
            inner = fn.chunk.constants[arg]
            caps = ", ".join(
                f"{'local' if is_local else 'upvalue'} {i} ({name})"
                for (is_local, i), name in zip(inner.upvalues, inner.upvalue_names, strict=True)
            )
            note = repr(inner) + (f"  captures: {caps}" if caps else "")
        elif op in USES_CONSTANT:
            note = repr(fn.chunk.constants[arg])
        elif op in (Op.GET_LOCAL, Op.SET_LOCAL) and arg < len(fn.local_names):
            note = fn.local_names[arg]
        elif op in (Op.GET_UPVALUE, Op.SET_UPVALUE) and arg < len(fn.upvalue_names):
            note = fn.upvalue_names[arg]
        elif op in (Op.JUMP, Op.JUMP_IF_FALSE, Op.JUMP_IF_FALSE_KEEP, Op.JUMP_IF_TRUE_KEEP):
            note = f"-> {arg:04d}"
        has_arg = op in USES_CONSTANT or op in (
            Op.GET_LOCAL,
            Op.SET_LOCAL,
            Op.GET_UPVALUE,
            Op.SET_UPVALUE,
            Op.JUMP,
            Op.JUMP_IF_FALSE,
            Op.JUMP_IF_FALSE_KEEP,
            Op.JUMP_IF_TRUE_KEEP,
            Op.CALL,
            Op.LIST,
        )
        arg_text = f"{arg:4d}" if has_arg else "    "
        out.append(f"{i:04d} {line_col}  {op.name:<18} {arg_text}  {note}".rstrip())
    for c in fn.chunk.constants:
        if isinstance(c, Function):
            out.append("")
            out.append(disassemble(c))
    return "\n".join(out)
