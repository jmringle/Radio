"""Distance-to-fault: where along a cable the signal echoes back (docs/plans/distance-to-fault.md).

An echo from distance d (one way) turns the reading's phase by 4 pi f d / (VF c) at frequency f. Adding up
every reading with that turn undone lines up the echoes from d and nothing else: an inverse Fourier
transform of S11 (band-pass mode). A Hann window first tapers the sweep's ends, so a strong echo doesn't
show false ones beside it (its sidelobes sit about 31 dB down).
"""

import cmath
import math
from dataclasses import dataclass

from dipstick.cable import C
from dipstick.s11 import Reading

GRID = 401  # distances plotted, from 0 to the longest cable the sweep was planned for
BELOW_BIGGEST_DB = 25  # echoes listed: at most this far under the biggest (above the window's sidelobes)
FLOOR_DB = -45  # and above this
MOST = 5
NANOVNA_END = "at the NanoVNA end (its connector and any adapter)"
FAR_END = "the far end"
PARTWAY = "partway along: a connector, adapter, kink or damage?"


@dataclass(frozen=True)
class Echo:
    distance_m: float
    level_db: float  # 0 dB: all of the signal came back from there
    label: str


@dataclass(frozen=True)
class Reflections:
    distances_m: list[float]
    levels_db: list[float]
    echoes: list[Echo]  # biggest first
    resolution_m: float  # echoes closer together than this merge into one


def reflections(readings: list[Reading], vf: float, max_length_m: float, end_m: float | None = None) -> Reflections:
    """Echo level against distance, and the biggest echoes. `end_m`: the cable's measured length, if known,
    to name the far end's echo."""
    if len(readings) < 2:
        raise ValueError("Distance-to-fault needs at least 2 readings")
    if not (math.isfinite(vf) and 0 < vf <= 1):
        raise ValueError(f"Velocity factor must be above 0 and at most 1, got {vf}")
    n = len(readings)
    window = [0.5 * (1 - math.cos(2 * math.pi * k / (n - 1))) for k in range(n)]
    total = sum(window)
    speed = vf * C
    distances = [max_length_m * i / (GRID - 1) for i in range(GRID)]
    levels = []
    for d in distances:
        turn = 4 * math.pi * d / speed
        h = sum(w * r.s11 * cmath.exp(1j * turn * r.hz) for w, r in zip(window, readings)) / total
        levels.append(20 * math.log10(max(abs(h), 1e-9)))
    resolution = speed / (readings[-1].hz - readings[0].hz)  # the Hann window's width at -6 dB
    peaks = [i for i in range(GRID) if (i == 0 or levels[i] > levels[i - 1]) and (i == GRID - 1 or levels[i] >= levels[i + 1])]
    biggest = max(levels)
    kept = sorted((i for i in peaks if levels[i] >= max(biggest - BELOW_BIGGEST_DB, FLOOR_DB)), key=lambda i: -levels[i])
    echoes = [Echo(distances[i], levels[i], _label(distances[i], end_m, resolution)) for i in kept[:MOST]]
    return Reflections(distances, levels, echoes, resolution)


def _label(d: float, end_m: float | None, resolution: float) -> str:
    if end_m is not None and abs(d - end_m) <= resolution:
        return FAR_END
    if d <= resolution:
        return NANOVNA_END
    return PARTWAY
