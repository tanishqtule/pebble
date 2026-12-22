"""Recursive-descent parser: tokens -> syntax tree.

Grammar (lowest precedence first). Each rule is one method below.

    program    := declaration* EOF
    declaration:= "fn" IDENT "(" params? ")" block
                | "let" IDENT "=" expression ";"
                | statement
    statement  := "if" expression block ("else" (if | block))?
                | "while" expression block
                | "break" ";" | "continue" ";"
                | "return" expression? ";"
                | block
                | expression ";"
    block      := "{" declaration* "}"

    expression := assignment
    assignment := (IDENT | call "[" expr "]") "=" assignment | or
    or         := and ("or" and)*
    and        := equality ("and" equality)*
    equality   := comparison (("==" | "!=") comparison)*
    comparison := term (("<" | "<=" | ">" | ">=") term)*
    term       := factor (("+" | "-") factor)*
    factor     := unary (("*" | "/" | "%") unary)*
    unary      := ("-" | "not") unary | call
    call       := primary ("(" args? ")" | "[" expression "]")*
    primary    := NUMBER | STRING | "true" | "false" | "nil" | IDENT
                | "(" expression ")" | "[" (expression ("," expression)*)? "]"

Writing precedence as a chain of rules means "1 + 2 * 3" parses as 1 + (2 * 3)
without any special tables: factor binds tighter because term calls it.
"""

from __future__ import annotations

from . import ast
from .errors import ParseError
from .lexer import Token, tokenize


class Parser:
    def __init__(self, tokens: list[Token]):
        self.tokens = tokens
        self.pos = 0

    # ---- token helpers ----

    def peek(self) -> Token:
        return self.tokens[self.pos]

    def previous(self) -> Token:
        return self.tokens[self.pos - 1]

    def check(self, *kinds: str) -> bool:
        return self.peek().kind in kinds

    def match(self, *kinds: str) -> Token | None:
        if self.check(*kinds):
            self.pos += 1
            return self.previous()
        return None

    def expect(self, kind: str, what: str) -> Token:
        if self.check(kind):
            self.pos += 1
            return self.previous()
        tok = self.peek()
        # Point just after the previous token for "missing ;" style errors; it's where the user should type.
        if kind in (";", ")", "]", "}") and self.pos > 0:
            prev = self.previous()
            raise ParseError(f"expected {what}", prev.line, prev.col + len(prev.text))
        found = "end of file" if tok.kind == "eof" else repr(tok.text)
        raise ParseError(f"expected {what}, found {found}", tok.line, tok.col)

    def at(self, tok: Token) -> dict:
        return {"line": tok.line, "col": tok.col}

    # ---- declarations & statements ----

    def program(self) -> ast.Program:
        body = []
        while not self.check("eof"):
            body.append(self.declaration())
        return ast.Program(body, line=1, col=1)

    def declaration(self):
        if tok := self.match("fn"):
            name = self.expect("ident", "a function name after 'fn'").text
            self.expect("(", "'(' after the function name")
            params = []
            if not self.check(")"):
                while True:
                    p = self.expect("ident", "a parameter name")
                    if p.text in params:
                        raise ParseError(f"duplicate parameter '{p.text}'", p.line, p.col)
                    params.append(p.text)
                    if not self.match(","):
                        break
            self.expect(")", "')' after parameters")
            return ast.FnDecl(name, params, self.block(), **self.at(tok))
        if tok := self.match("let"):
            name = self.expect("ident", "a variable name after 'let'").text
            self.expect("=", "'=' after the variable name (pebble variables must start with a value)")
            value = self.expression()
            self.expect(";", "';' after the value")
            return ast.Let(name, value, **self.at(tok))
        return self.statement()

    def statement(self):
        if tok := self.match("if"):
            return self.if_rest(tok)
        if tok := self.match("while"):
            cond = self.expression()
            return ast.While(cond, self.block(), **self.at(tok))
        if tok := self.match("break"):
            self.expect(";", "';' after break")
            return ast.Break(**self.at(tok))
        if tok := self.match("continue"):
            self.expect(";", "';' after continue")
            return ast.Continue(**self.at(tok))
        if tok := self.match("return"):
            value = None if self.check(";") else self.expression()
            self.expect(";", "';' after return")
            return ast.Return(value, **self.at(tok))
        if self.check("{"):
            return self.block()
        start = self.peek()
        expr = self.expression()
        self.expect(";", "';' after the expression")
        return ast.ExprStmt(expr, **self.at(start))

    def if_rest(self, tok: Token) -> ast.If:
        cond = self.expression()
        then = self.block()
        otherwise = None
        if self.match("else"):
            otherwise = self.if_rest(self.previous()) if self.match("if") else self.block()
        return ast.If(cond, then, otherwise, **self.at(tok))

    def block(self) -> ast.Block:
        tok = self.expect("{", "'{' to start a block")
        body = []
        while not self.check("}", "eof"):
            body.append(self.declaration())
        if self.check("eof"):
            raise ParseError("this '{' is never closed", tok.line, tok.col)
        self.expect("}", "'}'")
        return ast.Block(body, **self.at(tok))

    # ---- expressions ----

    def expression(self):
        return self.assignment()

    def assignment(self):
        expr = self.logic_or()
        if tok := self.match("="):
            value = self.assignment()  # right-associative: a = b = 1
            if isinstance(expr, ast.Name):
                return ast.Assign(expr.name, value, line=expr.line, col=expr.col)
            if isinstance(expr, ast.Index):
                return ast.IndexAssign(expr.target, expr.index, value, line=expr.line, col=expr.col)
            raise ParseError("can only assign to a variable or a list element", tok.line, tok.col)
        return expr

    def logic_or(self):
        expr = self.logic_and()
        while tok := self.match("or"):
            expr = ast.Logical("or", expr, self.logic_and(), **self.at(tok))
        return expr

    def logic_and(self):
        expr = self.equality()
        while tok := self.match("and"):
            expr = ast.Logical("and", expr, self.equality(), **self.at(tok))
        return expr

    def _binary_level(self, operators, next_level):
        expr = next_level()
        while tok := self.match(*operators):
            expr = ast.Binary(tok.kind, expr, next_level(), **self.at(tok))
        return expr

    def equality(self):
        return self._binary_level(("==", "!="), self.comparison)

    def comparison(self):
        return self._binary_level(("<", "<=", ">", ">="), self.term)

    def term(self):
        return self._binary_level(("+", "-"), self.factor)

    def factor(self):
        return self._binary_level(("*", "/", "%"), self.unary)

    def unary(self):
        if tok := self.match("-", "not"):
            return ast.Unary(tok.kind, self.unary(), **self.at(tok))
        return self.call()

    def call(self):
        expr = self.primary()
        while True:
            if tok := self.match("("):
                args = []
                if not self.check(")"):
                    while True:
                        args.append(self.expression())
                        if not self.match(","):
                            break
                self.expect(")", "')' after arguments")
                expr = ast.Call(expr, args, **self.at(tok))
            elif tok := self.match("["):
                index = self.expression()
                self.expect("]", "']' after the index")
                expr = ast.Index(expr, index, **self.at(tok))
            else:
                return expr

    def primary(self):
        tok = self.peek()
        if self.match("number", "string"):
            return ast.Literal(tok.value, **self.at(tok))
        if self.match("true"):
            return ast.Literal(True, **self.at(tok))
        if self.match("false"):
            return ast.Literal(False, **self.at(tok))
        if self.match("nil"):
            return ast.Literal(None, **self.at(tok))
        if self.match("ident"):
            return ast.Name(tok.text, **self.at(tok))
        if self.match("("):
            expr = self.expression()
            self.expect(")", "')'")
            return expr
        if self.match("["):
            items = []
            if not self.check("]"):
                while True:
                    items.append(self.expression())
                    if not self.match(","):
                        break
            self.expect("]", "']' to close the list")
            return ast.ListExpr(items, **self.at(tok))
        found = "end of file" if tok.kind == "eof" else repr(tok.text)
        raise ParseError(f"expected an expression, found {found}", tok.line, tok.col)


def parse(source: str) -> ast.Program:
    try:
        return Parser(tokenize(source)).program()
    except RecursionError:
        raise ParseError("code is nested too deeply") from None
