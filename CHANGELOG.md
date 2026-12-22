# Changelog

## 0.2.0 (2026-11-03)
- Closures: nested functions capture variables from enclosing functions (upvalues), including captures of captures. New opcodes CLOSURE, GET_UPVALUE, SET_UPVALUE.
- `break` and `continue`.
- `--dis` shows what each closure captures.
- Lint (ruff), type checks (mypy) and a 90% coverage floor in CI.

## 0.1.0 (2026-11-02)
- First version: lexer, recursive-descent parser, bytecode compiler, stack VM, REPL, disassembler.
