# Install, update, go back

You make the firmware yourself, from Line 6's own file, in your web browser. Then you install it with Line 6 Updater, the program
Line 6 made for this.

> **Warning:** HX Unbound is unofficial and experimental. Line 6 does not make it or support it. You install it at your own risk, and
> it may void your warranty. Read [If something goes wrong](#if-something-goes-wrong) before you start.

**On this page:** [Before you install](#before-you-install) · [1. Make the firmware](#1-make-the-firmware) ·
[2. Install it](#2-install-it) · [3. Afterwards](#3-afterwards) · [Update](#update-to-a-newer-version) ·
[If something goes wrong](#if-something-goes-wrong) · [Go back to Line 6's firmware](#go-back-to-line-6s-firmware)

## Before you install

- [ ] You have a **Helix Floor**. Not a Helix LT, Rack, HX Stomp or Stadium: this firmware is only for the Floor.
- [ ] You have **Line 6 Updater** and **HX Edit**, both from [Line 6's software page](https://line6.com/software/).
- [ ] You have Line 6's firmware file for the Floor, version **3.80.0**: `Helix_Floor_v3.80.0_0x7d01f5efb.hxf`, from the same page. Keep it.
  It is also your way back. HX Edit has a number of its own: there, **3.82** is right.
- [ ] You have looked at your Floor's own version, at the top right of **MENU > Global Settings**. These steps are for a Floor that
  shows 3.80.0. Does yours show something else? [Ask](troubleshooting.md#report-a-problem) before you install. If there is an **Unbound** card, HX Unbound is on it already: go to [Update](#update-to-a-newer-version).
- [ ] You have a backup of your Floor, made with HX Edit. If you already use NAM: with HX Edit Unbound.
- [ ] You have **written down your Global Settings**, or taken photos of the pages. The install sets Line 6's own ones back to their
  start values.
- [ ] You know the [way back](#go-back-to-line-6s-firmware).
- [ ] You have about an hour, and nobody needs the Floor or the computer meanwhile.
- [ ] The Floor is connected straight to the computer by USB, and a laptop is on its charger and will not go to sleep.
- [ ] If you already have NAM captures in User IR slots: get HX Edit Unbound first. See [Captures in IR slots](#captures-in-ir-slots).

## 1. Make the firmware

You need Chrome or Edge on a computer. Nothing is uploaded: the page does all the work on your computer.

1. Close other programs and browser tabs. The page needs about 4 GB of free memory.
2. Open the [firmware builder](https://suddl3.github.io/hx-unbound-floor/floor-web/).
3. Go down to **Your captures** and leave **Keep my captures in User IR slots** unticked. See the note below.
4. Press **Choose file** and give it `Helix_Floor_v3.80.0_0x7d01f5efb.hxf`, just as you got it from Line 6.
5. Tick that you know the recovery and accept the risk.
6. Press **Build** and wait. It takes several minutes.
7. Press **Download the firmware**.

![The builder page: Choose file, the tick for the recovery, and Build](img/builder.png)

There is nothing else to choose. Everything is in the one firmware, and you switch it on and off on the Floor.

> **Note:** the box **Keep my captures in User IR slots** is for people who are not ready to move older captures yet. That firmware has
> no NAM store, no NAM Full, no IR Filter, no Version knob, no NAM Knobs page and no captures by name. The box is planned to go away.

> **Please do not share the file you made.** It is Line 6's firmware with changes. Everybody can make their own.

## 2. Install it

> **Warning:** once you have pressed **Accept**, do not unplug anything, switch anything off or let the computer sleep until it has
> finished. It takes about 20 minutes.

1. If you already use NAM: choose a preset **without a NAM block**. The Floor starts on its last preset, so this keeps the first start
   simple.
2. Close HX Edit and HX Edit Unbound.
3. Open **Line 6 Updater** and choose **Offline Mode**.
4. Choose **Helix Floor**.
5. Press **Choose File** and pick the file you **made**. It is the one in your Downloads folder, not the one from Line 6.
6. Press **Update**. The licence appears.
7. Read it and press **Accept**. The install starts at once.
8. Wait until the Updater reports success or the Floor has restarted.

While it installs, the Updater looks like this. **Version: Not available** is normal: the Updater does not know a firmware you made yourself.

![Line 6 Updater during the install: Update In Progress, do not turn off or unplug your device, and a red bar half way](img/updater-progress.png)

> **Note:** the Updater's last page may show a web error. When it has reported success, or the Floor has restarted, the install is done.

## 3. Afterwards

1. The first time, the Floor asks which screens you want. Answer with knob 1 or knob 6: [First start](first-start.md).
2. You see factory presets? Your own are still there. Press the **PRESET** knob, move to your setlist at the left, then to your preset.
3. Put Line 6's Global Settings back as you wrote them down. If you have a backup, HX Edit Unbound can
   [put back only the settings](hx-edit-unbound/settings-and-backup.md#put-a-backup-back), apart from a few that it names.
4. Play a preset you know, and check your pedals and footswitches.

What an install does to your things:

| | After the install |
|---|---|
| Presets, setlists and User IRs | still there |
| NAM captures in the Floor's store | still there |
| Gear pictures you loaded from a PC | still there |
| Your HX Unbound settings | still there |
| Line 6's own Global Settings | back to their start values |

### Captures in IR slots

Older HX Unbound firmware kept NAM captures in User IR slots. This firmware keeps them in a place of their own, the NAM store, and NAM blocks play
only from there. Captures still in IR slots are silent until you move them:

[Move them with HX Edit Unbound](hx-edit-unbound/captures.md#captures-from-older-firmware). Do not clear those IR slots before.

## Update to a newer version

> **Warning:** Line 6's own HX Edit does not know NAM blocks. It can lose them when it backs up or rewrites a preset. Once you use NAM,
> back up with [HX Edit Unbound](hx-edit-unbound/settings-and-backup.md#back-up-the-floor).

1. Back up. If you use NAM, do it with [HX Edit Unbound](hx-edit-unbound/settings-and-backup.md#back-up-the-floor). The captures are not in the
   backup: keep your `.nam` files.
2. Write down Line 6's Global Settings.
3. Make a new firmware with the builder, and install it as above.

The Floor does not ask about the screens again.

## If something goes wrong

**Look at what the Updater says:**

| You see | Do this |
|---|---|
| **Installing firmware update**, and the bar moves slowly or stands still | Wait, and touch nothing. An install takes about 20 minutes, and a slow one longer. |
| **Gathering Update Information**, for a long time | Leave the Floor on and the cable in, and [ask for help](troubleshooting.md#report-a-problem). Do not switch off: the Floor may not start afterwards. |
| An error, or the cable came out, or the computer went to sleep | Leave the Floor on for a few minutes. If it does not start again by itself, go on below. |

> **Warning:** while the Updater is at work, do not switch the Floor off and do not pull the cable.

A firmware that did not start can be replaced: the Floor has an **update mode** for that. In testing, Floor firmware that would not start was put
right this way.

### The Floor does not start

Start it in update mode, then install a firmware that works. Line 6's own is the safe choice.

> **Warning:** use only footswitches **6 and 12** for this. Holding others while you switch on can do something else, such as erase your
> presets.

1. Switch the Floor off.
2. Hold footswitches **6** and **12**, the two next to the pedal, and switch the Floor on. Keep holding until the screen says
   that it is in update mode. Then let go. Does the Floor say by itself that the start failed and that it entered update mode? Then go on with step 3.

   ![Footswitches 6 and 12 are the last of each row, next to the pedal](img/recovery.svg)

3. Close HX Edit, and open **Line 6 Updater** in **Offline Mode**.
4. Choose **Helix Floor**, press **Choose File**, and pick `Helix_Floor_v3.80.0_0x7d01f5efb.hxf`.
5. Press **Update**, then **Accept**, and wait until it has finished.

**Update mode does not come?** Switch off, wait a few seconds, and try again with both switches held down before you switch on.
**The Updater does not find the Floor?** Try another USB cable and another USB socket, and close every other Line 6 program.
**Still stuck?** [Ask for help](troubleshooting.md#report-a-problem), and say what the screen shows.

**If you have a gig tomorrow:** after this your presets are there, but NAM blocks are silent and Line 6's Global Settings are at their start
values. Put a Line 6 amp in place of each NAM block, save, set your Global Settings, and play the set once.

### One preset makes trouble

Choose another preset, switch the Floor off and on, and see [Troubleshooting](troubleshooting.md).

## Go back to Line 6's firmware

**What changes:**

- Your presets and User IRs stay.
- NAM blocks in your presets are silent, because Line 6's firmware does not know them. Put a Line 6 amp in their place where you need it.
- Your captures and gear pictures stay in the Floor's memory. Line 6's firmware does not use them; HX Unbound finds them again.
- Line 6's Global Settings go back to their start values, and your HX Unbound settings are gone. Write them down, or
  [save them in a file](hx-edit-unbound/settings-and-backup.md#back-up-the-floor).

> **Warning:** the install takes about 20 minutes. During that time do not unplug anything, switch anything off or let the computer sleep.

1. Make a backup.
2. Close HX Edit and HX Edit Unbound.
3. Open **Line 6 Updater** and choose **Offline Mode**.
4. Choose **Helix Floor**, press **Choose File**, and pick Line 6's file, `Helix_Floor_v3.80.0_0x7d01f5efb.hxf`.
5. Press **Update**, then **Accept**, and wait until it has finished.

---

[Contents](README.md) · Next: [First start](first-start.md)
