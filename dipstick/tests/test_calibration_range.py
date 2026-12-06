"""Saying when a band is outside the NanoVNA's calibration (docs/plans/calibration-range.md)."""

import pytest
from test_analysis import antenna

from dipstick import balun
from dipstick.analysis import summarize
from dipstick.bands import HF_WIDE, WIDE, covers
from dipstick.measure import check_calibrated
from dipstick.report import bands_summary, report_parts

APP = {"calibrated": "NanoVNA calibrated for"}


def tune(band="40m", start=7_000_000, stop=7_300_000, **kwargs):
    s = summarize(antenna((start + stop) // 2, (stop - start), start=start, stop=stop), target_hz=(start + stop) // 2)
    return report_parts(s, band, **kwargs)[0]


# --- which calibrations cover which bands ---------------------------------------------------------

def test_hf_wide_is_the_balun_tabs_range():
    assert HF_WIDE == (balun.START_HZ, balun.STOP_HZ)


@pytest.mark.parametrize("cal, band, inside", [
    ("40m", "40m", True), ("40m", "20m", False), (WIDE, "160m", True), (WIDE, "6m", True), (WIDE, "2m", False),
    (WIDE, "10m", True), ("2m", "40m", False), (None, "40m", False),
])
def test_covers(cal, band, inside):
    assert covers(cal, band) is inside


# --- the band report's words --------------------------------------------------------------------

def test_inside_says_nothing_of_calibration():
    assert "alibrat" not in tune(calibrated=True, cal_for="40m")


def test_outside_says_so_right_under_the_result():
    lines = tune(band="10m", start=28_000_000, stop=29_700_000, cal_for="40m").splitlines()
    assert lines[1] == ("Not calibrated here: the NanoVNA is calibrated for 40m (7.000-7.300 MHz). "
                        "Recalibrate for 10m before trusting these numbers.")
    assert lines[2].startswith("  Outside its calibrated range the NanoVNA corrects every reading with the numbers "
                               "from the range's nearest edge")


def test_outside_hf_wide_names_its_range():
    out = tune(band="2m", start=144_000_000, stop=148_000_000, cal_for=WIDE)
    assert "calibrated for HF wide (1.800-54.000 MHz)" in out


def test_not_set_says_its_unknown_and_how_to_say_it():
    out = tune(cal_name="NanoVNA calibrated for")
    assert ("Calibration: unknown. Recalibrate for 40m (the app's Calibrate tab), or say what the NanoVNA is "
            "calibrated for (NanoVNA calibrated for).") in out
    assert "  The NanoVNA doesn't report what it's calibrated for." in out
    assert "Not calibrated here" not in out


def test_the_command_names_its_option():
    assert "(--calibrated)" in tune()


# --- several bands: marks and one line ------------------------------------------------------------

def summary(cal_for, bands=("40m", "10m")):
    results = []
    for band in bands:
        from dipstick.bands import BANDS
        start, stop = BANDS[band]
        results.append((band, summarize(antenna((start + stop) // 2, stop - start, start=start, stop=stop),
                                        target_hz=(start + stop) // 2)))
    return bands_summary(results, len(results), cal_for=cal_for)


def test_bands_outside_are_marked_and_named_once():
    text = summary("40m")
    rows = {line.split()[0]: line for line in text.splitlines() if line[:3] in ("40m", "10m")}
    assert set(rows) == {"40m", "10m*"}
    assert text.count("* Not calibrated here: the NanoVNA is calibrated for 40m (7.000-7.300 MHz)") == 1


def test_a_calibration_covering_every_band_says_so():
    text = summary(WIDE)
    assert "*" not in text and "Calibration: for HF wide (1.800-54.000 MHz), which covers every band here." in text
    assert "0.522 MHz apart" in text


def test_unknown_calibration_in_the_summary():
    text = summary(None)
    assert "*" not in text and "Calibration: unknown" in text and "(--calibrated)" in text


# --- refused before connecting --------------------------------------------------------------------

@pytest.mark.parametrize("value", ["41m", 40, ["40m"], "x" * 400, "40m\rclearconfig", "hf-wide"])
def test_bad_calibration_names_are_refused(value):
    with pytest.raises(ValueError) as error:
        check_calibrated(value, APP)
    assert "NanoVNA calibrated for must be" in str(error.value) and len(str(error.value)) < 300


@pytest.mark.parametrize("value, kept", [(None, None), ("", None), ("40m", "40m"), (WIDE, WIDE)])
def test_good_calibration_names(value, kept):
    assert check_calibrated(value, APP) == kept


def test_inside_hf_wide_still_suggests_the_bands_own_calibration():
    out = tune(calibrated=True, cal_for=WIDE)
    assert ("Calibration: HF wide covers 40m, but its points are 0.522 MHz apart. For the most accurate numbers, "
            "recalibrate for 40m.") in out
    assert "Not calibrated here" not in out
