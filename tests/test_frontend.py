"""Lexer, parser and compiler tests."""

import re

import pytest

from pebble import ast
from pebble.bytecode import Op, disassemble
from pebble.compiler import compile_program
from pebble.errors import CompileError, LexError, ParseError
from pebble.lexer import tokenize
from pebble.parser import parse


def kinds(src):
    return [t.kind for t in tokenize(src)]


# ---- lexer ----------------------------------------------------------------


def test_tokens_for_a_let():
    assert kinds("let x = 3.5;") == ["let", "ident", "=", "number", ";", "eof"]


def test_two_char_operators_win():
    assert kinds("a <= b == c != d >= e") == [
        "ident",
        "<=",
        "ident",
        "==",
        "ident",
        "!=",
        "ident",
        ">=",
        "ident",
        "eof",
    ]


def test_numbers_int_and_float():
    toks = tokenize("42 3.14")
    assert toks[0].value == 42 and isinstance(toks[0].value, int)
    assert toks[1].value == 3.14 and isinstance(toks[1].value, float)


def test_trailing_dot_is_not_a_number():
    # "7." isn't valid: a float needs digits after the dot.
    with pytest.raises(LexError, match=re.escape("unexpected character '.'")):
        tokenize("7.")


def test_string_escapes():
    tok = tokenize(r'"a\n\"b\"\\"')[0]
    assert tok.value == 'a\n"b"\\'


def test_comments_and_positions():
    toks = tokenize("# hello\n  let y = 1;")
    assert toks[0].kind == "let" and (toks[0].line, toks[0].col) == (2, 3)


@pytest.mark.parametrize(
    "src,msg",
    [
        ('"never ends', "unterminated"),
        ("let x = 1 @ 2;", "unexpected character"),
        ("!x", "Use 'not'"),
        (r'"\q"', "unknown escape"),
    ],
)
def test_lex_errors(src, msg):
    with pytest.raises(LexError, match=msg):
        tokenize(src)


# ---- parser ---------------------------------------------------------------


def expr_of(src):
    return parse(src + ";").body[0].expr


def test_precedence_mul_before_add():
    e = expr_of("1 + 2 * 3")
    assert isinstance(e, ast.Binary) and e.op == "+"
    assert isinstance(e.right, ast.Binary) and e.right.op == "*"


def test_left_associative_subtraction():
    e = expr_of("10 - 3 - 2")  # (10 - 3) - 2
    assert e.op == "-" and isinstance(e.left, ast.Binary) and e.right.value == 2


def test_assignment_is_right_associative():
    e = expr_of("a = b = 1")
    assert isinstance(e, ast.Assign) and isinstance(e.value, ast.Assign)


def test_and_binds_tighter_than_or():
    e = expr_of("a or b and c")
    assert e.op == "or" and e.right.op == "and"


def test_unary_and_call_chain():
    e = expr_of("-f(1)[2]")
    assert isinstance(e, ast.Unary) and isinstance(e.operand, ast.Index) and isinstance(e.operand.target, ast.Call)


def test_else_if_chain():
    s = parse("if a { } else if b { } else { }").body[0]
    assert isinstance(s.otherwise, ast.If) and isinstance(s.otherwise.otherwise, ast.Block)


def test_index_assignment():
    e = expr_of("xs[0] = 5")
    assert isinstance(e, ast.IndexAssign)


@pytest.mark.parametrize(
    "src,msg,line,col",
    [
        ("let x = 1", "expected ';'", 1, 10),
        ("print(1;", "expected ')'", 1, 8),
        ("1 + ;", "expected an expression", 1, 5),
        ("fn f( { }", "parameter name", 1, 7),
        ("if x {\n print(1);\n", "never closed", 1, 6),
        ("1 = 2;", "can only assign", 1, 3),
        ("let = 5;", "variable name", 1, 5),
        ("fn f(a, a) { }", "duplicate parameter", 1, 9),
    ],
)
def test_parse_errors_have_good_positions(src, msg, line, col):
    with pytest.raises(ParseError, match=re.escape(msg)) as info:
        parse(src)
    assert (info.value.line, info.value.col) == (line, col)


def test_error_render_points_at_column():
    with pytest.raises(ParseError) as info:
        parse("let total = 1 +;")
    text = info.value.render("let total = 1 +;", "x.pb")
    assert text.splitlines()[0] == "x.pb:1:16: SyntaxError: expected an expression, found ';'"
    assert text.splitlines()[2] == "    " + " " * 15 + "^"


def test_ast_dump_is_readable():
    from pebble.ast import dump

    out = dump(parse("let x = 1 + 2;"))
    assert "Let name='x'" in out and "Binary op='+'" in out


# ---- compiler -------------------------------------------------------------


def ops(src):
    return [op for op, _ in compile_program(parse(src)).chunk.code]


def test_top_level_let_is_global_block_let_is_local():
    assert Op.DEF_GLOBAL in ops("let x = 1;")
    code = ops("{ let y = 1; print(y); }")
    assert Op.SET_LOCAL in code and Op.GET_LOCAL in code and Op.DEF_GLOBAL not in code


def test_function_params_are_locals():
    fn = compile_program(parse("fn add(a, b) { return a + b; }")).chunk.constants[0]
    assert fn.arity == 2 and fn.local_names[:2] == ["a", "b"]
    assert [op for op, _ in fn.chunk.code][:3] == [Op.GET_LOCAL, Op.GET_LOCAL, Op.ADD]


def test_constants_deduplicated_but_types_kept_apart():
    c = compile_program(parse("print(1, 1, 1.0, 1);")).chunk.constants
    assert c.count(1) == 2  # int 1 and float 1.0 compare equal in Python...
    assert {type(x) for x in c if x == 1} == {int, float}  # ...but are kept as two constants


def test_captured_variable_becomes_upvalue():
    script = compile_program(parse("fn outer(x) { fn inner() { return x; } return inner; }"))
    outer = script.chunk.constants[0]
    inner = next(c for c in outer.chunk.constants if getattr(c, "name", None) == "inner")
    assert inner.upvalues == [(True, 0)] and inner.upvalue_names == ["x"]
    assert Op.GET_UPVALUE in [op for op, _ in inner.chunk.code]


def test_capture_of_a_capture_goes_through_the_middle_function():
    src = "fn a(x) { fn b() { fn c() { return x; } return c; } return b; }"
    a = compile_program(parse(src)).chunk.constants[0]
    b = next(k for k in a.chunk.constants if getattr(k, "name", None) == "b")
    c = next(k for k in b.chunk.constants if getattr(k, "name", None) == "c")
    assert b.upvalues == [(True, 0)]  # b captures a's local x
    assert c.upvalues == [(False, 0)]  # c captures b's upvalue 0


def test_same_variable_captured_once():
    src = "fn o(x) { fn i() { return x + x + x; } return i; }"
    o = compile_program(parse(src)).chunk.constants[0]
    i = next(k for k in o.chunk.constants if getattr(k, "name", None) == "i")
    assert len(i.upvalues) == 1


@pytest.mark.parametrize(
    "src,msg",
    [
        ("break;", "'break' outside a loop"),
        ("continue;", "'continue' outside a loop"),
        ("while true { fn f() { break; } }", "'break' outside a loop"),
    ],
)
def test_break_continue_outside_loop(src, msg):
    with pytest.raises(CompileError, match=msg):
        compile_program(parse(src))


def test_return_outside_function():
    with pytest.raises(CompileError, match="outside a function"):
        compile_program(parse("return 1;"))


def test_redeclare_in_same_block():
    with pytest.raises(CompileError, match="already declared"):
        compile_program(parse("{ let a = 1; let a = 2; }"))


def test_shadowing_in_inner_block_is_allowed():
    compile_program(parse("{ let a = 1; { let a = 2; } }"))


def test_and_short_circuit_uses_jump():
    assert Op.JUMP_IF_FALSE_KEEP in ops("print(a and b);")
    assert Op.JUMP_IF_TRUE_KEEP in ops("print(a or b);")


def test_disassembler_lists_nested_functions():
    text = disassemble(compile_program(parse("fn sq(n) { return n * n; } print(sq(3));")))
    assert "== <script>" in text and "== sq (params: 1, locals: 1) ==" in text
    assert "GET_LOCAL             0  n" in text


def test_disassembler_shows_captures():
    text = disassemble(compile_program(parse("fn o(x) { fn i() { return x; } return i; }")))
    assert "captures: local 0 (x)" in text and "GET_UPVALUE           0  x" in text
