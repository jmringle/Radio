"""What kind of antenna is on the coax (docs/plans/antenna-type.md), and where it should be resonant.

The type changes the trim advice: a dipole is trimmed at both ends, an end-fed half-wave (EFHW) at
its far end and only on its main band, a quarter-wave vertical at its top, and a fixed antenna not
at all. The resonance estimate is the usual rule of thumb, never a measurement.
"""

from dataclasses import dataclass

from dipstick.bands import BANDS, band_containing

TYPES = ("dipole", "efhw", "vertical", "fixed")
HALF_WAVE_FEET_MHZ = 468  # a half-wave wire is about 468 / MHz feet long (the usual rule of thumb)
QUARTER_WAVE_FEET_MHZ = 234  # a quarter-wave vertical: half that
FOOT = 0.3048
HF_TOP_HZ = 30_000_000  # multiples are listed up to here for an HF antenna; above it they're seldom used
NAMES = {"antenna": "--antenna", "main_band": "--main-band", "antenna_length": "--antenna-length"}


@dataclass(frozen=True)
class Antenna:
    kind: str | None = None  # one of TYPES, or None: not set (the report is as it always was)
    main_band: str | None = None  # an EFHW's band, the one it was cut for

    def role(self, band: str) -> str | None:
        """For an EFHW: "main", "higher" (a harmonic) or "below" its main band; None otherwise."""
        if self.kind != "efhw":
            return None
        if band == self.main_band:
            return "main"
        return "higher" if BANDS[band][0] > BANDS[self.main_band][1] else "below"


def check(kind, main_band, length_m: float | None, names: dict[str, str] = NAMES) -> Antenna:
    """The antenna as given, or ValueError saying what's wrong. Empty text means not set (the page's
    "Not set" and "Choose" options send "")."""
    kind = None if kind in (None, "") else kind
    main_band = None if main_band in (None, "") else main_band
    if kind is not None and not (isinstance(kind, str) and kind in TYPES):
        raise ValueError(f"{names['antenna']} must be one of: {', '.join(TYPES)} (got {_shown(kind)})")
    if main_band is not None and kind != "efhw":
        raise ValueError(f"{names['main_band']} is only for an end-fed half-wave (efhw)")
    if kind == "efhw" and main_band is None:
        raise ValueError(f"An end-fed half-wave needs its main band, the band it was cut for ({names['main_band']})")
    if main_band is not None and not (isinstance(main_band, str) and main_band in BANDS):
        raise ValueError(f"{names['main_band']} must be one of: {', '.join(BANDS)} (got {_shown(main_band)})")
    if kind == "fixed" and length_m is not None:
        raise ValueError(f"A fixed antenna can't be trimmed, so its length isn't used: leave {names['antenna_length']} empty")
    return Antenna(kind, main_band)


def resonances(antenna: Antenna, length_m: float | None) -> list[tuple[float, str | None]]:
    """Where it should be resonant, as (Hz, the amateur band it's in or None), by rule of thumb.
    An EFHW is used on every multiple (through its transformer); a dipole or vertical is low-impedance
    again at odd multiples. Multiples stop at 30 MHz for an HF antenna; a VHF one gets its fundamental."""
    if antenna.kind in ("dipole", "efhw") and length_m is not None:
        first = HALF_WAVE_FEET_MHZ / (length_m / FOOT) * 1e6
    elif antenna.kind == "vertical" and length_m is not None:
        first = QUARTER_WAVE_FEET_MHZ / (length_m / FOOT) * 1e6
    elif antenna.kind == "efhw":
        low, high = BANDS[antenna.main_band]
        first = (low + high) / 2
    else:
        return []
    steps = range(1, 1000) if antenna.kind == "efhw" else range(1, 1000, 2)
    found = []
    for n in steps:
        hz = first * n
        if n > 1 and hz > HF_TOP_HZ:
            break
        found.append((hz, band_containing(round(hz))))
        if first > HF_TOP_HZ:
            break
    return found


def _shown(value) -> str:
    """A value echoed in a message, cut short if someone pastes a wall of text."""
    return repr(value[:40] + "…" if isinstance(value, str) and len(value) > 40 else value)
