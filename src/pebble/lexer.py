"""Lexer: turns source text into a list of tokens.

let x = 3 + 4;   ->   LET IDENT(x) = NUMBER(3) + NUMBER(4) ; EOF
"""

from __future__ import annotations

from dataclasses import dataclass

from .errors import LexError

KEYWORDS = {
    "let",
    "fn",
    "if",
    "else",
    "while",
    "break",
    "continue",
    "return",
    "true",
    "false",
    "nil",
    "and",
    "or",
    "not",
}

# Two-character operators must be checked before one-character ones ("<=" before "<").
TWO_CHAR = {"==", "!=", "<=", ">="}
ONE_CHAR = set("+-*/%<>=(){}[],;")

ESCAPES = {"n": "\n", "t": "\t", '"': '"', "\\": "\\"}


@dataclass(frozen=True)
class Token:
    kind: str  # "number", "string", "ident", a keyword like "let", an operator like "+", or "eof"
    text: str
    value: object
    line: int
    col: int

    def __repr__(self) -> str:
        return f"{self.kind}({self.text!r})@{self.line}:{self.col}"


def tokenize(source: str) -> list[Token]:
    tokens: list[Token] = []
    i, line, col = 0, 1, 1
    n = len(source)

    def add(kind, text, value, start_col):
        tokens.append(Token(kind, text, value, line, start_col))

    while i < n:
        ch = source[i]

        # Whitespace and newlines
        if ch == "\n":
            i, line, col = i + 1, line + 1, 1
            continue
        if ch in " \t\r":
            i, col = i + 1, col + 1
            continue

        # Comments: # to end of line
        if ch == "#":
            while i < n and source[i] != "\n":
                i += 1
            continue

        start, start_col = i, col

        # Numbers: 42, 3.14 (no leading dot, no exponent: keep it simple)
        if ch.isdigit():
            while i < n and source[i].isdigit():
                i += 1
            is_float = i + 1 < n and source[i] == "." and source[i + 1].isdigit()
            if is_float:
                i += 1
                while i < n and source[i].isdigit():
                    i += 1
            text = source[start:i]
            col += i - start
            add("number", text, float(text) if is_float else int(text), start_col)
            continue

        # Identifiers and keywords
        if ch.isalpha() or ch == "_":
            while i < n and (source[i].isalnum() or source[i] == "_"):
                i += 1
            text = source[start:i]
            col += i - start
            add(text if text in KEYWORDS else "ident", text, text, start_col)
            continue

        # Strings: "double quoted", with \n \t \" \\ escapes, no newlines inside
        if ch == '"':
            i += 1
            col += 1
            chars = []
            while True:
                if i >= n or source[i] == "\n":
                    raise LexError("unterminated string", line, start_col)
                c = source[i]
                if c == '"':
                    i += 1
                    col += 1
                    break
                if c == "\\":
                    if i + 1 >= n or source[i + 1] not in ESCAPES:
                        raise LexError(f"unknown escape '\\{source[i + 1] if i + 1 < n else ''}'", line, col)
                    chars.append(ESCAPES[source[i + 1]])
                    i += 2
                    col += 2
                    continue
                chars.append(c)
                i += 1
                col += 1
            add("string", source[start:i], "".join(chars), start_col)
            continue

        # Operators and punctuation
        two = source[i : i + 2]
        if two in TWO_CHAR:
            add(two, two, None, start_col)
            i, col = i + 2, col + 2
            continue
        if ch in ONE_CHAR:
            add(ch, ch, None, start_col)
            i, col = i + 1, col + 1
            continue
        if ch == "!":
            raise LexError("unexpected '!'. Use 'not' for negation, '!=' for not-equal", line, col)

        raise LexError(f"unexpected character {ch!r}", line, col)

    tokens.append(Token("eof", "", None, line, col))
    return tokens
