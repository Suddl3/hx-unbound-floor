# More features

The smaller things HX Unbound adds. The big ones have pages of their own: [NAM](nam.md), [the screens](screens.md),
[Metronome](metronome.md), [Browsing](browsing.md) and [Powercab volume](powercab.md).

## DSP meter

The Floor has two processors: path 1 runs on one, path 2 on the other. Each can run only so many blocks. The DSP meter shows how full
they are, so that you know before a block is greyed out.

![Home screen: the meter at the top right reads P1 87%, and each block has a number under it](img/nam-block.png)

- **At the top right:** how much of what blocks may use is taken, for path 1 (**P1**) and path 2 (**P2**). At 100% the path is full.
- **Under each block:** how much of a whole processor this block takes.

The two are counted differently on purpose. The Floor keeps about a quarter of each processor for itself, so block numbers that add up
to 75 already fill the path.

The numbers are what the Floor reserves for each block. They do not go up and down while you play, and a bypassed block counts too.

**Set it:** [Global Settings > Unbound: DSP Meter](settings.md#dsp-meter).

## IR filter

With **IR Slot Filter** on, knob 1 of an IR block stops only at User IR slots that have an IR in them. No more turning past a hundred
empty ones. Switch it off when you want to choose a slot first and fill it later.

**Set it:** [Global Settings > Unbound: IR Filter](settings.md#ir-filter).

## Real gear names

Line 6 gives its models names of its own. HX Unbound can show the names of the real gear instead: "Essex A30" becomes
"Vox AC30 TopBst".

| Default | Real |
|---|---|
| ![The model list in Line 6's screens, with Line 6's names](img/line6-model-list.png) | ![The model list in Look A, with the real gear's names](img/model-list.png) |

Only the names change, never the sound. Labels and favorites you saved earlier keep the name they were saved with.

**Set it:** [Global Settings > Unbound: Model Names](settings.md#model-names).

## Pictures

Blocks, the model list and [Focus View](screens.md#focus-view) can show pictures of the gear. The pictures are not in the firmware: you
load them once from a PC, and they stay on the Floor through later installs. Loading them all takes about 12 minutes.

Without them everything works the same, and you see icons instead:

![The home screen with icons in place of pictures](img/home-icons.png)

How to load them: [with HX Edit Unbound](hx-edit-unbound/captures.md#change-the-picture), or by hand, for advanced users: [Gear pictures on the Floor](../helix-floor/docs/PICTURES.md).

**Set it:** [Global Settings > Unbound: Pictures](settings.md#pictures).

## Level meters

In Look A a thin bar under each input and output on the home screen shows the level there while you play. Use them to see whether a
signal arrives at all: [No sound?](troubleshooting.md#no-sound).

## Faster amps and drives

Line 6's own amps and drives run with less work for the processor: about 15% less for an amp, measured on one Floor. They sound the
same, and the number of blocks you can add has not changed.

## Put right

Some faults in Line 6's firmware are repaired. You need not set anything.

| What | Before | Now |
|---|---|---|
| Tuner, with Trails on | When path 1 feeds path 2, opening the tuner cut your delays and reverbs off. | They ring out. |
| Outside MIDI clock | When the clock stopped, synced delays shifted in pitch, even with **Tap Tempo Pitch** at Transparent. | At Transparent they stay in tune. At Authentic they shift, as Line 6 means it. |
| 3-Band Comp, stereo | **Lo X Freq** did not fully reach the left side, so left and right sounded different below 1 kHz. | Both sides are alike. |
| Horizon Drive, stereo | **Gate Range** changed only the right side. | It changes both. With **Extended**, the left side now gates as tightly as the right. |

> **Note:** the tuner repair works when path 2 gets its sound only from path 1. If path 2 also has an input of its own, the tuner mutes
> as before.

---

[Contents](README.md) · [Every setting](settings.md) · [Troubleshooting](troubleshooting.md)
