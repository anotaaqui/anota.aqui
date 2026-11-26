import re

from anota_core.ids import uuid7

UUID7 = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")


def test_formato_uuid7() -> None:
    value = uuid7()
    assert UUID7.match(value), value


def test_unicidade() -> None:
    values = {uuid7() for _ in range(1000)}
    assert len(values) == 1000


def test_ordenacao_por_timestamp() -> None:
    older = uuid7(1_700_000_000_000)
    newer = uuid7(1_700_000_001_000)
    assert older < newer


def test_timestamp_invalido() -> None:
    for bad in (-1, 1 << 48):
        try:
            uuid7(bad)
        except ValueError:
            continue
        raise AssertionError(f"deveria recusar {bad}")
