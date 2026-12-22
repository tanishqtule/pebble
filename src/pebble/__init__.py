"""pebble: a small programming language with a bytecode compiler and a stack-based VM."""

from .compiler import compile_program
from .parser import parse
from .vm import VM

__version__ = "0.2.0"


def run(source: str, out=None, max_steps=None, name: str = "<script>"):
    """Parse, compile and run source code. Returns the VM so callers can inspect globals."""
    vm = VM(out=out, max_steps=max_steps)
    vm.run(compile_program(parse(source), name))
    return vm


__all__ = ["VM", "__version__", "compile_program", "parse", "run"]
