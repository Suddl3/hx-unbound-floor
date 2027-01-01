# A fault in the stock stereo 3-Band Comp, fixed

In every builder mix (`NAM_3BAND_FIX=1`, `floor/stage_3band_fix.py`). `NAM_3BAND_FIX=0 build_floor2.py --mix ...` builds a mix with the block as in stock.

## The fault (stock 3.80.0)

- In each side's low band, two low-pass filters in a row follow **Lo X Freq**.
- In the stereo block's data (blob 393) one of the knob's links names the wrong filter: the right side's first one has two links, the left side's first
  one has none. The left one stays at 1000 Hz.
- So below 1000 Hz the left low band ends less steeply than the right one and reaches into the mids, with another phase.
- The mono block is right: there the same link goes to the low band's first filter.

## Measured on a Floor with stock 3.80.0 (2026-12-27)

The same pink noise into both sides, left minus right in dB, per octave. A dash: too quiet to compare.

| Low band alone (Mid Gain, Hi Gain -60 dB, thresholds 0) | 63 Hz | 125 | 250 | 500 | 1 kHz | 2 kHz |
|---|---|---|---|---|---|---|
| Lo X Freq 100 Hz | +0.8 | +4.1 | +12.7 | +22.1 | +17.8 | - |
| Lo X Freq 200 Hz | +0.1 | +0.7 | +3.9 | +12.5 | +20.8 | - |
| Lo X Freq 400 Hz (where it starts) | 0.0 | +0.1 | +0.7 | +3.8 | +10.9 | +15.0 |
| Lo X Freq 1000 Hz | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |

| All three bands, the other knobs where they start | 63 Hz | 125 | 250 | 500 | 1 kHz | 2 kHz |
|---|---|---|---|---|---|---|
| Lo X Freq 100 Hz | +0.2 | -1.9 | -1.1 | -0.3 | 0.0 | 0.0 |
| Lo X Freq 200 Hz | +0.3 | 0.0 | -1.5 | -0.7 | -0.1 | 0.0 |
| Lo X Freq 400 Hz | +0.1 | +0.2 | -0.1 | -0.8 | -0.2 | 0.0 |
| Lo X Freq 1000 Hz | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |

So in normal use the difference is small: up to about 2 dB, in the octaves around the crossover, more when the low band is turned up or solo.

## The fix

One word of the blob: the link's path, 31 -> 28. Knobs, preset values and DSP cost stay. **A preset with the stereo block sounds a little different on the left**, unless
Lo X Freq is at 1000 Hz. The stage works only on stock's blob, word for word (SHA-256), and checks the result the same way.

With the same word changed in another build, the low band alone measured the same left and right (0.0 dB from 50 Hz to 1 kHz, Lo X Freq 200 and 400 Hz, 2026-12-25).
The builder's mixes with it have not run on a Floor yet.
