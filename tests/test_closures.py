"""Closures and loop control: the features added in 0.2."""

import pytest

import pebble
from pebble.errors import PebbleRuntimeError


def out(src):
    buf = []
    pebble.run(src, out=buf.append, max_steps=1_000_000)
    return "".join(buf)


def test_counter_keeps_state_between_calls():
    src = """
    fn make_counter() {
      let n = 0;
      fn next() { n = n + 1; return n; }
      return next;
    }
    let c = make_counter();
    print(c(), c(), c());
    """
    assert out(src) == "1 2 3\n"


def test_each_call_gets_its_own_variables():
    src = """
    fn make_counter() { let n = 0; fn next() { n = n + 1; return n; } return next; }
    let a = make_counter(); let b = make_counter();
    a(); a();
    print(a(), b());
    """
    assert out(src) == "3 1\n"


def test_closure_sees_later_changes_to_captured_variable():
    # Captured by reference, not by value: the closure reads the variable, not a copy.
    src = """
    fn f() {
      let x = 1;
      fn get() { return x; }
      x = 2;
      return get();
    }
    print(f());
    """
    assert out(src) == "2\n"


def test_two_closures_share_one_variable():
    src = """
    fn pair() {
      let v = 0;
      fn inc() { v = v + 1; }
      fn get() { return v; }
      return [inc, get];
    }
    let p = pair();
    p[0](); p[0]();
    print(p[1]());
    """
    assert out(src) == "2\n"


def test_parameters_can_be_captured():
    src = "fn adder(x) { fn add(y) { return x + y; } return add; } let add5 = adder(5); print(add5(1), adder(10)(1));"
    assert out(src) == "6 11\n"


def test_three_levels_deep():
    src = """
    fn a() {
      let v = 1;
      fn b() { fn c() { v = v * 10; return v; } return c; }
      let f = b();
      f(); f();
      return v;
    }
    print(a());
    """
    assert out(src) == "100\n"


def test_local_recursive_function():
    src = (
        "fn wrap(n) { fn fact(k) { if k <= 1 { return 1; } return k * fact(k - 1); } return fact(n); } print(wrap(10));"
    )
    assert out(src) == "3628800\n"


def test_closures_in_a_loop_share_the_loop_variable():
    # Documented behaviour (same as Python): one variable per loop, not one per iteration.
    src = """
    let fs = [];
    {
      let i = 0;
      while i < 3 {
        fn get() { return i; }
        push(fs, get);
        i = i + 1;
      }
    }
    print(fs[0](), fs[2]());
    """
    assert out(src) == "3 3\n"


def test_capture_a_value_per_iteration_with_a_helper():
    src = """
    fn const_fn(v) { fn get() { return v; } return get; }
    let fs = []; let i = 0;
    while i < 3 { push(fs, const_fn(i)); i = i + 1; }
    print(fs[0](), fs[1](), fs[2]());
    """
    assert out(src) == "0 1 2\n"


def test_higher_order_map_and_filter():
    src = """
    fn map(xs, f) { let out = []; let i = 0; while i < len(xs) { push(out, f(xs[i])); i = i + 1; } return out; }
    fn multiplier(k) { fn m(x) { return x * k; } return m; }
    print(map([1, 2, 3], multiplier(3)));
    """
    assert out(src) == "[3, 6, 9]\n"


def test_closure_in_top_level_block_captures_block_local():
    src = "let get = nil; { let secret = 42; fn g() { return secret; } get = g; } print(get());"
    assert out(src) == "42\n"


def test_globals_are_not_captured():
    src = "let g = 1; fn f() { return g; } g = 2; print(f());"
    assert out(src) == "2\n"


# ---- break / continue -----------------------------------------------------------


def test_break_leaves_innermost_loop_only():
    src = """
    let i = 0; let log = "";
    while i < 3 {
      let j = 0;
      while true { if j == 2 { break; } log = log + str(i) + str(j) + " "; j = j + 1; }
      i = i + 1;
    }
    print(log);
    """
    assert out(src) == "00 01 10 11 20 21 \n"


def test_continue_skips_rest_of_body():
    src = "let i = 0; let s = 0; while i < 10 { i = i + 1; if i % 2 == 0 { continue; } s = s + i; } print(s);"
    assert out(src) == "25\n"


def test_break_out_of_infinite_loop():
    assert out("let n = 0; while true { n = n + 1; if n == 5 { break; } } print(n);") == "5\n"


def test_runtime_error_inside_closure_has_traceback():
    src = "fn mk() { fn bad() { return 1 / 0; } return bad; }\nlet f = mk();\nf();\n"
    with pytest.raises(PebbleRuntimeError) as info:
        out(src)
    assert info.value.trace[0] == "  in bad at line 1"
