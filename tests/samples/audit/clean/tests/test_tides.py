"""Checks that tide files are read and described correctly."""

from datetime import date, datetime

import pytest

from tides import MOST_BYTES, Tide, TideFileError, describe, read_tides


def test_tides_are_sorted(tmp_path):
    file = tmp_path / "tides.csv"
    file.write_text("2026-12-18T12:55,1.2\n2026-12-18T06:40,5.1\n", encoding="utf-8")
    assert [tide.height_metres for tide in read_tides(file)] == [5.1, 1.2]


@pytest.mark.parametrize("text", ["noon,5.1", "2026-12-18T06:40", "2026-12-18T06:40,high", "2026-12-18T06:40,nan", "2026-12-18T06:40,inf", "2026-12-18T06:40Z,5.1"])
def test_a_bad_row_is_reported(tmp_path, text):
    file = tmp_path / "tides.csv"
    file.write_text(text, encoding="utf-8")
    with pytest.raises(TideFileError, match="Row 1"):
        read_tides(file)


def test_a_missing_file_is_reported(tmp_path):
    with pytest.raises(TideFileError, match="Check its name"):
        read_tides(tmp_path / "none.csv")


def test_a_file_with_a_very_long_row_is_reported(tmp_path):
    file = tmp_path / "tides.csv"
    file.write_text("x" * 200_000, encoding="utf-8")
    with pytest.raises(TideFileError, match="contents"):
        read_tides(file)


def test_a_file_that_is_too_large_is_reported(tmp_path):
    file = tmp_path / "tides.csv"
    file.write_text("x" * (MOST_BYTES + 1), encoding="utf-8")
    with pytest.raises(TideFileError, match="too large"):
        read_tides(file)


def test_only_the_chosen_day_is_shown():
    tides = [Tide(datetime(2026, 12, 18, 6, 40), 5.1), Tide(datetime(2026, 12, 19, 7, 25), 5.0)]
    assert describe(tides, date(2026, 12, 18)) == "06:40  5.1 metres"
    assert "no tides for 20 December 2026" in describe(tides, date(2026, 12, 20))
