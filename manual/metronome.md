# Metronome

A click for the whole Floor. It is not a block: it takes no DSP and no place in your presets, it keeps running when you change presets,
and it follows the Floor's tempo. It is off until you switch it on.

## Switch it on

1. Open **Global Settings > Unbound** and go to the page **Unbound: Metronome**.
2. Turn **Metronome On/Off** to **On**.

   ![The first Metronome page in Global Settings](img/unbound-metronome.png)

   *The other values in the picture are one player's own choices. Your values can differ. The start values are in bold in [Every Unbound setting](settings.md#metronome).*

3. Press **HOME**. The display above footswitch 11 now has a small **MET** in its corner.

> **Warning:** at first the click comes out of **all** the Floor's main outputs. On stage the audience hears it:
> [So that only you hear it](#so-that-only-you-hear-it).

## Use it

1. **Hold footswitch 11** for a little over half a second. The footswitches become the metronome's controls:

![Drawing of the twelve footswitches in metronome mode](img/metronome-switches.svg)

2. Press **START** (footswitch 11). It turns into STOP.
3. Set the tempo with **TAP**, or with the four BPM switches.
4. **Hold footswitch 11** again to leave. The click keeps running, and the marker reads **&lt;MET&gt;** while it runs.

To stop the click, open the metronome again and press **STOP**.

| FS | Press | Hold |
|---|---|---|
| 1, 2 | tempo 1 BPM down, up | |
| 7, 8 | tempo 10 BPM down, up | |
| 3, 4 | one beat fewer, one more in a bar (2 to 12) | |
| 5 | LEVEL: one step louder | one step quieter |
| 6 | shows tempo and beats | |
| 9 | ACCENT: beat 1 stronger, on or off | |
| 10 | SOUND: the next sound | the one before |
| 11 | START or STOP | EXIT |
| 12 | TAP: tap the tempo | the tuner, as always |

> **Warning:** LEVEL goes round. At the quietest step (-36 dB), **holding** it once more jumps to the **loudest** (-6 dB).

The tempo goes from 20 to 240 BPM. Sound, level, beats and accent that you change here are kept as your settings. With
Beats/Accent Per Preset on, beats and accent go into the preset instead, and you have to save it. While the Floor follows an outside MIDI
clock, the four BPM switches do nothing.

> **Tip:** a *short* press of the metronome's footswitch outside the metronome still does that switch's own job, but when you lift your foot, not
> when you step. So don't use this switch for a momentary effect. You can choose another switch: see below.

## So that only you hear it

1. Find out which outputs go to the audience, for example **XLR**.
2. Set **Click To Output** to the other one, for example **1/4"**, and connect your own monitor there.
3. Press **START** at home, and check that nothing of it comes out of the audience's output.

What you hear in PHONES depends on Line 6's own setting **Headphones Monitor**, in Global Settings > Ins/Outs. Try that at home too.

No output to spare? Set **Click Sound** to **Off** and follow the TAP light.

## Make it yours

All of these are on the two Metronome pages; the full list is in [Settings](settings.md#metronome).

- **Another footswitch to open it:** Metronome Footswitch. Footswitches 6 and 12 cannot be chosen. Once it is open, you
  still start, stop and leave with footswitch 11.
- **Only a light, no sound:** set Click Sound to **Off**. TAP flashes the beat.
- **Start with one hold:** set When Opened Start Click to **On**.
- **Quiet while tuning:** set In Tuner Click to **Mute**.
- **Only on some outputs:** set Click To Output to **1/4"** or **XLR**.

> **Good to know:** the click uses the same way in as computer sound on USB 1/2. While it runs, that computer sound goes where Click To
> Output says. When the click stops it goes back to where it was.

## Beats and accent for each preset

1. Set **Beats/Accent Per Preset** to **On**.
2. Load the preset, open the metronome and set its beats and accent.
3. Save the preset as usual. The mark for unsaved changes reminds you.

Presets without their own use the values on the settings page. Snapshots cannot have their own, and sound and level are the same for
all presets. A copy of the preset made by a program that does not know these values can lose them; the rest of the preset is not
touched. The Floor has no key to take them out of a preset again. With the setting at Off they are not used.

## When something is not right

| You see or hear | Do this |
|---|---|
| No MET on the footswitch | Metronome On/Off is Off, or On, No Marker |
| Holding the switch does nothing | hold it longer, or shorten Metronome Hold Time; go back to the home screen first |
| TAP flashes, no click | Click Sound is Off, Click Level is low, or Click To Output is an output you don't listen to |
| Your computer's sound comes out of the wrong jack | stop the click, or set Click To Output to Multi |

---

[Contents](README.md) · Next: [Browsing](browsing.md)
