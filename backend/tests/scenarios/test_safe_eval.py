import pytest
from hypothesis import given
from hypothesis import strategies as st

from sylab.scenarios.safe_eval import ExpressionError, safe_eval


@pytest.mark.parametrize(
    ("expr", "expected"),
    [
        ("17 * 24", 408),
        ("-7 // 2", -4),
        ("7 % 3", 1),
        ("2 ** 10", 1024),
        ("0.15 * 240", pytest.approx(36.0)),
        ("sum(range(3, 101, 3))", 1683),
        ("len({1, 2, 2, 3})", 3),
        ("[1, 2, 3][-1]", 3),
        ("'hello'[1:3]", "el"),
        ("factorial(5) / (factorial(2) * factorial(2))", 30),
        ("0.1 + 0.2 == 0.3", False),
        ("max(3, 9, 4)", 9),
        ("'abc'.upper()", "ABC"),
        ("-log10(0.01)", pytest.approx(2.0)),
        ("sqrt(144)", pytest.approx(12.0)),
        ("(4 - 2) * 180", 360),
        ("1 < 2 and 2 < 3", True),
    ],
)
def test_evaluates_supported_expressions(expr: str, expected: object) -> None:
    assert safe_eval(expr) == expected


@pytest.mark.parametrize(
    "expr",
    [
        "__import__('os').system('echo hi')",
        "().__class__",
        "open('secrets.txt')",
        "x + 1",
        "lambda: 1",
        "[i for i in range(3)]",
        "'a'.format()",
        "eval('1')",
        "1 if True else 2",
        "9 ** 9 ** 9",
        "[0] * 10 ** 9",
        "'a' * 10 ** 9",
        "factorial(10 ** 6)",
        "range(10 ** 9)",
        "1 +",
        "1 / 0",
        "1 + " * 400 + "1",
    ],
)
def test_rejects_unsafe_or_invalid_expressions(expr: str) -> None:
    with pytest.raises(ExpressionError):
        safe_eval(expr)


@given(st.integers(-1000, 1000), st.integers(-1000, 1000))
def test_integer_arithmetic_matches_python(a: int, b: int) -> None:
    assert safe_eval(f"({a}) + ({b})") == a + b
    assert safe_eval(f"({a}) * ({b})") == a * b
    assert safe_eval(f"({a}) - ({b})") == a - b


@pytest.mark.parametrize(
    "expr",
    [
        "len(('a'*10000).replace('a', 'b'*1000))",
        "len(('a'*10000).replace('', 'b'*1000))",
        "len(('b'*1000).join(['a']*10000))",
        "len(str([0]*10))",
        "sum([[0]*10]*10, [])",
        "len([[0]*10]*10)",
        "len([(1, 2)]*10)",
        "10 * [{1}]",
    ],
)
def test_small_expressions_cannot_grow_large(expr: str) -> None:
    """Nested, any of these could fill the memory of a server that checks strangers' scenarios."""
    with pytest.raises(ExpressionError):
        safe_eval(expr)


@pytest.mark.parametrize(
    ("expr", "expected"),
    [
        ("'a-b'.replace('-', '+')", "a+b"),
        ("', '.join(['x', 'y'])", "x, y"),
        ("str(12) + str(True)", "12True"),
        ("sum([1, 2], 3)", 6),
        ("[0] * 3", [0, 0, 0]),
    ],
)
def test_the_limits_leave_ordinary_use_alone(expr: str, expected: object) -> None:
    assert safe_eval(expr) == expected


@pytest.mark.parametrize(
    "expr", ["round(7, -99999999)", "round(10**1000, -10**9)", "round(2.5, 501)"]
)
def test_rounding_to_absurdly_many_places_is_refused(expr: str) -> None:
    """Python would first work out ten to that power, which takes minutes and stops the lab."""
    with pytest.raises(ExpressionError, match="too large"):
        safe_eval(expr)


def test_ordinary_rounding_still_works() -> None:
    assert safe_eval("round(1234, -2)") == 1200
    assert safe_eval("round(2 / 3, 2)") == 0.67
    assert safe_eval("round(2.6)") == 3
