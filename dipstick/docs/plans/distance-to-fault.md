# Plan: distance-to-fault in the cable check

Status: user chose 2026-12-06: inside the cable check, from its own sweep (no second sweep). Items marked
**(my call)** are mine, open to veto.

## Why

The cable check gives the length, the far end and the loss, but not where along the cable something
reflects. A bad connector, an adapter, a kink or water shows up as an echo partway along. Turning the
sweep into echo strength against distance (an inverse Fourier transform of S11) shows where.

## How

- Band-pass time domain **(my call: simplest, and it works from the cable sweep's 1 MHz start;
  low-pass mode needs frequencies at exact multiples of the step)**: for each distance d,
  h(d) = sum over the sweep of w_k S11(f_k) e^(j 4 pi f_k d / (VF c)), divided by the sum of w_k, so an
  ideal open at the end of a lossless cable reads 0 dB.
- Hann window **(my call: its sidelobes sit about 31 dB under a peak, so a strong far end doesn't
  invent echoes beside it)**.
- Distances from 0 to the longest cable the sweep was planned for (`--max-length` / Longest cable).
- Resolution, said in the report: about 2 x VF c / (2 x sweep span) (the Hann window's width at -6 dB).
  With the default 50 m plan at VF 0.66: about 2.5 m.
- The velocity factor: the one given, or the one measured from a given length. With neither (a matched
  end with only a length given), no distances: the report says to give the velocity factor.

## Acceptance criteria

1. The cable report gets a **Reflections along the cable** section: the biggest echoes, at most 5, each
   with its distance (m and ft) and level in dB, biggest first.
2. An echo is listed if it's a local peak at most 25 dB under the biggest **(my call: above the window's
   sidelobes)** and above -45 dB (well above the noise of a 101-point sweep, my judgement).
3. Labels: the echo nearest the measured length (within the resolution) is "the far end"; one within the
   resolution of 0 m is "at the NanoVNA end (its connector and any adapter)"; any other is "partway along:
   a connector, adapter, kink or damage?".
4. A matched far end (a load) with a velocity factor given still gets the section: there, any echo is a
   fault, and the report says so.
5. A plot: echo level (dB, 0 to -60) against distance (m), with the listed echoes marked. The app's Cable tab
   shows it beside the Smith chart; the command saves it as an SVG in --out, named from the time.
6. The report states the resolution and that echo levels depend on the calibration over the sweep's range
   while distances depend mainly on the velocity factor.
7. Nothing new is sent to the NanoVNA: same sweep, same no-antenna gate (T5).

## Tests to write first

Made-up cables with known echoes (S11 = sum of reflection x e^(-j 4 pi f d / (VF c)) x loss): a single open
end found within the resolution; two echoes 3 resolutions apart both listed, biggest first; a weak echo
under the 25 dB limit not listed; the window's sidelobes not listed; a near-zero echo labeled as the
NanoVNA end; a matched end with a mid-cable fault; no velocity factor; the plot's marks and axis; the
command saving the SVG; the app answering the plot.
