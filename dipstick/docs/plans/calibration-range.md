# Plan: say when a band is outside the NanoVNA's calibration

Status: user chose "tell it + clearer words" 2026-12-06. Items marked **(my call)** are mine, open to veto.

## Why

On 2026-12-06 an All HF sweep ran on a 40 m calibration. Every band but 40 m was barely corrected, and
the report gave no sign of it (dipstick read 160 m's 1.72 as a loss problem). The NanoVNA can't say what
it's calibrated for: in the NanoVNA-H firmware (hugen79/NanoVNA-H master, main.c, read 2026-12-06) the
range is stored (`_cal_frequency0/1`) but no shell command prints it, `cal` prints only the steps done,
and outside the range `cal_interpolate` reuses the first or last calibration point. So the person tells
dipstick, and the words say plainly what an unknown or wrong calibration does.

## Interface

- Command: `--calibrated BAND` or `--calibrated hf-wide` (1.8 to 54 MHz, the app's HF wide), for band
  sweeps (one band or several). Not for `cable` or `balun`, which already have their own wording.
- App, Antenna tab: a **NanoVNA calibrated for** list (Not set, the bands, HF wide). When the app
  finishes a calibration, the list switches to that band; starting a new calibration sets it to Not set.
  Not remembered between launches **(my call: switching the NanoVNA off and on changes its calibration)**.
- The page's own "calibrated for X, not Y" note goes: Python's report now says it. The list is the only
  source: Python no longer guesses from its own memory of a calibration for band sweeps.

## Acceptance criteria

1. **Inside** (the band lies wholly inside the calibrated range): no calibration line in Tune, as after
   an app calibration today.
2. **Outside** (any part of the band outside it): Tune says "Not calibrated here: the NanoVNA is calibrated
   for 40m (7.000-7.300 MHz). Outside that range it corrects every reading with the numbers from the
   range's nearest edge, so these can be well off. Recalibrate for 10m before trusting them."
3. **Not set:** Tune says dipstick can't see what the NanoVNA is calibrated for (the NanoVNA doesn't
   report it), that readings outside the calibrated range can be well off, and to recalibrate for this
   band or name the calibration (`--calibrated` / NanoVNA calibrated for).
4. **Several bands:** the summary marks each band outside the calibration with `*` and ends with one
   line naming the calibration and saying the marked bands aren't calibrated **(my call: a mark, not a
   column)**. Not set: one line saying the calibration is unknown, as in 3.
5. HF wide covers every band from 160 m to 6 m (1.8-54 MHz); 2 m and up are outside it. Its 101 points are
   0.522 MHz apart, so a band inside it still gets a soft note to recalibrate for that band for the most
   accurate numbers (as the app already did after an HF wide calibration, 2026-11-17).
6. Refused before connecting: an unknown name (`--calibrated 41m`, or anything not text from the page),
   with one clear line naming the setting; long values cut short.
7. Not set gives the same report as today except the calibration line's words (existing tests change
   only there).

## Tests to write first

Inside, outside and partial overlap (a band that starts inside and ends outside); HF wide boundaries
(160 m and 6 m inside, 2 m outside); summary marks and line; the refusals; the app list switching after
a calibration and clearing at its open step; the page sending the list's value and no longer adding
its own note.
