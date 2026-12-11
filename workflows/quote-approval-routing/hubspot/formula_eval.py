"""A tiny offline interpreter for the formula dialect that render_formulas.py writes.

Why it exists: it lets the tests run the GENERATED formulas on test quotes and compare
the answer with the Python engine, with no HubSpot account. It checks the logic of the
formulas. It does NOT prove that HubSpot accepts the syntax or rounds the same way.

Blank rules, read from the live account (probe rounds 2 to 4, see NOTES.md):
- a blank in arithmetic, `max`, rounding or a comparison gives blank;
- a blank condition makes the whole `if` blank. The else branch does not run;
- `and` and `or` read left to right. `false and x` is false and `true or x` is true whatever x is.
  A blank on the left gives blank. `true and blank` and `false or blank` give blank;
- `not blank`, `bool(blank)` and `string(blank)` give blank;
- `is_present` is false for blank and true for 0.
Numbers are exact decimals. Not modelled: that `is_present(x)` on a text or checkbox property without
`string()` or `bool()` is false in HubSpot even when a value is set. A test scans the formulas for that.
"""

import re
from decimal import ROUND_DOWN, ROUND_HALF_UP, Context, Decimal, localcontext

KEYWORDS = {"if", "then", "elseif", "else", "endif", "and", "or", "not"}
TOKEN = re.compile(r"\s*(?:(\d+(?:\.\d+)?)|'([^']*)'|(<=|>=|!=|[-+*/<>=(),])|([A-Za-z_][A-Za-z_0-9]*))")


def tokenize(text):
    """Split a formula into (kind, value) tokens."""
    tokens, position = [], 0
    while position < len(text.rstrip()):
        match = TOKEN.match(text, position)
        if not match:
            raise ValueError(f"Cannot read formula near: {text[position:position + 30]!r}")
        number, string, symbol, word = match.groups()
        if number is not None:
            tokens.append(("num", Decimal(number)))
        elif string is not None:
            tokens.append(("str", string))
        elif symbol is not None:
            tokens.append(("sym", symbol))
        else:
            tokens.append(("kw" if word in KEYWORDS else "id", word))
        position = match.end()
    return tokens


def truthy(value):
    """A value as a plain true or false. Blank stays blank (None)."""
    return None if value is None else bool(value)


def compare(op, left, right):
    if left is None or right is None:
        return None
    return {"<": left < right, ">": left > right, "<=": left <= right, ">=": left >= right,
            "=": left == right, "!=": left != right}[op]


def arithmetic(op, left, right):
    if left is None or right is None:
        return None
    return {"+": left + right, "-": left - right, "*": left * right, "/": (left / right if right else None)}[op]


def call(name, args):
    """The functions the generated formulas use."""
    if name == "is_present":
        return args[0] is not None and args[0] != ""
    if name == "string":
        return None if args[0] is None else str(args[0])
    if name == "bool":
        return truthy(args[0])               # blank gives blank
    if name in ("max", "min"):
        return None if any(a is None for a in args) else (max(args) if name == "max" else min(args))
    if name in ("round_nearest", "round_down"):
        if args[0] is None:
            return None
        step = Decimal(1).scaleb(-int(args[1]))
        with localcontext(Context(prec=200)):     # wide enough that a huge value rounds instead of raising
            return args[0].quantize(step, rounding=ROUND_HALF_UP if name == "round_nearest" else ROUND_DOWN)
    raise ValueError(f"Unknown function {name}")


class Parser:
    """Recursive-descent parser that evaluates as it goes, against a dictionary of property values."""

    def __init__(self, text, values):
        self.tokens, self.index, self.values = tokenize(text), 0, values

    def peek(self):
        return self.tokens[self.index] if self.index < len(self.tokens) else (None, None)

    def take(self, kind=None, value=None):
        token = self.peek()
        if (kind and token[0] != kind) or (value and token[1] != value):
            raise ValueError(f"Expected {value or kind}, got {token}")
        self.index += 1
        return token[1]

    def at(self, kind, value):
        return self.peek() == (kind, value)

    # Grammar: if > or > and > not > comparison > + - > * / > unary > primary.
    # Branches that are not taken are still parsed (to find their end) but their value is dropped.
    def expression(self):
        return self.conditional() if self.at("kw", "if") else self.or_expression()

    def conditional(self):
        """`if c then a [elseif c then b]* else z`, or `if c then a endif` when there is no else.

        HubSpot's API rejects `endif` after an `else` (ParserException, probe round 1). An `if` with
        neither `else` nor `endif` is also an error. With no else, a false condition gives blank.
        """
        self.take("kw", "if")
        chosen, done = None, False
        while True:
            condition = truthy(self.or_expression())
            self.take("kw", "then")
            value = self.expression()
            if not done and condition is None:
                chosen, done = None, True            # a blank condition blanks the whole `if`
            elif condition and not done:
                chosen, done = value, True
            if self.at("kw", "elseif"):
                self.take("kw", "elseif")
                continue
            break
        if self.at("kw", "else"):
            self.take("kw", "else")
            value = self.expression()
            if not done:
                chosen = value
        else:
            self.take("kw", "endif")
        return chosen

    def or_expression(self):
        left = self.and_expression()
        while self.at("kw", "or"):
            self.take()
            right = self.and_expression()
            left = True if truthy(left) is True else (None if left is None else truthy(right))
        return left

    def and_expression(self):
        left = self.not_expression()
        while self.at("kw", "and"):
            self.take()
            right = self.not_expression()
            left = False if truthy(left) is False else (None if left is None else truthy(right))
        return left

    def not_expression(self):
        if self.at("kw", "not"):
            self.take()
            inner = truthy(self.not_expression())
            return None if inner is None else not inner
        return self.comparison()

    def comparison(self):
        left = self.sum()
        if self.peek()[0] == "sym" and self.peek()[1] in ("<", ">", "<=", ">=", "=", "!="):
            op = self.take()
            return compare(op, left, self.sum())
        return left

    def sum(self):
        left = self.product()
        while self.peek()[0] == "sym" and self.peek()[1] in ("+", "-"):
            op = self.take()
            left = arithmetic(op, left, self.product())
        return left

    def product(self):
        left = self.unary()
        while self.peek()[0] == "sym" and self.peek()[1] in ("*", "/"):
            op = self.take()
            left = arithmetic(op, left, self.unary())
        return left

    def unary(self):
        if self.at("sym", "-"):
            self.take()
            value = self.unary()
            return None if value is None else -value
        return self.primary()

    def primary(self):
        kind, value = self.peek()
        if kind in ("num", "str"):
            self.take()
            return value
        if self.at("sym", "("):
            self.take()
            inner = self.expression()
            self.take("sym", ")")
            return inner
        name = self.take("id")
        if self.at("sym", "("):
            self.take()
            args = []
            while not self.at("sym", ")"):
                args.append(self.expression())
                if self.at("sym", ","):
                    self.take()
            self.take("sym", ")")
            return call(name, args)
        return self.values.get(name)


def evaluate(formula, values):
    """Run one formula against a dictionary of property values and return the result."""
    parser = Parser(formula, values)
    result = parser.expression()
    if parser.index != len(parser.tokens):
        raise ValueError(f"Unread tokens left in formula after position {parser.index}")
    return result


def compute_properties(definitions, object_type, values):
    """Fill in every calculated property of one object, in order. Returns a new dictionary."""
    values = dict(values)
    for definition in definitions:
        if definition["objectType"] == object_type and definition["kind"] == "calculated":
            result = evaluate(definition["calculationFormula"], values)
            values[definition["name"]] = result
    return values


def roll_up(definitions, line_values):
    """Sum, min or max of line properties onto the quote. A blank value is skipped."""
    rolled = {}
    for definition in definitions:
        if definition["kind"] != "rollup":
            continue
        spec = definition["rollup"]
        numbers = [line[spec["source_property"]] for line in line_values if line.get(spec["source_property"]) is not None]
        if spec["function"] == "sum":
            rolled[definition["name"]] = sum(numbers, Decimal(0))
        else:
            rolled[definition["name"]] = (max(numbers) if spec["function"] == "max" else min(numbers)) if numbers else None
    return rolled


def simulate_quote(definitions, quote_values, line_values_list):
    """Compute every calculated and rollup field of a quote and its lines, as HubSpot would.

    Inputs are dictionaries of typed property values (Decimal, str, bool or None).
    Returns the quote's final property values.
    """
    lines = [compute_properties(definitions, "line_items", line) for line in line_values_list]
    quote = dict(quote_values)
    quote.update(roll_up(definitions, lines))
    return compute_properties(definitions, "quotes", quote)
