# Quick start

From a Floor with Line 6's firmware to your first capture. Allow about an hour. Most of it is waiting:
making the firmware takes several minutes, installing it about 20.

**You need**

- your Helix Floor, a USB cable, and a computer with Chrome or Edge
- **Line 6 Updater**, **HX Edit** and the firmware file `Helix_Floor_v3.80.0_0x7d01f5efb.hxf`, all from
  [Line 6's software page](https://line6.com/software/)
- a **capture**, a file that ends in `.nam`: there are thousands at [TONE3000](https://www.tone3000.com/). HX Edit Unbound can search there, and shows only
  captures that fit (A2). Take an **amp** first: a pedal needs one more step

> **Warning:** this firmware is unofficial and experimental. Read [Before you install](install.md#before-you-install) first. It takes two
> minutes.

## 1. Save what you have

Back up with HX Edit. Then open **MENU > Global Settings** on the Floor and take a photo of every page: the install sets them back to
their start values.

## 2. Make the firmware

Open the [firmware builder](https://suddl3.github.io/hx-unbound-floor/floor-web/), give it Line 6's file, leave **Keep my captures in User IR slots**
unticked, tick that you know the recovery, and press **Build**. Then download the firmware. [Step by step](install.md#1-make-the-firmware)

![The builder page: Choose file, the tick for the recovery, and Build](img/builder.png)

## 3. Install it

> **Warning:** the install takes about 20 minutes. During that time do not unplug anything, switch anything off or let the computer sleep.

1. Connect the Floor by USB and switch it on.
2. Close HX Edit.
3. Open **Line 6 Updater** and choose **Offline Mode**, then **Helix Floor**.
4. Press **Choose File** and pick the file you **made** in step 2, not Line 6's.
5. Press **Update**.
6. Press **Accept**. The install starts at once.

[Step by step](install.md#2-install-it) · [If it does not start](install.md#the-floor-does-not-start)

## 4. Choose your screens

The Floor asks **Choose your screens**. Knob 1 keeps Line 6's, knob 6 takes the new ones. You can change it later.

You see factory presets? Press the **PRESET** knob and choose your own setlist at the left. [First start](first-start.md)

| Knob 1: Default | Knob 6: Look A |
|---|---|
| ![The home screen in Line 6's look](img/line6-home.png) | ![The home screen in Look A](img/home.png) |

## 5. Put a capture on the Floor

> **Warning:** from now on, back up and edit with **HX Edit Unbound**. Line 6's HX Edit does not know NAM blocks and can lose them.

This needs the computer program **HX Edit Unbound**. Put a `.nam` capture on the Floor with it. If
the Floor's model list does not show the capture by name, switch the Floor off and on once.

Step by step: [install the program](hx-edit-unbound/README.md), then [send your first capture](hx-edit-unbound/captures.md#send-your-first-capture).

## 6. Play it

1. Load an **empty** preset, one called **New Preset**. A factory preset is often too full for an amp capture.

   ![An empty preset: two lines without blocks](img/empty-preset.png)

2. Move the joystick to an empty place on **path 1** and press it.
3. Choose **NAM** in the column at the left. In Line 6's screens: **Amp**, then **NAM**.
4. Choose a tab at the top; a grey one is empty. Move to your capture and press **HOME**. Is the capture itself grey? There is not enough room: see
   [Troubleshooting](troubleshooting.md).

   ![The NAM part of the model list with a card for each capture](img/model-list-nam.png)

5. If it is a capture of an amp without a cab, add a **Cab** or **IR** block after it.
6. Turn **Input** for more or less gain, and **Ch Vol** on the second page for the loudness.
7. Want another capture? The **Model** knob is **locked** at first, so that a knock cannot change your amp. Press it once, then turn.
8. Press **SAVE** twice to keep the preset.

![A NAM block in a preset, with its name and knobs](img/nam-locked.png)

## And then

- [Seven recipes to try](recipes.md)
- [Switch on the metronome](metronome.md)
- [Print the cheat sheet](cheat-sheet.md)

---

[Contents](README.md) · [Install in detail](install.md) · [NAM in detail](nam.md)
