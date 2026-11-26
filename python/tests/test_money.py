import pytest

from anota_core.money import assert_cents, brl_to_cents, cents_to_brl, sum_cents


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("R$ 1.234,56", 123456),
        ("12,50", 1250),
        ("12.50", 1250),
        ("1.234", 123400),
        ("7", 700),
        ("0,05", 5),
    ],
)
def test_brl_to_cents(text: str, expected: int) -> None:
    assert brl_to_cents(text) == expected


def test_valor_vazio() -> None:
    with pytest.raises(ValueError):
        brl_to_cents("   ")


@pytest.mark.parametrize(
    ("cents", "expected"),
    [
        (123456, "R$ 1.234,56"),
        (5, "R$ 0,05"),
        (-250, "-R$ 2,50"),
        (0, "R$ 0,00"),
    ],
)
def test_cents_to_brl(cents: int, expected: str) -> None:
    assert cents_to_brl(cents) == expected


def test_soma_valida() -> None:
    assert sum_cents([100, 250, 5]) == 355
    with pytest.raises(TypeError):
        sum_cents([1.5])  # type: ignore[list-item]
    with pytest.raises(ValueError):
        sum_cents([-1])


def test_assert_cents_rejeita_booleano() -> None:
    with pytest.raises(TypeError):
        assert_cents(True)  # type: ignore[arg-type]
