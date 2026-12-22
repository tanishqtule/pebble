# Learning notes: pebble

Tick a box only when you can explain it out loud without looking.

## Read in this order

1. `lexer.py`: run `pebble --tokens -c 'let x = 1 <= 2;'` and match each token to a line of code.
2. `parser.py`: read the grammar in the docstring first. Then trace `1 + 2 * 3` through `term → factor → unary → call → primary` on paper.
3. `ast.py`: the node types, plus `pebble --ast`.
4. `bytecode.py`: the instruction set.
5. `compiler.py`: start with `expr_Binary`, then `stmt_If` (jump patching), then `stmt_Let` / `expr_Name` (globals vs locals).
6. `vm.py`: the `run()` loop, then `call()`.
7. `tests/test_vm.py`: especially the two randomised tests.

## Concepts to be able to explain

- [ ] Token vs syntax tree vs bytecode: why three representations?
- [ ] Context-free grammar; how precedence and associativity come from the grammar rules
- [ ] Recursive descent parsing; why `assignment` calls itself (right-associative)
- [ ] Stack machine: evaluate `(1 + 2) * 3` by hand with a stack
- [ ] Jump patching: emitting a jump before you know where it goes
- [ ] Why locals can be numbered at compile time but globals can't
- [ ] Call frames: what's in one, and why recursion needs them
- [ ] Short-circuit evaluation and how it compiles
- [ ] Closures: what they are, and how pebble implements them (upvalues pointing into a call's locals list)
- [ ] Why `(True, slot)` vs `(False, i)` in `Function.upvalues`: capturing a parent's local vs a parent's upvalue
- [ ] Why closures made in a loop all see the final value of the loop variable
- [ ] How `break` uses jump patching (a list of jumps fixed once the loop end is known)
- [ ] Interpreter vs compiler vs bytecode VM (Python itself is the last kind)
- [ ] Why `1 == True` is `True` in Python but `false` in pebble (`bool` subclasses `int`)
- [ ] Security: the limits and checks listed in SECURITY.md, and how each one is tested

## Questions an interviewer could ask

- "Walk me through what happens when pebble runs `print(1 + 2);`."
- "How would you add a `for` loop? Which stages change?"
- "How do your closures work, and why didn't you need to 'close' upvalues like Lua does?" (Python's GC keeps the locals list alive)
- "Why is your VM slower than CPython, when both are bytecode VMs?"
- "How do you know the parser handles precedence correctly?" (the randomised tests)

## Try this

- [ ] Add a `for x in list { }` loop (hint: compile it to the same jumps as `while`)
- [ ] Add a `%` for strings, or a `range(n)` builtin
- [ ] Compare `pebble --dis` with `python -m dis` on the same small function

## My notes

_(write here as you go)_
