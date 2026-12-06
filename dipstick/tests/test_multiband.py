"""Multi-band sweep (docs/plans/multiband-and-compare.md, part A): several one-band scans in one run."""

import pytest
from fakes import FakeLink
from test_analysis import antenna
from test_cli import RESTORE, SETTINGS, in_a_temporary_folder, reply_for  # noqa: F401 (fixture)

from dipstick.bands import BANDS
from dipstick.cli import main
from dipstick.device import DeviceError, NanoVNA

HF = ["160m", "80m", "40m", "30m", "20m", "17m", "15m", "12m", "10m"]


def scan_command(band, points=101):
    start, stop = BANDS[band]
    return f"scan {start} {stop} {points} 3".encode()


def nano_for(band, f0, half_width, r=50.0, points=101):
    start, stop = BANDS[band]
    command = scan_command(band, points)
    readings = antenna(f0, half_width, start=start, stop=stop, points=points, r=r)
    link = FakeLink({b"sweep": SETTINGS, command: reply_for(command, readings), RESTORE: RESTORE + b"\r\nch> "})
    return NanoVNA(link), link


def run(capsys, argv, nanos):
    """`nanos`: what each connect() hands out, in order: a (NanoVNA, link) pair, or an exception."""
    opened, links = [], []

    def connect(port):
        opened.append(port)
        item = nanos[len(opened) - 1]
        if isinstance(item, Exception):
            raise item
        links.append(item[1])
        return item[0]

    code = main(argv, connect=connect)
    out, err = capsys.readouterr()
    return code, out, err, opened, links


def good(band, swr_r=50.0):
    """An antenna resonant mid-band with R = swr_r (SWR = R / 50 at resonance when R > 50)."""
    start, stop = BANDS[band]
    return nano_for(band, (start + stop) // 2, (stop - start), r=swr_r)


# --- happy path ------------------------------------------------------------------------------------

def test_each_band_is_scanned_in_the_order_given_and_put_back(capsys):
    nanos = [good("40m"), good("20m"), good("10m")]
    code, out, err, opened, links = run(capsys, ["40m", "20m", "10m"], nanos)
    assert code == 0 and len(opened) == 3
    for band, link in zip(["40m", "20m", "10m"], links):
        written = [w.rstrip(b"\r") for w in link.written]
        assert scan_command(band) in written and RESTORE in written  # its own scan, then settings restored
        assert link.closed


def test_the_summary_comes_first_one_line_per_band(capsys):
    nanos = [good("40m", 200), good("20m", 125), good("10m")]
    _, out, _, _, _ = run(capsys, ["40m", "20m", "10m"], nanos)
    lines = out.splitlines()
    assert lines[0] == ("3 bands: no tuner needed on 10m; within most built-in tuners on 20m; "
                        "needs a wide-range external tuner on 40m.")
    table = out[:out.index("40m: best match")]
    assert "Band" in table and "Best match" in table and "Tuner" in table
    row = next(l for l in lines if l.startswith("40m "))
    assert "7.150 MHz" in row and "4.00" in row and "none" in row and "needs a wide-range external tuner" in row
    row10 = next(l for l in lines if l.startswith("10m "))
    assert "the whole band" in row10 and "no tuner needed" in row10


def test_each_bands_full_report_follows_in_order(capsys):
    _, out, _, _, _ = run(capsys, ["40m", "20m"], [good("40m"), good("20m")])
    assert out.index("40m: best match") < out.index("20m: best match") < out.index("Plots:")
    assert out.count("What the NanoVNA measured") == 2


def test_two_plots_per_band(capsys, tmp_path):
    run(capsys, ["40m", "20m"], [good("40m"), good("20m")])
    names = sorted(p.name for p in (tmp_path / "output").glob("*.svg"))
    assert len(names) == 4 and sum(n.startswith("40m-") for n in names) == 2 and sum(n.startswith("20m-") for n in names) == 2


def test_the_summary_says_calibration_once_for_every_band(capsys):
    _, out, _, _, _ = run(capsys, ["40m", "20m"], [good("40m"), good("20m")])
    summary = out[:out.index("40m: best match")]
    assert summary.count("Calibration: unknown") == 1 and "(--calibrated)" in summary


def test_calibrated_marks_the_bands_outside_it(capsys):
    _, out, _, _, _ = run(capsys, ["40m", "20m", "--calibrated", "40m"], [good("40m"), good("20m")])
    summary = out[:out.index("40m: best match")]
    assert "\n20m*" in summary and "\n40m " in summary
    assert "Not calibrated here: the NanoVNA is calibrated for 40m" in out[out.index("20m: best match"):]


def test_calibrated_hf_wide_from_the_command(capsys):
    _, out, _, _, _ = run(capsys, ["40m", "20m", "--calibrated", "hf-wide"], [good("40m"), good("20m")])
    assert "which covers every band here" in out and "*" not in out[:out.index("40m: best match")]


def test_it_warns_how_long_it_takes(capsys):
    _, _, err, _, _ = run(capsys, ["40m", "20m"], [good("40m"), good("20m")])
    assert "Sweeping 2 bands, about 1.5 s each" in err


def test_hf_sweeps_every_hf_band(capsys):
    code, out, _, opened, links = run(capsys, ["hf"], [good(b) for b in HF])
    assert code == 0 and len(opened) == 9
    assert out.startswith("9 bands: no tuner needed on 160m, 80m, 40m, 30m, 20m, 17m, 15m, 12m and 10m.")


def test_a_band_with_nothing_connected_says_so_and_isnt_an_error(capsys):
    open_40m = nano_for("40m", 7_150_000, 1, r=1e9)  # SWR far over 10 everywhere
    code, out, _, _, _ = run(capsys, ["40m", "20m"], [open_40m, good("20m")])
    assert code == 0
    assert "nothing connected on 40m" in out.splitlines()[0]
    assert "40m " in out and "nothing connected" in next(l for l in out.splitlines() if l.startswith("40m "))


def test_the_antenna_type_applies_to_every_band(capsys):
    argv = ["40m", "10m", "--antenna", "efhw", "--main-band", "40m"]
    _, out, _, _, _ = run(capsys, argv, [good("40m"), nano_for("10m", 29_000_000, 600_000)])
    assert "10m is a higher band for an end-fed cut for 40m" in out


def test_one_band_is_exactly_as_before(capsys):
    _, out, err, _, _ = run(capsys, ["40m"], [good("40m")])
    assert out.startswith("40m: best match") and err == ""


# --- refused before connecting -----------------------------------------------------------------------

@pytest.mark.parametrize("argv, words", [
    (["40m", "40m"], "40m is given twice"),
    (["40m", "41m"], "'41m' isn't a band"),
    (["40m", "14.074"], "Give bands or one frequency, not both"),
    (["14.074", "7.074"], "Give bands or one frequency, not both"),
    (["40m", "20m", "--target", "7.074"], "--target is for one band"),
    (["hf", "6m"], "Give hf alone"),
    (["hf", "hf"], "Give hf alone"),
    (["40m", "20m", "--antenna", "efhw"], "needs its main band"),
    (["40m", "20m", "--antenna-length", "abc"], "must be a length like"),
    (["40m", "20m", "--points", "1"], "Points must be 2 to"),
    (["40m", "20m\rclearconfig"], "isn't a band"),
])
def test_a_bad_list_sends_nothing(capsys, argv, words):
    code, _, err, opened, _ = run(capsys, argv, [])
    assert code == 2 and words in err and opened == []


def test_a_long_bad_band_is_cut_short(capsys):
    _, _, err, _, _ = run(capsys, ["40m", "x" * 500], [])
    assert len(err) < 200


def test_all_fifteen_bands_are_allowed(capsys):
    code, _, _, opened, _ = run(capsys, list(BANDS), [good(b) for b in BANDS])
    assert code == 0 and len(opened) == 15


# --- failure partway: what was measured is still reported --------------------------------------------

def test_an_unplug_partway_reports_the_bands_done_and_exits_2(capsys):
    nanos = [good("40m"), DeviceError("The NanoVNA disconnected"), good("10m")]
    code, out, err, opened, _ = run(capsys, ["40m", "20m", "10m"], nanos)
    assert code == 2 and len(opened) == 2  # stops at the failure: 10m isn't tried
    assert "40m: best match" in out and "20m: best match" not in out
    assert "Stopped at 20m: The NanoVNA disconnected" in out
    assert out.splitlines()[0].startswith("1 of 3 bands measured")
    assert "dipstick: " in err  # the error line too, for scripts


def test_a_failure_on_the_first_band_is_just_the_error(capsys):
    code, out, err, _, _ = run(capsys, ["40m", "20m"], [DeviceError("No NanoVNA found")])
    assert code == 2 and out == "" and "No NanoVNA found" in err


def test_the_summary_flags_a_match_below_an_efhws_main_band(capsys):
    argv = ["160m", "40m", "--antenna", "efhw", "--main-band", "40m"]
    _, out, _, _, _ = run(capsys, argv, [good("160m"), good("40m")])
    first = out.splitlines()[0]
    assert "suspiciously low below its main band on 160m" in first and "no tuner needed on 40m" in first
    row = next(l for l in out.splitlines() if l.startswith("160m "))
    assert "suspiciously low: check for loss" in row
