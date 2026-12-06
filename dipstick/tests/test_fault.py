"""Distance-to-fault (docs/plans/distance-to-fault.md), from made-up cables whose echoes are known exactly.

A cable with echoes of size g at distance d (one way) has S11(f) = sum of g x e^(-j 4 pi f d / (VF c)):
the signal goes out d and back d at VF times the speed of light."""

import cmath
import math

import pytest

from dipstick.cable import C, sweep_for
from dipstick.fault import reflections
from dipstick.s11 import reading

VF = 0.66


def cable(echoes, vf=VF, max_length_m=50.0):
    """Readings over the cable check's own sweep plan; `echoes` is a list of (distance m, reflection)."""
    start, stop, points = sweep_for(max_length_m, vf)
    step = (stop - start) / (points - 1)
    out = []
    for i in range(points):
        hz = round(start + i * step)
        s11 = sum(g * cmath.exp(-4j * math.pi * hz * d / (vf * C)) for d, g in echoes)
        out.append(reading(hz, s11))
    return out


def test_an_open_end_is_found_within_the_resolution():
    r = reflections(cable([(14.35, 0.8)]), VF, 50.0, end_m=14.35)
    first = r.echoes[0]
    assert abs(first.distance_m - 14.35) < r.resolution_m / 2
    assert first.level_db == pytest.approx(20 * math.log10(0.8), abs=0.5)
    assert first.label == "the far end"


def test_resolution_follows_the_sweep_span():
    readings = cable([(14.35, 0.8)])
    span = readings[-1].hz - readings[0].hz
    r = reflections(readings, VF, 50.0)
    assert r.resolution_m == pytest.approx(2 * VF * C / (2 * span), rel=0.02)


def test_two_echoes_well_apart_are_both_listed_biggest_first():
    r = reflections(cable([(6.0, 0.2), (14.35, 0.7)]), VF, 50.0, end_m=14.35)  # 0.9 at most: physical
    assert [e.label for e in r.echoes[:2]] == ["the far end", "partway along: a connector, adapter, kink or damage?"]
    assert abs(r.echoes[1].distance_m - 6.0) < r.resolution_m / 2
    assert r.echoes[1].level_db == pytest.approx(20 * math.log10(0.2), abs=1.0)


def test_an_echo_more_than_25_db_under_the_biggest_isnt_listed():
    r = reflections(cable([(6.0, 0.03), (14.35, 0.8)]), VF, 50.0, end_m=14.35)  # 28.5 dB under
    assert len(r.echoes) == 1


def test_the_windows_sidelobes_arent_listed():
    r = reflections(cable([(14.35, 1.0)]), VF, 50.0, end_m=14.35)
    assert len(r.echoes) == 1


def test_an_echo_at_the_start_is_the_nanovna_end():
    r = reflections(cable([(0.0, 0.2), (14.35, 0.8)]), VF, 50.0, end_m=14.35)
    assert "at the NanoVNA end (its connector and any adapter)" in [e.label for e in r.echoes]


def test_a_matched_end_shows_only_the_fault():
    r = reflections(cable([(9.0, 0.1)]), VF, 50.0, end_m=None)  # a load at the end: nothing else echoes
    assert len(r.echoes) == 1 and abs(r.echoes[0].distance_m - 9.0) < r.resolution_m / 2
    assert r.echoes[0].label == "partway along: a connector, adapter, kink or damage?"


def test_nothing_at_all_lists_nothing():
    r = reflections(cable([(9.0, 0.001)]), VF, 50.0)  # -60 dB: under the -45 dB floor
    assert r.echoes == []


def test_at_most_five_echoes():
    echoes = [(d, 0.13) for d in (4.0, 10.0, 16.0, 22.0, 28.0, 34.0, 40.0)]  # 0.91 at most: physical
    assert len(reflections(cable(echoes), VF, 50.0).echoes) == 5


def test_distances_run_from_zero_to_the_longest_cable():
    r = reflections(cable([(14.35, 0.8)]), VF, 50.0)
    assert r.distances_m[0] == 0 and r.distances_m[-1] == pytest.approx(50.0)
    assert len(r.distances_m) == len(r.levels_db)


@pytest.mark.parametrize("vf", [0, -0.5, 1.5, math.nan, math.inf])
def test_a_bad_velocity_factor_is_refused(vf):
    with pytest.raises(ValueError):
        reflections(cable([(14.35, 0.8)]), vf, 50.0)


def test_fewer_than_two_readings_is_refused():
    with pytest.raises(ValueError):
        reflections(cable([(14.35, 0.8)])[:1], VF, 50.0)
