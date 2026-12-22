"""Syntax tree node types. Every node remembers its line and column for error messages."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Node:
    line: int = field(default=0, kw_only=True, compare=False)
    col: int = field(default=0, kw_only=True, compare=False)


# ---- expressions ----


@dataclass
class Literal(Node):
    value: object


@dataclass
class Name(Node):
    name: str


@dataclass
class Unary(Node):
    op: str  # "-" or "not"
    operand: Node


@dataclass
class Binary(Node):
    op: str
    left: Node
    right: Node


@dataclass
class Logical(Node):
    op: str  # "and" / "or": short-circuit, so compiled differently from Binary
    left: Node
    right: Node


@dataclass
class Call(Node):
    callee: Node
    args: list[Node]


@dataclass
class ListExpr(Node):
    items: list[Node]


@dataclass
class Index(Node):
    target: Node
    index: Node


@dataclass
class Assign(Node):
    name: str
    value: Node


@dataclass
class IndexAssign(Node):
    target: Node
    index: Node
    value: Node


# ---- statements ----


@dataclass
class ExprStmt(Node):
    expr: Node


@dataclass
class Let(Node):
    name: str
    value: Node


@dataclass
class Block(Node):
    body: list[Node]


@dataclass
class If(Node):
    cond: Node
    then: Block
    otherwise: Node | None  # Block, another If (for "else if"), or None


@dataclass
class While(Node):
    cond: Node
    body: Block


@dataclass
class Break(Node):
    pass


@dataclass
class Continue(Node):
    pass


@dataclass
class FnDecl(Node):
    name: str
    params: list[str]
    body: Block


@dataclass
class Return(Node):
    value: Node | None


@dataclass
class Program(Node):
    body: list[Node]


def dump(node, indent: int = 0) -> str:
    """Readable tree printout, used by `pebble --ast`."""
    pad = "  " * indent
    if isinstance(node, list):
        return "\n".join(dump(n, indent) for n in node)
    if not isinstance(node, Node):
        return pad + repr(node)
    fields = {k: v for k, v in vars(node).items() if k not in ("line", "col")}
    simple = {
        k: v
        for k, v in fields.items()
        if not isinstance(v, (Node, list)) or (isinstance(v, list) and all(isinstance(x, str) for x in v))
    }
    nested = {k: v for k, v in fields.items() if k not in simple}
    head = pad + type(node).__name__
    if simple:
        head += " " + " ".join(f"{k}={v!r}" for k, v in simple.items())
    lines = [head]
    for k, v in nested.items():
        if v is None:
            continue
        lines.append(f"{pad}  {k}:")
        lines.append(dump(v, indent + 2))
    return "\n".join(lines)
