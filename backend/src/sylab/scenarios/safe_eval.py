"""Sandboxed evaluator for the tiny expressions that verify scenario answers.

Scenario files may carry an expression such as ``sum(range(3, 101, 3))`` that must
reproduce the stated correct answer. The same evaluator runs on expressions
submitted through ``POST /scenarios``, so it never calls ``eval``: it walks the AST and
supports only a small whitelist (arithmetic, comparisons, literals, indexing, a handful
of pure functions and string methods), with caps against memory and CPU blow-ups.
"""

from __future__ import annotations

import ast
import math
import operator
from collections.abc import Callable
from typing import Any

MAX_EXPR_LEN = 300
MAX_NODES = 200
MAX_POW_EXPONENT = 1000
MAX_POW_BASE = 10**6
MAX_SEQUENCE = 10_000
MAX_FACTORIAL_ARG = 500
MAX_ROUND_DIGITS = 500
MAX_TEXT = 100_000  # characters a string method may return


class ExpressionError(ValueError):
    """The expression is invalid, unsupported, unsafe, or failed to evaluate."""


def _range(*args: int) -> range:
    r = range(*args)
    if len(r) > MAX_SEQUENCE:
        raise ExpressionError(f"range too large (max {MAX_SEQUENCE} items)")
    return r


def _capped(fn: Callable[..., Any]) -> Callable[..., Any]:
    def wrapper(*args: Any) -> Any:
        if any(isinstance(a, int) and a > MAX_FACTORIAL_ARG for a in args):
            raise ExpressionError(f"argument too large (max {MAX_FACTORIAL_ARG})")
        return fn(*args)

    return wrapper


def _round(value: Any, *digits: Any) -> Any:
    # For a whole number and negative digits, Python first works out 10 ** -digits.
    if any(isinstance(d, int) and abs(d) > MAX_ROUND_DIGITS for d in digits):
        raise ExpressionError(f"number of digits too large (max {MAX_ROUND_DIGITS})")
    return round(value, *digits)


def _str(value: Any) -> str:
    if not isinstance(value, bool | int | float | str):
        raise ExpressionError("str() takes a number, a truth value or text")
    return str(value)


def _sum(values: Any, start: Any = 0) -> Any:
    if not isinstance(start, int | float):
        raise ExpressionError("sum() adds numbers only")
    return sum(values, start)


def _text_method(text: str, name: str, args: list[Any]) -> Any:
    """Call a str method, unless its result would be far larger than its input."""
    size = 0
    if name == "replace" and len(args) >= 2:
        size = len(text) + text.count(args[0]) * len(args[1])
    elif name == "join" and args and isinstance(args[0], list | tuple | set):
        size = sum(len(part) for part in args[0]) + len(text) * len(args[0])
    if size > MAX_TEXT:
        raise ExpressionError(f"text too long (max {MAX_TEXT} characters)")
    return getattr(text, name)(*args)


_FUNCTIONS: dict[str, Callable[..., Any]] = {
    "abs": abs,
    "round": _round,
    "min": min,
    "max": max,
    "sum": _sum,
    "len": len,
    "sorted": sorted,
    "int": int,
    "float": float,
    "str": _str,
    "bool": bool,
    "list": list,
    "set": set,
    "tuple": tuple,
    "range": _range,
    "factorial": _capped(math.factorial),
    "comb": _capped(math.comb),
    "perm": _capped(math.perm),
    "sqrt": math.sqrt,
    "log": math.log,
    "log10": math.log10,
    "log2": math.log2,
    "floor": math.floor,
    "ceil": math.ceil,
    "gcd": math.gcd,
}
_CONSTANTS: dict[str, float] = {"pi": math.pi, "e": math.e}
_STR_METHODS = frozenset(
    {"upper", "lower", "title", "strip", "split", "join", "count", "startswith", "endswith"}
    | {"find", "replace"}
)

_BINARY: dict[type[ast.operator], Callable[[Any, Any], Any]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
}
_COMPARE: dict[type[ast.cmpop], Callable[[Any, Any], bool]] = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.In: lambda a, b: a in b,
    ast.NotIn: lambda a, b: a not in b,
}


def _power(base: Any, exp: Any) -> Any:
    if isinstance(exp, int | float) and abs(exp) > MAX_POW_EXPONENT:
        raise ExpressionError(f"exponent too large (max {MAX_POW_EXPONENT})")
    if isinstance(base, int) and abs(base) > MAX_POW_BASE:
        raise ExpressionError(f"base too large for ** (max {MAX_POW_BASE})")
    return base**exp


def _multiply(left: Any, right: Any) -> Any:
    for seq, count in ((left, right), (right, left)):
        if (
            isinstance(seq, str | list | tuple)
            and isinstance(count, int)
            and (count * len(seq) > MAX_SEQUENCE)
        ):
            raise ExpressionError(f"sequence repeat too large (max {MAX_SEQUENCE} items)")
        if (
            isinstance(seq, list | tuple)
            and isinstance(count, int)
            and any(isinstance(item, list | tuple | set | dict) for item in seq)
        ):
            raise ExpressionError("a sequence of sequences cannot be repeated")
    return left * right


def _binary(op: ast.operator, left: Any, right: Any) -> Any:
    if isinstance(op, ast.Pow):
        return _power(left, right)
    if isinstance(op, ast.Mult):
        return _multiply(left, right)
    if isinstance(op, ast.Mod) and isinstance(left, str):
        raise ExpressionError("string formatting with % is not supported")
    handler = _BINARY.get(type(op))
    if handler is None:
        raise ExpressionError(f"operator {type(op).__name__} is not supported")
    return handler(left, right)


def _call(node: ast.Call) -> Any:
    if node.keywords:
        raise ExpressionError("keyword arguments are not supported")
    args = [_eval(a) for a in node.args]
    func = node.func
    if isinstance(func, ast.Name):
        fn = _FUNCTIONS.get(func.id)
        if fn is None:
            raise ExpressionError(f"function {func.id!r} is not allowed")
        return fn(*args)
    if isinstance(func, ast.Attribute) and func.attr in _STR_METHODS:
        target = _eval(func.value)
        if isinstance(target, str):
            return _text_method(target, func.attr, args)
    raise ExpressionError("only whitelisted functions and str methods can be called")


def _eval(node: ast.AST) -> Any:
    match node:
        case ast.Expression(body=body):
            return _eval(body)
        case ast.Constant(value=value):
            if value is None or isinstance(value, bool | int | float | str):
                return value
            raise ExpressionError(f"constant of type {type(value).__name__} is not supported")
        case ast.Name(id=name):
            if name in _CONSTANTS:
                return _CONSTANTS[name]
            raise ExpressionError(f"name {name!r} is not defined")
        case ast.UnaryOp(op=op, operand=operand):
            value = _eval(operand)
            if isinstance(op, ast.USub):
                return -value
            if isinstance(op, ast.UAdd):
                return +value
            if isinstance(op, ast.Not):
                return not value
            raise ExpressionError(f"operator {type(op).__name__} is not supported")
        case ast.BinOp(left=left, op=op, right=right):
            return _binary(op, _eval(left), _eval(right))
        case ast.BoolOp(op=op, values=values):
            result: Any = None
            for sub in values:
                result = _eval(sub)
                if isinstance(op, ast.And) != bool(result):
                    break
            return result
        case ast.Compare(left=left, ops=ops, comparators=comparators):
            current = _eval(left)
            for cmp_op, comparator in zip(ops, comparators, strict=True):
                handler = _COMPARE.get(type(cmp_op))
                if handler is None:
                    raise ExpressionError(f"comparison {type(cmp_op).__name__} is not supported")
                nxt = _eval(comparator)
                if not handler(current, nxt):
                    return False
                current = nxt
            return True
        case ast.List(elts=elts):
            return [_eval(e) for e in elts]
        case ast.Tuple(elts=elts):
            return tuple(_eval(e) for e in elts)
        case ast.Set(elts=elts):
            return {_eval(e) for e in elts}
        case ast.Dict(keys=keys, values=values):
            if any(k is None for k in keys):
                raise ExpressionError("dict unpacking is not supported")
            return {_eval(k): _eval(v) for k, v in zip(keys, values, strict=True) if k is not None}
        case ast.Subscript(value=value, slice=index):
            return _eval(value)[_slice(index)]
        case ast.Call():
            return _call(node)
        case _:
            raise ExpressionError(f"{type(node).__name__} is not supported")


def _slice(node: ast.AST) -> Any:
    if isinstance(node, ast.Slice):
        parts = (node.lower, node.upper, node.step)
        return slice(*(None if p is None else _eval(p) for p in parts))
    return _eval(node)


def safe_eval(expr: str) -> Any:
    """Evaluate ``expr`` in the sandbox, raising :class:`ExpressionError` on any problem."""
    if len(expr) > MAX_EXPR_LEN:
        raise ExpressionError(f"expression too long (max {MAX_EXPR_LEN} characters)")
    try:
        tree = ast.parse(expr.strip(), mode="eval")
    except (SyntaxError, RecursionError, ValueError) as exc:
        raise ExpressionError(f"invalid expression: {exc}") from exc
    if sum(1 for _ in ast.walk(tree)) > MAX_NODES:
        raise ExpressionError(f"expression too complex (max {MAX_NODES} nodes)")
    try:
        return _eval(tree)
    except ExpressionError:
        raise
    except (ArithmeticError, TypeError, ValueError, KeyError, IndexError, RecursionError) as exc:
        raise ExpressionError(f"evaluation failed: {exc}") from exc
