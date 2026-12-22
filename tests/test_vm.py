"""Run real pebble programs and check their output."""

import io
import random
from pathlib import Path

import pytest

import pebble
from pebble.cli import main, repl
from pebble.errors import PebbleError, PebbleRuntimeError

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def out(src, **kw):
    buf = []
    pebble.run(src, out=buf.append, **kw)
    return "".join(buf)


# ---- values and operators ---------------------------------------------------


@pytest.mark.parametrize(
    "expr,expected",
    [
        ("1 + 2 * 3", "7"),
        ("(1 + 2) * 3", "9"),
        ("7 / 2", "3.5"),
        ("8 / 2", "4"),  # exact division stays a whole number
        ("7 % 3", "1"),
        ("-7 % 3", "2"),  # Python-style modulo (sign of the divisor)
        ("0.1 + 0.2", "0.30000000000000004"),
        ('"ab" + "cd"', "ab" + "cd"),
        ("[1] + [2, 3]", "[1, 2, 3]"),
        ("1 < 2", "true"),
        ('"apple" < "banana"', "true"),
        ("1 == 1.0", "true"),
        ("1 == true", "false"),  # different types are never equal
        ("nil == false", "false"),
        ("[1, 2] == [1, 2]", "true"),
        ("not nil", "true"),
        ("not 0", "false"),  # 0 is truthy in pebble
        ('nil or "default"', "default"),
        ("false and crash()", "false"),  # short circuit: crash() is never called
        ("true or crash()", "true"),
        ("type([])", "list"),
        ('len("héllo")', "5"),
        ('str(3) + "!"', "3!"),
        ('"abc"[1]', "b"),
        ("[10, 20, 30][-1]", "30"),
    ],
)
def test_expressions(expr, expected):
    assert out(f"print({expr});") == expected + "\n"


def test_print_formats_nested_strings_with_quotes():
    assert out('print("x", ["x", nil, true, 2.5]);') == 'x ["x", nil, true, 2.5]\n'


# ---- control flow, scope, functions --------------------------------------------


def test_while_and_if_else_chain():
    src = """
    let i = 0; let s = "";
    while i < 6 {
      if i % 3 == 0 { s = s + "a"; } else if i % 3 == 1 { s = s + "b"; } else { s = s + "c"; }
      i = i + 1;
    }
    print(s);
    """
    assert out(src) == "abcabc\n"


def test_block_scope_shadows_and_restores():
    src = """
    let x = "global";
    { let x = "inner"; print(x); }
    print(x);
    """
    assert out(src) == "inner\nglobal\n"


def test_recursion():
    assert (
        out("fn fact(n) { if n <= 1 { return 1; } return n * fact(n - 1); } print(fact(20));")
        == "2432902008176640000\n"
    )


def test_mutual_recursion_through_globals():
    src = """
    fn is_even(n) { if n == 0 { return true; } return is_odd(n - 1); }
    fn is_odd(n) { if n == 0 { return false; } return is_even(n - 1); }
    print(is_even(10), is_odd(7));
    """
    assert out(src) == "true true\n"


def test_functions_are_values():
    src = """
    fn twice(f, x) { return f(f(x)); }
    fn inc(n) { return n + 1; }
    print(twice(inc, 5));
    let g = inc;
    print(g(1), type(g));
    """
    assert out(src) == "7\n2 function\n"


def test_function_without_return_gives_nil():
    assert out("fn f() { } print(f());") == "nil\n"


def test_lists_are_shared_references():
    src = "let a = [1]; let b = a; push(b, 2); a[0] = 9; print(a, b);"
    assert out(src) == "[9, 2] [9, 2]\n"


def test_assignment_is_an_expression():
    assert out("let a = 0; let b = 0; a = b = 3; print(a, b);") == "3 3\n"


# ---- runtime errors -----------------------------------------------------------


@pytest.mark.parametrize(
    "src,msg",
    [
        ("print(1 / 0);", "division by zero"),
        ('print(1 + "a");', "can't add number and string"),
        ("print(-nil);", "can't negate"),
        ("print(undefined_thing);", "undefined variable"),
        ("x = 1;", "Declare it with 'let'"),
        ("print([1][5]);", "out of range"),
        ("print([1][0.5]);", "whole number"),
        ("fn f(a) { } f();", r"takes 1 argument, got 0"),
        ("let n = 3; n();", "can't call a number"),
        ('print(1 < "2");', "can't compare"),
        ("pop([]);", "empty list"),
        ('"abc"[0] = "z";', "only assign into a list"),
    ],
)
def test_runtime_errors(src, msg):
    with pytest.raises(PebbleRuntimeError, match=msg):
        out(src)


def test_runtime_error_reports_line_and_traceback():
    src = "fn bad() {\n  return 1 / 0;\n}\nfn outer() { return bad(); }\nouter();\n"
    with pytest.raises(PebbleRuntimeError) as info:
        out(src)
    err = info.value
    assert err.line == 2
    assert err.trace == ["  in bad at line 2", "  in outer at line 4", "  in <script> at line 5"]


def test_infinite_recursion_is_caught():
    with pytest.raises(PebbleRuntimeError, match="stack overflow"):
        out("fn f(n) { return f(n + 1); } f(0);")


def test_step_limit_stops_infinite_loops():
    with pytest.raises(PebbleRuntimeError, match="infinite loop"):
        out("while true { }", max_steps=10_000)


# ---- the compiler must agree with Python on arithmetic ----------------------------


def random_expr(rng, depth=0):
    if depth > 3 or rng.random() < 0.3:
        return str(rng.randint(0, 20))
    op = rng.choice(["+", "-", "*"])
    return f"({random_expr(rng, depth + 1)} {op} {random_expr(rng, depth + 1)})"


def test_random_arithmetic_matches_python():
    rng = random.Random(1234)
    for _ in range(300):
        e = random_expr(rng)
        assert out(f"print({e});") == f"{eval(e)}\n", e


def test_random_comparisons_match_python():
    rng = random.Random(99)
    for _ in range(200):
        a, b = random_expr(rng), random_expr(rng)
        op = rng.choice(["<", "<=", ">", ">=", "==", "!="])
        expected = "true" if eval(f"{a} {op} {b}") else "false"
        assert out(f"print({a} {op} {b});") == expected + "\n"


# ---- examples & CLI -----------------------------------------------------------


def run_file(name, capsys):
    code = main([str(EXAMPLES / name)])
    return code, capsys.readouterr()


def test_example_primes(capsys):
    code, cap = run_file("primes.pb", capsys)
    assert code == 0 and cap.out.startswith("25 primes below 100:")


def test_example_sort(capsys):
    _, cap = run_file("sort.pb", capsys)
    assert cap.out.splitlines()[0] == "[3, 3, 9, 10, 27, 38, 43, 82]"


def test_example_fizzbuzz(capsys):
    _, cap = run_file("fizzbuzz.pb", capsys)
    assert cap.out.split() == [
        "1",
        "2",
        "Fizz",
        "4",
        "Buzz",
        "Fizz",
        "7",
        "8",
        "Fizz",
        "Buzz",
        "11",
        "Fizz",
        "13",
        "14",
        "FizzBuzz",
    ]


def test_example_fib(capsys):
    _, cap = run_file("fib.pb", capsys)
    assert cap.out.startswith("fib(22) = 17711")


def test_example_errors_exits_1_with_traceback(capsys):
    code, cap = run_file("errors.pb", capsys)
    assert code == 1
    assert cap.out == "2\n"
    assert "errors.pb:10: RuntimeError: can't add number and string" in cap.err
    assert "in average at line 3" in cap.err


def test_cli_dis_and_ast(capsys):
    assert main(["--dis", "-c", "print(1 + 2);"]) == 0
    assert "ADD" in capsys.readouterr().out
    assert main(["--ast", "-c", "print(1);"]) == 0
    assert "Call" in capsys.readouterr().out


def test_cli_missing_file(capsys):
    assert main(["nope.pb"]) == 2


def test_repl_echo_multiline_and_errors():
    stdin = io.StringIO("let a = 5\na * 2\nfn f(x) {\n  return x + 1;\n}\nf(a)\nnope\n")
    stdout = io.StringIO()
    repl(stdin, stdout)
    text = stdout.getvalue()
    assert "10\n" in text and "6\n" in text
    assert "undefined variable 'nope'" in text


def test_list_that_contains_itself_prints_safely():
    assert out("let a = [1]; a[0] = a; print(a);") == "[[...]]\n"


def test_concatenation_has_a_length_cap():
    with pytest.raises(PebbleRuntimeError, match="longer than"):
        pebble.run('let s = "x"; while true { s = s + s; }')


def test_comparing_self_referencing_lists_is_an_error_not_a_crash():
    with pytest.raises(PebbleRuntimeError, match="contain themselves"):
        pebble.run("let a = [1]; a[0] = a; let b = [1]; b[0] = b; print(a == b);")


def test_deeply_nested_code_is_a_clean_error():
    with pytest.raises(PebbleError, match="nested too deeply"):
        pebble.run("print(" + "(" * 5000 + "1" + ")" * 5000 + ");")
