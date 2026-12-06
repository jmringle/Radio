# Plan: antenna type, and where it should be resonant

Status: user asked 2026-12-06 (after the EFHW on 10 m got "lengthen at least 2.9%"). Types and the
"both" approach to resonance chosen by the user; items marked **(my call)** are mine, open to veto.

## Why

The trim advice assumes a half-wave wire on its main band. That is wrong for an end-fed half-wave
(EFHW) on a higher band (trimming moves every band), for a quarter-wave vertical (half the length),
and for a fixed antenna (it can't be trimmed). And when an antenna isn't resonant in the band
swept, the report can't say where it is: dipstick never sweeps outside the bands with an antenna on.

## Interface

- Command: `--antenna dipole|efhw|vertical|fixed`, and `--main-band BAND` for an EFHW
  (`dipstick 10m --antenna efhw --main-band 40m`).
- App, Antenna tab: an **Antenna type** list (Not set, Dipole, End-fed half-wave, Vertical, Fixed)
  and a **Main band** list shown only for an end-fed. Not remembered between runs **(my call:
  the length isn't either)**.
- Not set means exactly today's report (every existing report test passes unchanged).

## Acceptance criteria

**Trim advice by type**
1. Dipole: length estimate 468 / MHz ft; trim split between both ends ("on each end").
2. EFHW on its main band: 468 / MHz ft; trim at the far end only.
3. EFHW on a higher band (a harmonic): never a trim amount. It says to trim only on the main band,
   because trimming moves every band, and gives the SWR as it is.
4. EFHW on a band below its main band: no trim; it says an end-fed isn't expected to match below
   its main band.
5. Vertical: length estimate 234 / MHz ft (a quarter wave); the whole trim comes off (or goes on)
   the top.
6. Fixed: no trim and no "how trimming works"; a best match off target (or past an edge) says it was
   made for other frequencies.
7. The gentle-slope rule (2026-12-06) still wins over trim amounts for every type except fixed,
   which says its own words.

**Where it should be resonant (a rule of thumb, never a measurement)**
8. With a type and a length: fundamental from 468 / ft (dipole, EFHW) or 234 / ft (vertical).
9. EFHW with no length: from the main band's middle.
10. Also listed, up to 30 MHz for an HF antenna **(my call)**: every multiple for an EFHW (it works
    on all of them through its transformer), odd multiples for a dipole or vertical (3 x is where
    each is low-impedance again). Each says which amateur band it falls in, or "between bands".
11. Labeled "rule of thumb": height, wire, ground and nearby objects move it, and real wires don't
    land exactly on the multiples. Points to a sweep of those bands to measure it.
12. Shown in Tune when the band has no usable dip here (flat, gentle slope, best at an edge);
    otherwise in More detail. No estimate for fixed, or for a dipole/vertical with no length (it
    says to give the length).

**Negative, boundary, abuse (checked before connecting)**
13. Unknown type, or a non-string from the page, is refused with one clear line naming the setting.
14. `--main-band` without `--antenna efhw`, `efhw` without a main band, or an unknown main band:
    refused.
15. `fixed` with a length: refused (its length isn't used) **(my call)**.
16. Long typed values are cut short in errors, as elsewhere.

## Tests to write first

Each criterion above as its own case; "Not set" byte-identical to today; harmonic list at the
30 MHz boundary; the app's Python refusing bad type/main-band values; page test that Main band shows
only for an end-fed and both values reach Python.
