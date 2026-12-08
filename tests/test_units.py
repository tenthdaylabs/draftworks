import pytest

from shared import units


@pytest.mark.parametrize("text,m", [("30' 6\"", 30.5 * 0.3048), ("30'6", 30.5 * 0.3048), ("30 6", 30.5 * 0.3048),
                                    ("30", 30 * 0.3048), ("30.5", 30.5 * 0.3048), ("6\"", 6 * 0.0254), ("10 ft 3 in", 10.25 * 0.3048)])
def test_parse_feet(text, m):
    assert units.parse_length(text, "ft") == pytest.approx(m, abs=1e-4)


@pytest.mark.parametrize("text", ["", "abc", "5' 13\"", "1,2"])
def test_parse_rejects(text):
    with pytest.raises(ValueError):
        units.parse_length(text, "ft")


def test_format():
    assert units.ft_in(9.144) == "30' 0\""
    assert units.ft_in(1.0) == "3' 3\""
    assert units.length(2.5) == "2.50 m"
    assert units.area(10.0, "ft") == "108 sq ft"
