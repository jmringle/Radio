"""One band measurement, start to finish: check the request, sweep, summarize, explain, draw.

The command and the app both call this, so they can't drift apart. Everything that can be
checked without the NanoVNA is checked before connecting to it.
"""

import math
import re
from dataclasses import dataclass
from decimal import Decimal

from dipstick.analysis import Summary, summarize
from dipstick import balun
from dipstick.antenna import check as check_antenna
from dipstick.bands import BANDS, WIDE, band_containing, band_range, covers
from dipstick.device import DeviceError
from dipstick.cable import MAX_LENGTH_M, CableResult, analyze, sweep_for
from dipstick.fault import Reflections, reflections
from dipstick.plots import smith_svg, swr_svg
from dipstick.report import FOOT, bands_summary, cable_report, choke_report, loss_report, report_parts, transformer_report
from dipstick.s11 import Z0, Reading
from dipstick.scan import MAX_POINTS, calibration_status, scan, scan_s21, thru_calibrated

_MHZ = re.compile(r"[0-9]+(\.[0-9]{1,6})?")
_LENGTH = re.compile(r'([0-9]*\.?[0-9]+) ?(ft|m|in|inch|inches|")?', re.IGNORECASE)  # ".6" is 0.6 m; 6" is 6 inches; 6FT too
_UNITS = {None: 1, "m": 1, "ft": FOOT, "in": FOOT / 12, "inch": FOOT / 12, "inches": FOOT / 12, '"': FOOT / 12}
_VF = re.compile(r"[0-9]*\.?[0-9]+")
_OHMS = re.compile(r"([0-9]*\.?[0-9]+) ?(k)? ?(ohms?)?", re.IGNORECASE)  # 2450, 2.45k, 2450 ohms

# What each setting is called where the person typed it, so an error names the right thing:
# the command's options, or the app's fields.
COMMAND_NAMES = {"no_antenna": "run again with --no-antenna", "vf": "--vf", "length": "--length", "max_length": "--max-length",
                 "ratio": "--ratio", "resistor": "--resistor", "antenna_length": "--antenna-length",
                 "antenna": "--antenna", "main_band": "--main-band", "calibrated": "--calibrated"}
MAX_ANTENNA_M = 200  # a full-wave 160 m loop is about 165 m; anything longer is a typo


@dataclass(frozen=True)
class BandMeasurement:
    band: str
    readings: list[Reading]
    target_hz: int
    summary: Summary
    report: str  # the whole report (the command prints it): tune, a blank line, detail
    tune: str  # what you act on (the app shows it)
    detail: str  # everything else (the app's More detail)
    swr_svg: str
    smith_svg: str


def band_for_target(target: str | None) -> str:
    """The band to sweep when only a target frequency is given."""
    if target is None or not target.strip():
        raise ValueError("Choose a band, or type a target frequency")
    hz = _mhz(target.strip())
    band = band_containing(hz)
    if band is None:
        raise ValueError(f"{target.strip()} MHz isn't in an amateur band dipstick can sweep")
    return band


def check_band(band: str, target: str | None, points: int) -> tuple[int, int, int]:
    """Start, stop and target in Hz, or ValueError saying what's wrong."""
    start, stop = band_range(band)
    if not 2 <= points <= MAX_POINTS:
        raise ValueError(f"Points must be 2 to {MAX_POINTS}, got {points}")
    return start, stop, _target(target, start, stop)


def measure_band(band: str, target: str | None, points: int, connect, port: str | None = None,
                 calibrated_for=None, antenna_length: str | None = None,
                 names: dict[str, str] = COMMAND_NAMES, antenna_type=None, main_band=None) -> BandMeasurement:
    """`calibrated_for`: what the NanoVNA is calibrated for, as the person said (a band, WIDE, or None:
    unknown); the NanoVNA can't report it (docs/plans/calibration-range.md).
    `antenna_length`: the antenna's length as typed (optional), for the trim in inches.
    `antenna_type`, `main_band`: what kind of antenna it is (optional; see antenna.py)."""
    start, stop, target_hz = check_band(band, target, points)
    name = names["antenna_length"]
    length_m, antenna = _antenna_inputs(antenna_length, antenna_type, main_band, names)
    calibrated_for = check_calibrated(calibrated_for, names)
    nano = connect(port)
    try:
        readings = scan(nano, start, stop, points)
    finally:
        nano.close()
    summary = summarize(readings, target_hz=target_hz)
    tune, detail = report_parts(summary, band, calibrated=covers(calibrated_for, band), length_m=length_m,
                                length_name=name, antenna=antenna, cal_for=calibrated_for,
                                cal_name=names["calibrated"])
    return BandMeasurement(band, readings, target_hz, summary, tune + "\n" + detail, tune, detail,
                           swr_svg(readings, band, target_hz=target_hz), smith_svg(readings))


def check_calibrated(value, names: dict[str, str] = COMMAND_NAMES) -> str | None:
    """What the person says the NanoVNA is calibrated for: a band's name or WIDE; None or empty: not set."""
    if value is None or value == "":
        return None
    if isinstance(value, str) and (value in BANDS or value == WIDE):
        return value
    raise ValueError(f"{names['calibrated']} must be a band ({', '.join(BANDS)}) or HF wide, got {shown(value)}")


def _antenna_inputs(antenna_length, antenna_type, main_band, names: dict[str, str]):
    """The antenna's length in meters (or None) and its type, or ValueError saying what's wrong."""
    name = names["antenna_length"]
    length_m = _given(antenna_length, name)
    length_m = None if length_m is None else _length(length_m, name, MAX_ANTENNA_M)
    return length_m, check_antenna(antenna_type, main_band, length_m, names)


HF = ("160m", "80m", "40m", "30m", "20m", "17m", "15m", "12m", "10m")  # `hf`: 60 m is channels, not a band
SECONDS_PER_BAND = 1.5  # about, on the user's NanoVNA-H at 101 points


def check_bands(bands) -> list[str]:
    """The bands to sweep, in order, from what was given (several band names, or `hf` alone), or
    ValueError saying what's wrong. One band, or one frequency, is the single-band run's business."""
    if not isinstance(bands, list) or not all(isinstance(b, str) for b in bands):
        raise ValueError("Bands must be a list of band names")
    if "hf" in bands:
        if bands != ["hf"]:
            raise ValueError("Give hf alone (it's every HF band), or list the bands you want")
        return list(HF)
    seen = set()
    for band in bands:
        if band not in BANDS:
            if _MHZ.fullmatch(band):
                raise ValueError("Give bands or one frequency, not both")
            raise ValueError(f"{shown(band)} isn't a band; choose from {', '.join(BANDS)}, or hf")
        if band in seen:
            raise ValueError(f"{band} is given twice")
        seen.add(band)
    return bands


@dataclass(frozen=True)
class BandsMeasurement:
    measured: list[BandMeasurement]  # in the order swept
    failed: tuple[str, str] | None  # (band, what went wrong) if the run stopped partway
    summary: str  # one line per band, before the bands' own reports


def measure_bands(bands: list[str], points: int, connect, port: str | None = None, calibrated_for=None,
                  antenna_length: str | None = None, names: dict[str, str] = COMMAND_NAMES,
                  antenna_type=None, main_band=None, should_stop=lambda: False) -> BandsMeasurement:
    """Several one-band scans, each inside its band, with the NanoVNA's settings put back after each.
    Everything is checked before connecting. A failure partway keeps the bands already measured (and
    stops there); a failure on the first band is raised, as for one band. `should_stop` is asked
    between bands (the app's Stop), so a band is never cut off halfway."""
    bands = check_bands(bands)
    for band in bands:
        check_band(band, None, points)
    _, antenna = _antenna_inputs(antenna_length, antenna_type, main_band, names)
    calibrated_for = check_calibrated(calibrated_for, names)
    measured, failed = [], None
    for band in bands:
        if measured and should_stop():
            failed = (band, "you pressed Stop")
            break
        try:
            measured.append(measure_band(band, None, points, connect, port, calibrated_for=calibrated_for,
                                         antenna_length=antenna_length, names=names,
                                         antenna_type=antenna_type, main_band=main_band))
        except DeviceError as error:
            if not measured:
                raise
            failed = (band, str(error))
            break
    summary = bands_summary([(m.band, m.summary) for m in measured], len(bands), failed,
                            antenna=antenna, cal_for=calibrated_for, cal_name=names["calibrated"])
    return BandsMeasurement(measured, failed, summary)


@dataclass(frozen=True)
class CableMeasurement:
    readings: list[Reading]
    result: CableResult
    report: str
    faults: Reflections | None = None  # where it echoes, when a velocity factor places the echoes


def measure_cable(no_antenna: bool, vf: str | None, length: str | None, max_length: str, connect,
                  port: str | None = None, names: dict[str, str] = COMMAND_NAMES) -> CableMeasurement:
    """Length (or velocity factor), far end and loss of a coax cable. The sweep goes far outside
    the ham bands, so it runs only when no_antenna is exactly True (T5). Settings arrive as text."""
    if no_antenna is not True:
        raise ValueError("The cable check sweeps 1 to 200 MHz, outside the ham bands. Disconnect any antenna, leave "
                         f"the cable's far end open or shorted, then {names['no_antenna']}.")
    vf, length = _given(vf, names["vf"]), _given(length, names["length"])
    if (vf is None) == (length is None):
        raise ValueError(f"Give {names['vf']} or {names['length']} (one of them)")
    vf = _vf(vf, names["vf"]) if vf is not None else None
    length = _length(length, names["length"]) if length is not None else None
    max_length = _length(_given(max_length, names["max_length"]) or "", names["max_length"])
    start, stop, points = sweep_for(max_length_m=max_length, vf=vf)
    nano = connect(port)
    try:
        readings = scan(nano, start, stop, points, no_antenna=True)
    finally:
        nano.close()
    result = analyze(readings, vf=vf, length_m=length)
    known_vf = result.vf if result.vf is not None else vf  # a matched end measures none: only a given one
    faults = None if known_vf is None else reflections(readings, known_vf, max_length, end_m=result.length_m)
    report = cable_report(result, start, stop, points, max_length, names["max_length"], faults, names["vf"])
    return CableMeasurement(readings, result, report, faults)


@dataclass(frozen=True)
class TransformerMeasurement:
    readings: list[Reading]
    result: balun.TransformerResult
    report: str
    swr_svg: str


def measure_transformer(no_antenna: bool, ratio: str, resistor: str | None, connect, port: str | None = None,
                        names: dict[str, str] = COMMAND_NAMES, calibrated: bool = False) -> TransformerMeasurement:
    """An unun's or voltage balun's match on each band, with a resistor on its output. The sweep goes
    far outside the ham bands, so it runs only when no_antenna is exactly True (T5). `resistor`: the
    ohms used, as text (None or empty: 50 x the ratio). `calibrated`: calibrated over the sweep here."""
    if no_antenna is not True:
        raise ValueError(f"The transformer test sweeps {balun.START_HZ / 1e6:g} to {balun.STOP_HZ / 1e6:g} MHz, "
                         "outside the ham bands. Take the antenna wire off the transformer, put the resistor on "
                         f"its output, then {names['no_antenna']}.")
    if not isinstance(ratio, str) or ratio not in balun.RATIOS:
        raise ValueError(f"{names['ratio']} must be one of {', '.join(balun.RATIOS)}, got {shown(ratio)}")
    ohms = _resistor(_given(resistor, names["resistor"]), ratio, names["resistor"])
    nano = connect(port)
    try:
        readings = scan(nano, balun.START_HZ, balun.STOP_HZ, balun.POINTS, no_antenna=True)
    finally:
        nano.close()
    result = balun.analyze_transformer(readings, ratio, ohms)
    return TransformerMeasurement(readings, result, transformer_report(result, calibrated=calibrated),
                                  swr_svg(readings, f"{ratio} transformer", ham_bands=True))


@dataclass(frozen=True)
class ChokeMeasurement:
    throughs: list
    result: balun.ChokeResult
    report: str


def measure_choke(no_antenna: bool, connect, port: str | None = None, names: dict[str, str] = COMMAND_NAMES,
                  calibrated: bool = False) -> ChokeMeasurement:
    """A current balun's choking on each band, in series between CH0 and CH1. Wide, like the
    transformer test, so only when no_antenna is exactly True (T5). `calibrated`: calibrated with
    both ports over the sweep here. The NanoVNA's own status says whether S21 is corrected at all."""
    throughs, thru = _two_port_sweep(no_antenna, connect, port, names, "The choke test", "the choke")
    result = balun.analyze_choke(throughs)
    return ChokeMeasurement(throughs, result, choke_report(result, calibrated=calibrated, thru=thru))


@dataclass(frozen=True)
class LossMeasurement:
    throughs: list
    result: balun.LossResult
    report: str


def measure_loss(no_antenna: bool, connection: str, connect, port: str | None = None,
                 names: dict[str, str] = COMMAND_NAMES, calibrated: bool = False) -> LossMeasurement:
    """Through loss on each band: one item between CH0 and CH1 ("direct"), or two identical
    transformers back to back ("back-to-back"). Gated and calibrated as for measure_choke."""
    if connection not in balun.CONNECTIONS:
        raise ValueError(f"The connection must be direct or back-to-back, got {shown(connection)}")
    throughs, thru = _two_port_sweep(no_antenna, connect, port, names, "The through-loss test", "it")
    result = balun.analyze_loss(throughs, connection)
    return LossMeasurement(throughs, result, loss_report(result, calibrated=calibrated, thru=thru))


def _two_port_sweep(no_antenna, connect, port, names, test: str, item: str) -> tuple[list, bool]:
    """S21 over the wide sweep, and whether the NanoVNA's calibration includes a thru."""
    if no_antenna is not True:
        raise ValueError(f"{test} sweeps {balun.START_HZ / 1e6:g} to {balun.STOP_HZ / 1e6:g} MHz, "
                         f"outside the ham bands. Take {item} off the antenna, wire it between CH0 and CH1, "
                         f"then {names['no_antenna']}.")
    nano = connect(port)
    try:
        thru = thru_calibrated(calibration_status(nano))
        return scan_s21(nano, balun.START_HZ, balun.STOP_HZ, balun.POINTS, no_antenna=True), thru
    finally:
        nano.close()


def _resistor(text: str | None, ratio: str, name: str) -> float:
    """Ohms, close enough to 50 x the ratio that the test still says something about the transformer."""
    best = Z0 * balun.RATIOS[ratio]
    if text is None:
        return best
    match = _OHMS.fullmatch(text)
    if not match:
        raise ValueError(f"{name} must be ohms like {best:g} or {best / 1000:g}k, got {shown(text)}")
    ohms = float(match.group(1)) * (1000 if match.group(2) else 1)
    if not (ohms > 0 and balun.ideal_swr(ratio, ohms) <= balun.MAX_IDEAL_SWR):
        low, high = best / balun.MAX_IDEAL_SWR, best * balun.MAX_IDEAL_SWR
        raise ValueError(f"With a {ratio}, {name} must be close to {best:g} ohms ({math.ceil(low):g} to "
                         f"{math.floor(high):g}), got {shown(text)}")
    return ohms


def _cut(text: str, limit: int = 40) -> str:
    """Typed text for a message, cut short when someone pastes a wall of it (QA 2026-11-16)."""
    return text if len(text) <= limit else text[:limit] + "…"


def shown(value) -> str:
    """A value echoed in a message, quoted like repr() and cut short if it's long text."""
    return repr(_cut(value)) if isinstance(value, str) else repr(value)


def _given(text, name: str) -> str | None:
    """Text, or None when left empty. The app's page sends text; anything else is refused."""
    if text is None:
        return None
    if not isinstance(text, str):
        raise ValueError(f"{name} must be typed as text, got {shown(text)}")
    return text.strip() or None


def _vf(text: str, name: str) -> float:
    vf = float(text) if _VF.fullmatch(text) else math.nan
    if not 0 < vf <= 1:  # also false for nan
        raise ValueError(f"{name} must be a velocity factor above 0 and at most 1, like 0.66; got {shown(text)}")
    return vf


def _length(text: str, name: str, maximum: float = MAX_LENGTH_M) -> float:
    match = _LENGTH.fullmatch(text)
    if not match:
        raise ValueError(f"{name} must be a length like 15.2 (meters), 50ft or 6in, got {shown(text)}")
    meters = float(match.group(1)) * _UNITS[match.group(2) and match.group(2).lower()]
    if not 0 < meters <= maximum:
        raise ValueError(f"{name} must be above 0 and at most {maximum:g} m, got {shown(text)}")
    return meters


def _target(text: str | None, start: int, stop: int) -> int:
    if text is None or not text.strip():
        return (start + stop) // 2
    text = text.strip()
    hz = _mhz(text)
    if not start <= hz <= stop:
        raise ValueError(f"The target {_cut(text)} MHz is outside the band ({start / 1e6:g}-{stop / 1e6:g} MHz)")
    return hz


def _mhz(text: str) -> int:
    if not _MHZ.fullmatch(text):
        raise ValueError(f"The target must be a frequency in MHz like 7.074, got {shown(text)}")
    return int(Decimal(text) * 1_000_000)
