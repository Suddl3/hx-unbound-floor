# A fault in the stock stereo Horizon Drive, fixed

In every builder mix (`NAM_HDRIVE_FIX=1`, `floor/stage_hdrive_fix.py`). `NAM_HDRIVE_FIX=0 build_floor2.py --mix ...` builds a mix with the block as in stock.

## The fault (stock 3.80.0)

- The block ends in a gate a side. **Gate Range** picks one of two curves for it: Authentic (the default) or Extended.
- In the stereo block's data (blob 474) the knob is linked to the right side's gate only. The left one stays on Authentic.
- The mono block has the link, and so do both sides of the stereo Horizon Gate.

## Measured on a Floor with stock 3.80.0 (2026-12-27)

The same pink noise into both sides, Gate at its highest, level at the output in dBFS, left / right:

| Noise in | Stereo, Authentic | Stereo, Extended | Mono, Extended |
|---|---|---|---|
| -45 dBFS | -50.0 / -50.0 | -50.0 / -50.0 | -50.0 / -50.0 |
| -55 dBFS | -59.1 / -59.1 | **-59.1 / -68.5** | -68.6 / -68.6 |
| -65 dBFS | -78.1 / -78.1 | **-78.1 / -79.6** | -79.6 / -79.6 |
| -75 dBFS | -87.2 / -87.2 | **-87.2 / -87.9** | -87.9 / -87.9 |

## The fix

One link more in the blob's knob map, as on the right side: four words. Knobs, preset values and DSP cost stay. **A preset with the stereo block on Extended gates
harder on the left.** On Authentic nothing changes.

The four words come off the end of the stock directory in Entry 5, which nothing reads once `stage_model.py` has made its own. So Entry 5 keeps its length, the blobs up to
this one move four words down, and Blob 0 stays where NAM Full's table is read from. The stage works only on stock's blob, word for word (SHA-256), and checks the result
the same way.

With the same blob in another build, left and right measured the same on Extended: -68.5 / -68.5, -79.6 / -79.6, -87.9 / -87.9 (2026-12-25).
The builder's mixes with it have not run on a Floor yet.
