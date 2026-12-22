"""Error types that know where in the source they happened."""

from __future__ import annotations


class PebbleError(Exception):
    kind = "Error"
    trace: list[str]  # call stack, innermost first; filled in for runtime errors

    def __init__(self, message: str, line: int = 0, col: int = 0):
        super().__init__(message)
        self.message = message
        self.line = line
        self.col = col
        self.trace = []

    def render(self, source: str | None = None, filename: str = "<input>") -> str:
        """Format like a compiler: file:line:col, the source line, and a caret under the problem."""
        where = f"{filename}:{self.line}:{self.col}" if self.col else f"{filename}:{self.line}"
        head = f"{where}: {self.kind}: {self.message}" if self.line else f"{self.kind}: {self.message}"
        trace = self.trace
        tail = ("\n" + "\n".join(trace)) if trace and len(trace) > 1 else ""
        lines = source.splitlines() if source else []
        if not self.line or not 1 <= self.line <= len(lines):
            return head + tail
        text = lines[self.line - 1]
        if not self.col:  # runtime errors know the line, not the column
            return f"{head}\n    {text.strip()}{tail}"
        caret = " " * (self.col - 1) + "^"
        return f"{head}\n    {text}\n    {caret}{tail}"


class LexError(PebbleError):
    kind = "SyntaxError"


class ParseError(PebbleError):
    kind = "SyntaxError"


class CompileError(PebbleError):
    kind = "CompileError"


class PebbleRuntimeError(PebbleError):
    kind = "RuntimeError"
