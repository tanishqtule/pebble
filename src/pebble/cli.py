"""Command line: run a file, start a REPL, or show the stages of compilation.

pebble program.pb           run a file
pebble                      interactive REPL
pebble -c 'print(1 + 2);'   run a string
pebble --tokens file.pb     show the lexer's output
pebble --ast file.pb        show the syntax tree
pebble --dis file.pb        show the bytecode
"""

from __future__ import annotations

import argparse
import sys

from . import __version__
from .ast import dump
from .bytecode import disassemble
from .compiler import compile_program
from .errors import PebbleError
from .lexer import tokenize
from .parser import parse
from .vm import VM, show

OPENERS, CLOSERS = "([{", ")]}"


def _needs_more(source: str) -> bool:
    """True while brackets are unbalanced, so the REPL can read another line."""
    try:
        tokens = tokenize(source)
    except PebbleError:
        return False  # let the real error surface when the line is run
    depth = 0
    for t in tokens:
        if t.kind in OPENERS:
            depth += 1
        elif t.kind in CLOSERS:
            depth -= 1
    return depth > 0


def repl(stdin=sys.stdin, stdout=sys.stdout) -> int:
    vm = VM(out=stdout.write)
    stdout.write(f"pebble {__version__}. Type an expression or statement; Ctrl-D to quit.\n")
    buffer = ""
    while True:
        stdout.write("... " if buffer else ">>> ")
        stdout.flush()
        line = stdin.readline()
        if not line:
            stdout.write("\n")
            return 0
        buffer += line
        if _needs_more(buffer):
            continue
        source, buffer = buffer.strip(), ""
        if not source:
            continue
        # Let people type `1 + 2` without a semicolon.
        if not source.endswith((";", "}")):
            source += ";"
        try:
            result = vm.run(compile_program(parse(source), echo_last=True))
            if result is not None:
                stdout.write(show(result, nested=True) + "\n")
        except PebbleError as e:
            stdout.write(e.render(source, "<repl>") + "\n")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="pebble", description="Run pebble programs.")
    p.add_argument("file", nargs="?", help="source file (omit for a REPL)")
    p.add_argument("-c", dest="code", help="run this code instead of a file")
    stage = p.add_mutually_exclusive_group()
    stage.add_argument("--tokens", action="store_true", help="print tokens and stop")
    stage.add_argument("--ast", action="store_true", help="print the syntax tree and stop")
    stage.add_argument("--dis", action="store_true", help="print bytecode and stop")
    p.add_argument(
        "--max-steps", type=int, metavar="N", help="stop after N instructions (guards against infinite loops)"
    )
    p.add_argument("--version", action="version", version=f"pebble {__version__}")
    args = p.parse_args(argv)

    if args.code is not None:
        source, name = args.code, "<string>"
    elif args.file:
        try:
            with open(args.file, encoding="utf-8") as f:
                source = f.read()
        except OSError as e:
            print(f"pebble: can't open {args.file}: {e.strerror}", file=sys.stderr)
            return 2
        name = args.file
    else:
        return repl()

    try:
        if args.tokens:
            for t in tokenize(source):
                print(f"{t.line:>4}:{t.col:<4} {t.kind:<8} {t.text}")
            return 0
        tree = parse(source)
        if args.ast:
            print(dump(tree))
            return 0
        script = compile_program(tree, "<script>")
        if args.dis:
            print(disassemble(script))
            return 0
        VM(max_steps=args.max_steps).run(script)
        return 0
    except PebbleError as e:
        print(e.render(source, name), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
