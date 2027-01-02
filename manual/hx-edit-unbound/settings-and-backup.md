# Settings and backup

## Change the HX Unbound settings

Open **Settings**, then **Unbound**. Here you change the [HX Unbound settings](../settings.md) with the mouse. The program shows those your Floor
has: usually more than in this picture. A dot marks
a setting that is not at its start value. **Changed only** hides all the others.

![The HX Unbound settings in the program](../img/app-settings.png)

In the picture: the groups are at the lower left, with **Unbound** last. Its settings are beside them. **Back up Unbound**, **Restore Unbound** and
**Changed only** are above them, at the right. The values are examples: yours can differ.

The other groups are Line 6's Global Settings. Grey values can only be changed on the Floor.

## Back up the Floor

Do this before every firmware update, and now and then in between.

1. Choose **File > Create Backup** and a place for the file. Wait until it says **Backup made**.
2. Open **Settings** and choose **Back up Unbound**. This saves your HX Unbound settings in a file of their own.
3. Copy your `.nam` files to a safe place.
4. Open **Library > Floor slots**, and photograph or write down which capture is at which number.

| | In the backup? |
|---|---|
| Presets, setlists, IRs, favourites | yes |
| Line 6's Global Settings | yes |
| HX Unbound settings | **no**: use **Back up Unbound** |
| NAM captures on the Floor | **no**: keep the `.nam` files |

> **Note:** a backup made with version 0.1.1 holds seven of Line 6's settings wrongly. Make a new one.

## Put a backup back

> **Warning:** this replaces what is on the Floor. Do not unplug or switch off anything while it runs. Restoring is new
> and has had little testing on real Floors, so keep the backup the program makes first.

1. Choose **File > Restore From Backup** and pick the file.
2. Choose what to put back.
3. The program first makes a backup of the Floor as it is now. Then it says what will be replaced. Choose **Restore**.
4. Open **Settings**, choose **Restore Unbound** and pick your settings file.
5. Are your captures gone, or is this another Floor? Send them again, each to the **same number** as in your list. Presets find them by that number.
   A restore does not touch the captures that are on the Floor.

A restore leaves some things for you:

- **A few Global Settings,** such as phantom power, sample rate and MIDI. The program names them. Set them on the Floor.
- **Places that are empty in the backup.** What is there on the Floor stays.
- **Favourites that are not in the backup** are removed, if you restore favourites.

If it was stopped half way, choose **File > Continue the Stopped Restore**.

To get single presets out of a backup, without the Floor, choose **File > Extract Files From Backup**.

---
[Contents](../README.md) · Before: [Presets and IRs](presets.md) · Next: [When it will not connect](wont-connect.md)
