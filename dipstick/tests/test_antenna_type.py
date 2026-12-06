"""Antenna type (docs/plans/antenna-type.md): trim advice by type, and where it should be resonant."""

import pytest

from test_analysis import antenna

from dipstick.analysis import summarize
from dipstick.antenna import Antenna, check, resonances
from dipstick.report import report_parts

FT = 0.3048
APP = {"antenna": "Antenna type", "main_band": "Main band", "antenna_length": "Antenna length"}


def tune_detail(f0, half_width=60_000, start=7_000_000, stop=7_300_000, target=None, band="40m",
                kind=None, main_band=None, length_m=None, **kwargs):
    readings = antenna(f0, half_width, start=start, stop=stop, **kwargs)
    s = summarize(readings, target_hz=target or (start + stop) // 2)
    return report_parts(s, band, length_m=length_m, antenna=Antenna(kind, main_band))


TEN = dict(start=28_000_000, stop=29_700_000, band="10m")


# --- Not set: exactly today's report ------------------------------------------------------------------

@pytest.mark.parametrize("f0, half_width", [(7_051_000, 60_000), (6_900_000, 200_000), (7_600_000, 1_200_000)])
def test_not_set_is_todays_report(f0, half_width):
    s = summarize(antenna(f0, half_width), target_hz=7_150_000)
    assert report_parts(s, "40m", antenna=Antenna()) == report_parts(s, "40m")


# --- trim advice by type --------------------------------------------------------------------------------

def test_dipole_splits_the_trim_between_both_ends():
    tune, _ = tune_detail(7_051_000, kind="dipole")
    assert "Shorten the antenna about 1.4% (about 11 in / 28 cm: 5.5 in / 14 cm off each end)" in tune
    assert "a half-wave dipole (about 66.4 ft" in tune


def test_efhw_on_its_main_band_trims_the_far_end():
    tune, _ = tune_detail(7_051_000, kind="efhw", main_band="40m")
    assert "Shorten the antenna about 1.4% (about 11 in / 28 cm, all off the far end)" in tune
    assert "each end" not in tune


def test_efhw_on_a_harmonic_never_gets_a_trim_amount():
    tune, _ = tune_detail(29_000_000, half_width=600_000, kind="efhw", main_band="40m", **TEN)  # a clear dip off target
    assert "Shorten" not in tune and "Lengthen" not in tune and " in /" not in tune
    assert "10m is a higher band for an end-fed cut for 40m: trim it only on 40m" in tune
    assert "trimming moves every band" in tune


def test_efhw_on_a_harmonic_with_a_gentle_slope_says_the_harmonic_words():
    tune, _ = tune_detail(31_000_000, half_width=3_000_000, r=96, kind="efhw", main_band="40m", **TEN)
    assert "trim it only on 40m" in tune and "slopes gently" in tune


def test_efhw_below_its_main_band_is_not_expected_to_match():
    tune, _ = tune_detail(7_150_000, kind="efhw", main_band="20m", r=400)
    assert "below its main band (20m)" in tune and "Shorten" not in tune and "No trim needed" not in tune


def test_vertical_takes_the_whole_trim_off_the_top_of_a_quarter_wave():
    tune, _ = tune_detail(7_051_000, kind="vertical")
    assert "Shorten the antenna about 1.4% (about 5.5 in / 14 cm, all off the top)" in tune
    assert "a quarter-wave vertical (about 33.2 ft" in tune and "234" in tune


def test_fixed_gets_no_trim_and_no_how_to_trim():
    tune, detail = tune_detail(7_051_000, kind="fixed")
    assert "Shorten" not in tune and "How trimming works" not in detail
    assert "A fixed antenna can't be trimmed: its best match is at 7.051 MHz" in tune


def test_fixed_past_an_edge_says_made_for_other_frequencies():
    tune, _ = tune_detail(6_900_000, half_width=200_000, kind="fixed")
    assert "best match is below the band" in tune and "made for other frequencies" in tune


def test_fixed_on_target_needs_nothing():
    tune, _ = tune_detail(7_150_000, kind="fixed")
    assert "No trim needed" in tune or "matches here" in tune
    assert "can't be trimmed" not in tune


def test_gentle_beats_trim_amounts_for_a_dipole():
    tune, _ = tune_detail(7_600_000, half_width=700_000, r=96, kind="dipole")
    assert "slopes gently" in tune and "Lengthen" not in tune


# --- where it should be resonant ------------------------------------------------------------------------

def test_efhw_harmonics_from_its_main_band():
    found = resonances(Antenna("efhw", "40m"), None)
    assert [round(hz / 1e6, 2) for hz, _ in found] == [7.15, 14.3, 21.45, 28.6]
    assert [band for _, band in found] == ["40m", "20m", "15m", "10m"]


def test_efhw_harmonics_from_a_length_and_between_bands():
    found = resonances(Antenna("efhw", "40m"), 68 * FT)  # 468 / 68 = 6.88 MHz
    assert [round(hz / 1e6, 2) for hz, _ in found] == [6.88, 13.76, 20.65, 27.53]
    assert all(band is None for _, band in found)


def test_dipole_and_vertical_list_odd_multiples():
    assert [round(hz / 1e6, 2) for hz, _ in resonances(Antenna("dipole"), 66 * FT)] == [7.09, 21.27]
    assert [round(hz / 1e6, 2) for hz, _ in resonances(Antenna("vertical"), 33 * FT)] == [7.09, 21.27]


def test_multiples_stop_at_30_mhz():
    found = resonances(Antenna("efhw", "20m"), None)  # 14.175: 2 x = 28.35, 3 x = 42.5 is over 30
    assert [band for _, band in found] == ["20m", "10m"]


def test_a_vhf_antenna_gets_only_its_fundamental():
    assert len(resonances(Antenna("dipole"), 1.0)) == 1  # 468 / 3.28 ft = 142.7 MHz


def test_no_estimate_without_what_it_needs():
    assert resonances(Antenna("dipole"), None) == []
    assert resonances(Antenna("vertical"), None) == []
    assert resonances(Antenna("fixed"), 1.0) == []
    assert resonances(Antenna(), 20.0) == []


def test_not_resonant_here_puts_the_estimate_in_tune():
    tune, detail = tune_detail(31_000_000, half_width=3_000_000, r=96, kind="efhw", main_band="40m", **TEN)  # gentle
    assert "Where it should be resonant (rule of thumb): 7.150 MHz (40m), 14.300 MHz (20m), 21.450 MHz (15m), " \
           "28.600 MHz (10m)" in tune
    assert "Where it should be resonant" not in detail
    assert "rule of thumb" in tune and "sweep those bands" in tune


def test_a_clear_dip_puts_the_estimate_in_detail():
    tune, detail = tune_detail(7_051_000, kind="dipole", length_m=66 * FT)
    assert "Where it should be resonant" not in tune
    assert "Where it should be resonant (rule of thumb): 7.091 MHz (40m), 21.273 MHz (15m)" in detail


def test_between_bands_is_said():
    tune, _ = tune_detail(6_900_000, half_width=200_000, kind="dipole", length_m=68 * FT)
    assert "6.882 MHz (between bands)" in tune


def test_a_dipole_with_no_length_says_to_give_it():
    tune, _ = tune_detail(6_900_000, half_width=200_000, kind="dipole")
    assert "give its length to estimate where it's resonant" in tune


# --- refused before connecting ------------------------------------------------------------------------

@pytest.mark.parametrize("kind, main_band, length_m, words", [
    ("yagi", None, None, "Antenna type must be one of: dipole, efhw, vertical, fixed"),
    (7, None, None, "Antenna type must be one of"),
    ("dipole", "40m", None, "Main band is only for an end-fed half-wave (efhw)"),
    ("efhw", None, None, "An end-fed half-wave needs its main band"),
    ("efhw", "41m", None, "Main band must be one of: 160m"),
    ("efhw", ["40m"], None, "Main band must be one of"),
    (None, "40m", None, "Main band is only for an end-fed half-wave (efhw)"),
    ("fixed", None, 2.0, "A fixed antenna can't be trimmed, so its length isn't used: leave Antenna length empty"),
])
def test_bad_settings_are_refused(kind, main_band, length_m, words):
    with pytest.raises(ValueError, match=words.replace("(", r"\(").replace(")", r"\)")):
        check(kind, main_band, length_m, APP)


def test_the_command_names_its_options():
    with pytest.raises(ValueError, match="--antenna must be one of"):
        check("yagi", None, None)
    with pytest.raises(ValueError, match="--main-band is only for"):
        check("dipole", "40m", None)


def test_long_typed_values_are_cut_short():
    with pytest.raises(ValueError) as error:
        check("x" * 500, None, None)
    assert len(str(error.value)) < 200


def test_good_settings_pass():
    assert check(None, None, None) == Antenna()
    assert check("", "", None) == Antenna()  # the page's "Not set"
    assert check("efhw", "40m", None) == Antenna("efhw", "40m")
    assert check("fixed", None, None) == Antenna("fixed")


def test_an_efhw_on_its_main_band_with_no_length_gets_no_circular_estimate():
    tune, detail = tune_detail(7_150_000, half_width=5_000_000, r=250, kind="efhw", main_band="40m")  # flat
    assert "Where it should be resonant" not in tune + detail


def test_the_estimate_says_where_it_came_from():
    tune, _ = tune_detail(31_000_000, half_width=3_000_000, r=96, kind="efhw", main_band="40m", **TEN)
    assert "  Assuming it's resonant in the middle of 40m, the band it was cut for." in tune
    tune, _ = tune_detail(31_000_000, half_width=3_000_000, r=96, kind="efhw", main_band="40m", length_m=66 * FT, **TEN)
    assert "  From its type and the length you gave." in tune


# --- a match where an end-fed can't match (2026-12-06): the user's 40 m EFHW read 1.72 on 160 m -------

def test_a_low_swr_below_an_efhws_main_band_is_called_suspicious():
    tune, _ = tune_detail(1_900_000, half_width=400_000, start=1_800_000, stop=2_000_000, band="160m",
                          kind="efhw", main_band="40m")
    assert "160m reads SWR 1.00, but an end-fed cut for 40m can't match here" in tune
    assert "usually means the power is going into loss" in tune and "1. The coax" in tune


def test_a_high_swr_below_the_main_band_is_just_not_expected():
    tune, _ = tune_detail(1_900_000, half_width=400_000, start=1_800_000, stop=2_000_000, band="160m",
                          kind="efhw", main_band="40m", r=400)  # SWR 8
    assert "isn't expected to match" in tune and "can't match here" not in tune



def test_a_fixed_antenna_matched_across_the_band_isnt_made_for_other_frequencies():
    tune, _ = tune_detail(7_600_000, half_width=1_200_000, kind="fixed")
    assert "No trim needed: SWR stays between" in tune and "other frequencies" not in tune


def test_matched_across_the_band_keeps_the_estimate_in_detail():
    tune, detail = tune_detail(7_600_000, half_width=1_200_000, kind="dipole", length_m=66 * FT)
    assert "Where it should be resonant" not in tune and "Where it should be resonant" in detail


# --- an end-fed's counterpoise is usually the coax (2026-12-06) ---------------------------------------

def test_an_efhw_checklist_explains_the_coax_as_its_counterpoise():
    tune, _ = tune_detail(7_150_000, half_width=20_000, r=150, kind="efhw", main_band="40m")  # shallow dip
    assert "3. The coax as counterpoise:" in tune and "3. The counterpoise or ground" not in tune
    assert "Move the coax" in tune and "choke" in tune
    assert tune.index("2. The balun") < tune.index("3. The coax as counterpoise")


def test_a_flat_efhw_sweep_gets_it_too():
    tune, _ = tune_detail(7_150_000, half_width=5_000_000, r=250, kind="efhw", main_band="40m")
    assert "No clear dip" in tune and "3. The coax as counterpoise:" in tune


@pytest.mark.parametrize("kind", [None, "dipole", "vertical", "fixed"])
def test_other_types_keep_the_counterpoise_or_ground_step(kind):
    tune, _ = tune_detail(7_150_000, half_width=20_000, r=150, kind=kind, main_band=None)
    assert "3. The counterpoise or ground" in tune and "coax as counterpoise" not in tune
