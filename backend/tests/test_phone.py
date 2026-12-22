import pytest

from call_copilot.calls.phone import readable, standard


@pytest.mark.parametrize(
    "as_received", ["+91 90000 00001", "09000000001", "9000000001", "90000-00001", "+919000000001"]
)
def test_every_way_of_writing_a_number_becomes_the_same(as_received: str) -> None:
    assert standard(as_received, "IN") == "+919000000001"


def test_a_foreign_number_keeps_its_own_country() -> None:
    assert standard("+44 20 7946 0958", "IN") == "+442079460958"


@pytest.mark.parametrize("not_a_number", [None, "", "anonymous", "12", "9" * 30])
def test_unusable_numbers(not_a_number: str | None) -> None:
    assert standard(not_a_number, "IN") is None


def test_readable() -> None:
    assert readable("+919000000001") == "+91 90000 00001"
