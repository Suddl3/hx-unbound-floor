# Powercab volume

If you use one or two Powercabs on **L6 LINK**, an expression pedal can set their master volume from the Floor. So can a knob plugged into an EXP jack. It is off until
you choose a pedal for a cab.

> **Warning: loud.** Each time you switch the Floor on, move the whole pedal once from end to end before you play. The Floor sends nothing until
> that sweep ends at the quiet end. If you move it only part of the way, the Floor takes that part for the whole travel, and half way can
> already be full volume. The **quiet end** is the end where the volume is lowest.

## Set it up

![The Powercab page with its three settings](img/unbound-powercab.png)

*The picture shows one player's own choices: both cabs follow EXP 3, and the pedal can turn them up to half. Your values can differ.*

**Powercab Max Volume** starts at **100%, the full volume of the cab**, so set it lower
first.

1. Open **Global Settings > Unbound** and go to the page **Unbound: Powercab**.
2. Set **Powercab Max Volume** to something careful, for example 50%.
3. Set **Powercab 1 Vol Source** to **EXP 1**, **EXP 2** or **EXP 3**. Cab 1 is the first one in the L6 LINK chain.
4. For a second cab, set **Powercab 2 Vol Source** too. The same pedal for both is fine.
5. Do the sweep.

## The sweep, each time you switch the Floor on

1. Move the pedal slowly from one end to the other, once.
2. End at the **quiet** end.
3. Now set the volume you want.

Do it for each pedal you use, and again after you plug a pedal into EXP 2 or EXP 3. After power-on the
cabs keep the volume of their own knob until the sweep has ended at the quiet end. After you plug a pedal in again, they stay at the last
level until then.

## How it behaves

- The pedal is in charge. If you turn the cab's own knob, it goes back to the pedal's level a moment after you let go. To use the cab's
  own knob, set its Vol Source to **Off**.
- At 50% Max Volume, the pedal all the way up puts the cab half way up. A new Max Volume counts from the pedal's next move.
- The pedal also still does whatever your preset uses it for, such as a wah. For volume only, use an EXP input that no preset uses.
- A cab that you switch on later gets the pedal's level as the Floor finds it.
- The built-in pedal counts only while it is **EXP 1**. When its toe switch has made it EXP 2, it does not move the cabs.
- EXP 2 and EXP 3 count only while something is plugged into their jack.
- Expression sent to the Floor over MIDI does not move the cabs.

## What has been tried

It is made for the **Powercab 112 Plus** and has run with two of them, on EXP 3. EXP 1 and EXP 2 have been tested in a simulator
with the present firmware. The Powercab 212 Plus has not been tried. A third or fourth cab in the chain is left alone.

---

[Contents](README.md) · Next: [More features](features.md)
