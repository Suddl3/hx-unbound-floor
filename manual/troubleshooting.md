# Troubleshooting

**On this page:** [No sound?](#no-sound) · [NAM](#nam-blocks) · [Grey models](#a-block-or-model-is-grey) ·
[Knobs and switches](#knobs-and-footswitches) · [Screens](#screens-and-settings) · [Start-up](#the-floor-does-not-start) ·
[Report a problem](#report-a-problem)

## No sound?

Go through these in order and stop where it helps.

1. **Is it only this preset?** Save your changes if you want to keep them. Then press the PRESET knob and load one from a factory setlist.
   - It sounds: the problem is in your preset. Go on with 3.
   - It is silent too: go on with 2.
2. **Check the outside.** VOLUME knob, cables, amp or speakers, headphones. Is the tuner open? It may mute the Floor.
3. **Watch the level meters** under IN and OUT on the home screen while you play. Line 6's screens have none: go on with 4.
   - Nothing under IN: the guitar does not arrive. Check the cable and the input's source.
   - IN moves, OUT does not: a block in between is silent. Go on with 4.
   - Both move: the sound leaves the path. Check which output is chosen.
4. **Is there a NAM block?** Wait a few seconds: a NAM Full may still be loading. If its name line says **EMPTY**, this number has no
   capture in the block's version: press **Model** to unlock it, then turn it until EMPTY goes away. Only the block's own name, and no
   capture's? Then there is no capture on this Floor yet.
5. **Switch blocks off** one by one with BYPASS until you hear sound. The block you switched off last was stopping it.

## NAM blocks

| What you see or hear | Why | What to do |
|---|---|---|
| A NAM block shows only its own name, and is silent | There has never been a capture on this Floor | [Put one on it](nam.md#where-your-captures-are) |
| EMPTY, and silence | This number has no capture of the block's type | Press Model to unlock it, then turn it, or [send that version](hx-edit-unbound/captures.md#which-versions-should-i-send) |
| Silent after you updated from older firmware | The captures are still in User IR slots | [Captures in IR slots](install.md#captures-in-ir-slots) |
| A new capture is not in the list | The list is made when the Floor starts | Switch off and on. The Model knob finds it without that |
| NAM Full is silent for a moment after you load the preset | It is still loading | Wait a few seconds |
| A NAM Full preset starts a little late after switching on | The same | Wait a few seconds |
| The NAM blocks were gone after a backup or an edit on the PC | Line 6's HX Edit does not know them | Use [HX Edit Unbound](hx-edit-unbound/README.md) |

## A block or model is grey

It does not fit there. The usual reasons:

- **The path is full.** See the [DSP meter](features.md#dsp-meter). Remove a block, or move it to the other path.
- **There are two amps on this path already.** A path takes two at the most, and NAM blocks count as amps, NAM Pedal too.
  One amp and a Cab Dual are also the most.
- **NAM Full has rules of its own.** It needs path 1, an empty path 2, and **Preset Spillover** off.
- **Path 2 says "Used by NAM Full".** Nothing can be added there.

## Knobs and footswitches

| What happens | Why | What to do |
|---|---|---|
| You turn Model or Version, and nothing happens | It is locked on purpose | Press it once, then turn |
| The capture was changed by accident | The knob was unlocked and got a knock | Turn it back, or load the preset again without saving |
| Version does not go to the one you want | The capture does not have it, or a snapshot, a controller or the DSP is in the way | With a [message](messages.md): read it. Without one: this capture does not have it |
| A preset or model does not load when you stop on it | Browsing is at Click or at a time | Press, wait, or set it to Default: [Browsing](browsing.md) |
| A footswitch acts when you let go, not when you step on it | It is the metronome's footswitch | Choose another, or switch the metronome off: [Metronome](metronome.md) |
| The footswitches show numbers and "BEATS" | The metronome is open | Hold FS11 to leave |
| You want the old screens back | | [First start](first-start.md#change-to-the-other-look-later) |
| HOME opens a picture | Focus View | HOME again, or switch it off in [Pictures](settings.md#pictures) |

## Screens and settings

| What you see | What to do |
|---|---|
| Icons where you expected pictures | Load the pictures from a PC, or switch on Block Pictures: [Pictures](features.md#pictures) |
| The look did not change | Switch the Floor off and on. Interface needs a restart |
| "Choose your screens" came back | You switched off within seconds of answering, or used Restore Global Settings. Answer again |
| Line 6's Global Settings are back at the start | A firmware install does that. Set them again from your notes |
| There is no Unbound in Global Settings | The Floor runs Line 6's firmware. [Install](install.md) |
| No NAM Knobs page, no IR Filter page | The firmware was made with "Keep my captures in User IR slots". Make it again without |

## The Floor does not start

Hold footswitches **6 and 12** while you switch it on, then install Line 6's firmware with Line 6 Updater. Your presets stay.
[Step by step](install.md#the-floor-does-not-start)

## Questions

**Can I go back to Line 6's firmware?** Yes, at any time: [how](install.md#go-back-to-line-6s-firmware).

**Does Line 6 help with this?** No. Please do not ask them about a Floor with HX Unbound on it. Install their firmware first, and see
if the problem is still there.

**Can I give a friend my firmware file?** No. It is Line 6's firmware with changes. They can make their own in a few minutes.

**Which version is on my Floor?** See [the contents page](README.md#which-version-is-this-for).

## Report a problem

[Open an issue](https://github.com/Suddl3/hx-unbound-floor/issues). It is public, so leave out your name and serial number. This helps:

- what you did, what you expected, and what happened
- whether it happens every time
- whether it happens with a factory preset too
- when you made the firmware, and whether you ticked the box
- your interface (Default or Look A), and a photo of the screen

---

[Contents](README.md) · [Messages and signs](messages.md)
