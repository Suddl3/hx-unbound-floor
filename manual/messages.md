# Messages and signs

## Signs

| You see | It means |
|---|---|
| A padlock beside a knob | The knob is locked. Press it once. |
| An open padlock in Global Settings | The card with the HX Unbound settings. |
| A yellow dot after the preset's name (Line 6's screens: a small E) | There are changes you have not saved. |
| A dark picture with a grey dot | The block is bypassed. |
| A grey card in the model list | It does not fit: [Troubleshooting](troubleshooting.md). |
| A number under a block, **P1** and **P2** | The [DSP meter](features.md#dsp-meter). |
| Only the block's own name, where a capture's name should be | There has never been a capture on this Floor. |

## Messages from A to Z

These are all the messages HX Unbound can show on the Floor. Messages that are not here are Line 6's own.

Messages about the Version knob stay for about 10 seconds in the name line. They tell you why the knob
did not stop at a version. The capture stays. After **Not enough DSP** the knob may have gone on to the next version that fits.

"X" stands for a version: A2 Full, A2 Lite, Lite 16, Lite 14 or Pedal.

| On the screen | What it means | What to do |
|---|---|---|
| **Amps not read yet** | The Floor is still reading its list of captures. | Wait a moment and turn again. If it stays, a capture may be damaged: put it on the Floor again. |
| **Auto: A2 Lite** (or another version) | The block chooses the version by itself, and this is the one it plays. | Nothing. [Auto](nam.md#auto) |
| **Capture 12** (any number) | The capture at this number has no name. | Nothing, it plays. |
| **Choose your screens** | The question at the first start. | Knob 1 or knob 6. [First start](first-start.md) |
| **Controller amp has no X** | A controller, such as MIDI, also changes the Model number, and the capture it goes to has no version X. | Choose another version, or change that assignment. |
| **EMPTY** | This number has no capture of the block's own type. The block is silent. | Press **Model** to unlock it and turn it to another capture, or turn **Version** to a type this one has. |
| **EXP 1 amp has no X** (also EXP 2, EXP 3) | The pedal also changes the Model number, and the capture it goes to has no version X. | Choose another version, or change that assignment. |
| **Footswitch amp has no X** | The same for a footswitch. | The same. |
| **MET** | This footswitch opens the metronome when you hold it. | [Metronome](metronome.md) |
| **&lt;MET&gt;** | The same, and the click is running. | Hold the footswitch to open it, then press to stop. |
| **No captures of this kind** | This tab of the NAM list is empty. | Choose another tab, or put captures on the Floor. |
| **Not enough DSP for X** | The path has no room for this version. | Remove a block, or choose a smaller version. [NAM sizes](nam.md#which-version-should-i-use) |
| **Snapshot 3 has no X**, **Snapshots 3-8 have no X** | These snapshots use another capture in the same block, and that one has no version X. | Choose a version they all have, or change the capture in those snapshots. |
| **Used by NAM Full** | Path 2's processor is running the NAM Full block on path 1, so path 2 takes no blocks. | Nothing. To get path 2 back, change or remove the NAM Full block. |

---

[Contents](README.md) · [Troubleshooting](troubleshooting.md)
