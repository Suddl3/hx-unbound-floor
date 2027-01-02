# NAM: captures of real gear

A **capture** is a recording of how one real amp or pedal behaves, at one setting of its knobs. NAM, short for Neural Amp Modeler, is the
free software that makes them, and players share thousands of them. HX Unbound plays them on the Floor as blocks, like any amp or pedal.

**On this page:** [Version and type](#two-words-first-version-and-type) · [Your captures](#where-your-captures-are) ·
[Use one in a preset](#use-a-capture-in-a-preset) · [The knobs](#the-knobs) ·
[Model and Version](#the-model-and-version-knobs) · [Auto](#auto) · [Which version?](#which-version-should-i-use) ·
[NAM Full](#nam-full) · [Snapshots](#snapshots) · [Assignments](#pedals-footswitches-and-midi)

## Two words first: version and type

- One capture can be on the Floor in several **versions**: A2 Full is the largest, then A2 Lite, Lite 16 and Lite 14. A larger one needs
  more DSP. Captures of pedals have a version of their own, Pedal.
- A NAM block has a **type**, with the same names. It plays only captures in the version of its own type.

So when you turn the **Version** knob, the block changes its type, and plays the same capture in that version. The name line calls the
types **NAM Full**, **NAM Lite** (that is A2 Lite), **NAM L16**, **NAM L14** and **NAM Pedal**.

## Where your captures are

The Floor keeps captures in the **NAM store**, a place of its own with **128 numbers**. They do not use up your IR slots, and they stay
when you install a newer HX Unbound.

- You put them there with **HX Edit Unbound** on a computer. Line 6's HX Edit cannot.
- A number can hold one capture in several versions. **Model**, **slot** and **number** all mean this number, from 1 to 128.
- A preset remembers the **number**, not the capture. Put another capture at that number, and the preset plays the new one.
- A number without a capture for this block is silent, and the name line says **EMPTY**. If there has never been a capture on this Floor,
  it shows the block's own name instead.

How to send them: [Captures, from the computer to the Floor](hx-edit-unbound/captures.md).

> **Tip:** your captures are on **this** Floor. To play the presets on another, it needs the same captures at the same numbers.

## Use a capture in a preset

1. Move the joystick to an empty place and press it.
2. Choose **NAM** in the column at the left. In Line 6's screens: **Amp**, then **NAM**.
3. Choose a tab at the top: **Amps**, **Amp+Cab**, **Pedals** or **Other**. If you see **Blocks** there, the Floor does not know yet what each capture is:
   see below.
4. Move to your capture.
5. Press **HOME**.

![The NAM part of the model list: tabs at the top, a card for each capture](img/model-list-nam.png)

- **Amps** have no cab in them. Put a **Cab** or **IR** block behind, or they sound harsh.
- **Amp+Cab** captures have the cab and microphone in them already.
- **Pedals** go in front of an amp.
- **Other** holds what has no kind, and the NAM blocks themselves without a capture.
- A grey tab is empty.
- The Floor learns what is an amp, an amp with cab or a pedal when you send pictures from the computer. Until then the tabs are Amps, Pedals and
  Blocks. Look at the name or the page of the capture: "cab" or "full rig" means that the cab is in it.

> **Note:** the list is made when the Floor starts. A capture you have just put on the Floor may show only after you switch off and on.

## The knobs

![A NAM block: its type in front of the capture's name, and six knobs](img/nam-locked.png)

The **name line** above the knobs says the type of the block, such as NAM Lite or NAM Full, and the name of the capture.

| Knob | What it does |
|---|---|
| **Model** | Which capture: its number on the Floor. **Locked at first: press it, then turn** |
| **Input** | How hard you play into it. More Input, more gain. 5.0 is as captured |
| **Bass, Mid, Treble, Presence** | Tone, after the capture. At 5.0 they change nothing |
| **Ch Vol** (second page) | Loudness, without changing the gain |
| **Polarity** (second page) | Turns the signal round. Try it if two paths together sound thin |
| **Version** (second page, while **Version Knob Place** is at **Second Page**, as it starts) | Which version of the capture plays. **Locked at first** too |

A capture holds one setting of the real amp. Input and the tone knobs shape it, but they are not the knobs of that amp.

## The Model and Version knobs

**Model** goes through the captures the block can play and skips the empty numbers.

**Version** is on the second page (**PAGE >**), knob 3. One capture can be on the Floor in several versions under the same number. Version
changes the version, and the number stays.

![The second page of a NAM block: Ch Vol, Polarity and Version, which has a padlock](img/nam-page-2.png)

**Both start locked.** A padlock shows it. Press the knob to unlock it, press again to lock it. The lock stops only the
knob: you can still choose a capture in the model list.

**Changed the capture by accident?** Turn Model back, or load the preset again without saving.

**Version does not stop where you want?** If a snapshot, a controller or the DSP is in the way, the Floor says so in the name
line: [Messages and signs](messages.md). If the capture itself does not have that version, the knob passes it without a message.

### Version on the first page

Set **Version Knob Place** to **Double Press**. Then there is no Version knob on the second page. Instead, the first knob is both:

1. Its name reads **Model/Version**. The bold word shows what the knob does now. The padlock is for that one.
2. Press it **twice quickly** to change from Model to Version. Press twice again to change back.
3. Press it **once** to lock or unlock it. Model and Version each have a lock of their own.

![Above, the first knob is Model. Below, after two quick presses, it is Version and has a padlock](img/nam-double-press.png)

It is Model again when you choose another block, load a preset or leave the home screen.

### Versions the capture does not have

**Version Knob Types** starts at **In Capture**: the knob stops only at versions your capture has. At **All** it stops at every type there is
room for. A block plays only captures of its own type, so if the capture does not have that one, the block is silent and its name line
says **EMPTY**. Turn **Model** to a capture that has it. This is useful when you know which type you want and are still looking for the
capture.

![A NAM L14 block that says EMPTY: this capture has no Lite 14 version](img/nam-empty.png)

Settings: [NAM Knobs](settings.md#nam-knobs).

## Auto

At **Auto** the block chooses the version by itself: the largest one that fits and that you allow. The knob shows which, for example
**Auto: A2 Lite**. A capture you add from the list starts on Auto. If it only has versions larger
than Auto may take, the block is fixed on one of those. A block you had fixed stays fixed.

- **How large Auto may go** is set by **Auto NAM Largest**. It starts at **A2 Lite**.
- **To fix a version,** press the Version knob to unlock it, then turn it. The Model knob then offers only captures that have it.
- **Back to Auto:** turn Version to Auto.

## Which version should I use?

Leave it on Auto if you do not want to think about it. If you do:

![How much of a path each type takes: A2 Lite 43%, Lite 16 37%, Lite 14 34%, Pedal 10%, A2 Full all of path 2](img/nam-sizes.svg)

| Type | Choose it when |
|---|---|
| **A2 Full** | You want the full-size capture, and one path is enough for your whole sound. |
| **A2 Lite** | You want amps on both paths, or quick preset changes. The usual choice. |
| **Lite 16** | A2 Lite does not quite fit. |
| **Lite 14** | Lite 16 does not fit either, or you want room for big effects. |
| **Pedal** | It is a capture of a pedal. |

What fits on one path:

| On one path | It takes | Left for effects |
|---|---|---|
| 1 × A2 Lite | 43% | 57% |
| 1 × Pedal and 1 × A2 Lite | 53% | 47% |
| 2 × Lite 14 | 69% | 31% |
| 2 × Lite 16 | 75% | 25% |
| 2 × A2 Lite | 87% | 13% |

> **Good to know:** if a path has two **different** Lite types, such as A2 Lite and Lite 16, the larger block plays its capture in
> the smaller version too. Two blocks of the same type avoid this.

These are per cent of the room for blocks, as P1 and P2 count it. The number under a block is smaller, because it counts the whole
processor: 33 for an A2 Lite.

A path takes two amps at the most. Every NAM block counts as one, NAM Pedal too, and so does each of Line 6's amps and preamps.

## NAM Full

NAM Full plays full-size captures. They need so much work that path 2's processor does nothing else.

![Path 1 has the NAM Full block, and path 2 says Used by NAM Full](img/nam-full.png)

**It needs**

- a place on **path 1**
- an **empty path 2**
- **Preset Spillover** switched off, in Line 6's Global Settings

If one of these is missing, it is grey in the model list.

**While it is there**

- path 2 says **Used by NAM Full** and takes no blocks
- path 1 keeps nearly all its room for your effects: NAM Full takes about 1% of it
- one A2 Lite, Lite 16 or Lite 14 can stand beside it on path 1
- a NAM Pedal cannot. If an older preset brings one in, delete it: it is silent there, or can overload the Floor

**What you hear**

- After you load a preset with NAM Full, path 1 is silent until the capture is loaded. That can take a few seconds.
- When you change to another full-size capture there is a very short gap.

> **Note:** NAM Full is a beta. Try your presets well before you take them on stage.

## Snapshots

Snapshots can change any knob of a NAM block, and switch it on and off. So one capture can be clean in one snapshot and driven in the
next: [Recipe](recipes.md#one-capture-clean-and-driven).

They can change **Model** too, so that each snapshot plays another capture. The block has one version for all snapshots: choose
captures that all have it. If one has not, Version tells you, for example **Snapshot 3 has no Lite 16**.

A capture that must be there at once is safer in a block of its own that the snapshot switches on.

## Pedals, footswitches and MIDI

You can put an expression pedal, a footswitch or MIDI on any knob of a NAM block.

- They **stay** when you turn Model or Version, for up to 8 controllers on one block. A footswitch's own label and colour go back to the
  start.
- They are **lost**, and so are the snapshot values, when you pick another capture from the **list** and the block changes its type. Use
  the Model knob to keep them.

---

[Contents](README.md) · Before: [The screens](screens.md) · Next: [Metronome](metronome.md)
