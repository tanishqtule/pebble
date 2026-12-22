# pebble

**A small programming language implemented from scratch in Python.**

`pebble` makes the path from source code to execution inspectable: lexical analysis, recursive-descent parsing, bytecode compilation and a stack-based virtual machine.

```text
fn fib(n) {
  if n < 2 { return n; }
  return fib(n - 1) + fib(n - 2);
}
print("fib(22) =", fib(22));
```

```text
$ pebble examples/fib.pb
fib(22) = 17711
```

## Language features

- Numbers, strings, booleans, `nil` and lists.
- Arithmetic, comparison and short-circuit boolean operators.
- Variables, nested block scope and shadowing.
- `if` / `else`, `while`, `break` and `continue`.
- First-class functions, nested functions and closures with shared captured variables.
- Built-ins for printing, type inspection, list operations, conversion and timing.
- A REPL, source files, token display, AST display and bytecode disassembly.
- Source locations and stack traces for syntax and runtime errors.

## Inspect each compiler stage

```bash
pebble --tokens -c 'print(1 + 2 * 3);'
pebble --ast    -c 'print(1 + 2 * 3);'
pebble --dis    -c 'print(1 + 2 * 3);'
pebble          -c 'print(1 + 2 * 3);'
```

Each command exposes a different representation of the same program, making precedence, variable resolution and instruction generation easier to study.

## Install and run

Requires Python 3.10 or newer. The interpreter has no runtime dependencies.

```bash
git clone https://github.com/tanishqtule/pebble.git
cd pebble
python -m pip install -e .
pebble examples/fib.pb
```

Start the REPL by running `pebble` without a file argument. Add `--tokens`, `--ast` or `--dis` to inspect a program before execution.

## Compiler and VM architecture

| Stage | Implementation | Responsibility |
|---|---|---|
| Lexer | `lexer.py` | Converts characters into tokens and tracks source positions |
| Parser | `parser.py` | Builds an AST using recursive-descent grammar rules |
| Compiler | `compiler.py` | Emits bytecode and resolves local slots |
| Bytecode | `bytecode.py` | Defines instructions and disassembly support |
| Virtual machine | `vm.py` | Executes instructions with a value stack and call frames |
| Runtime errors | `errors.py` | Reports source-aware syntax and execution errors |

A key design choice is resolving local variables to numeric slots at compile time; global names remain dynamically looked up. Closures retain references to captured local slots so mutations are shared across nested functions.

## Tests

```bash
python -m pip install -e ".[dev]"
pytest
```

The suite covers the front end, runtime, closures and error reporting. It also compares generated arithmetic and comparison expressions against Python to exercise parser precedence and VM evaluation.

## Scope and limitations

This is a learning-oriented language implementation, not a general-purpose production runtime. It does not include classes, dictionaries, modules or `for` loops. Execution is slower than native code, and the VM includes a call-depth limit and an optional instruction-step limit for runaway programs.

## Learning notes

[`docs/LEARNING.md`](docs/LEARNING.md) gives a suggested reading sequence and concepts to explain while exploring the implementation. The design is informed by the interpreter/compiler teaching approach in *Crafting Interpreters* by Robert Nystrom.

## Development transparency

AI-assisted code generation was used during parts of development. The repository includes tests and learning notes intended to support line-by-line review and understanding of the implementation.

## License

MIT. See [`LICENSE`](LICENSE).
