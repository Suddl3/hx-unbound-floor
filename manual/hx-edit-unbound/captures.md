# Captures: from the computer to the Floor

A capture starts as a file that ends in `.nam`. You put it in the **Library** on your computer, then send it to a **number** on the Floor.
A NAM block plays it by that number. The Floor has 128 numbers.

## Send your first capture

**1. Put the file in the Library.** Open **Library** and choose **Import .nam files**. Take **NAM files** for one or more files, or
**A folder** for every capture in a folder.

![The Library with six captures](../img/app-library.png)

In the picture: at the left you choose which captures you see. In the middle are the captures, with **Import .nam files** above them. At the right
are the details of the one you clicked, with **Change picture**, **Kind** and **Send to a number**.

**2. Click the capture.** Its details open at the right. Check that **Kind** is right: amp, pedal and so on. The Floor sorts its list by it.
The kind reaches the Floor together with the [pictures](#change-the-picture).

**3. Choose Send to a number.** The program offers a free number and ticks the versions it has.

> **Warning:** keep the number it offers, unless you want to replace something. If the button says **Replace and send**, the capture at that
> number comes off the Floor, and every preset that used it plays the new one.

![Sending a capture: the number and the versions](../img/app-send.png)

**4. Choose Send to number.** Wait until every version says **Arrived**.

![Both versions have arrived](../img/app-sent.png)

The capture is on the Floor now. If the Floor's model list does not show it, switch the Floor off and on once.

## Put it on a block

**On the Floor:** see [Use a capture in a preset](../nam.md#use-a-capture-in-a-preset).

**In the program:** open **Captures**. Drag a capture onto a **+** in the chain to add a NAM block, or onto a NAM block to change what it plays. Then
save the preset.

> **Note:** if you also sent the Full, a **+** on path 1 takes the **Full** when path 2 is empty, and the Full uses all of path 2. If you want
> room for more, send only the A2 Lite.

![The Captures page](../img/app-captures.png)

## Which versions should I send?

One capture can have several versions at the same number. Bigger versions are closer to the real amp, smaller ones leave more room for other blocks:
[Which version should I use?](../nam.md#which-version-should-i-use)

- **A2 Lite** is the one to start with. Send it always.
- **Full** is there only if the file holds it.
- **Lite 16** and **Lite 14** are smaller, and for amps only. If the capture does not have one, choose **Make**. The computer makes it, which takes
  some minutes.
- **Pedal** is for pedals only. It is made with **Make** too.

You can send more versions later, to the same number.

> **Note:** the first time you choose **Make**, the program offers to download the training tools: about 300 MB, and 1.4 GB once installed. Have 3 GB
> free. They also need **Git** (on Windows: Git for Windows, from git-scm.com). Install that first, then close the program and open it again.

## Find captures on TONE3000

TONE3000 is a site where players share captures.

> **Warning:** the site also has a **Secret Key**. Never paste that one. The program does not need it.

1. Make an account at tone3000.com. Under **Settings > API Keys**, copy your **Publishable Key**. It starts with `t3k_pub_`.
2. In the program, open **File > Preferences**, paste it at **Publishable Key** and choose **Save**.
3. Open **TONE3000** and pick a tone. It goes to your Library.
4. Send it to the Floor as above.

## See what is on the Floor

In the Library, choose **Floor slots**. You see every number and what it holds. **Model** in
this list is the number. **Remove Full from Floor** takes off only the Full.

![The numbers on the Floor](../img/app-floor-numbers.png)

In the picture: the button **Floor slots** is above the list. Each row has the number, the name and the kind. The details of the row you clicked
are at the right, with **Put on Floor** and **Remove Full from Floor** under them.

## Change the picture

Click a capture in the Library and choose **Change picture**. For backgrounds, and for pictures of other blocks, open **Floor look**.

![The Floor look page](../img/app-floor-look.png)

In the picture: at the left you see how the block will look on the Floor. At the right you choose **Background** or **Picture**, then what it is
for (**This block**, **Whole preset** or every block of that kind), then the background itself.

**Captures:** the first time, the program asks to send the pictures for your captures. Choose **Send the pictures** and leave the Floor on. It takes
a few minutes. After that, a new capture brings its picture by itself.

**Backgrounds and other pictures:** choose **Apply now** on the Floor look page. Or turn on **Send look changes at once** in
**File > Preferences**.

If the program says to turn the Floor off and on, do that once.

## Take a capture off the Floor

Click it in the Library and choose **Take off the Floor**. All its versions at that number come off. It stays in your Library.

The program first looks through the presets on the Floor. If one still plays that number, it names it and takes nothing off. Change that preset and
save it, then try again.

**Delete from this PC** is something else: it deletes the capture's file, and the versions you made, from the computer. What is on the Floor stays
there.

> **Warning:** choose **Export** before **Delete from this PC**, if you have no other copy of the file.

## Keep your captures safe

A backup of the Floor **does not hold the captures**. Keep your `.nam` files in a safe place. **Export** in the Library saves one
as a file.

## Captures from older firmware

Older HX Unbound firmware kept captures in the User IR slots. Blocks that use them are silent until you move them.

> **Warning:** do not clear or overwrite those slots before the move.

When the program says that Lite captures are **still in IR slots**, choose **Review**, then **Move**. Each goes to the number of its old slot, so your
presets find it. If that number is taken, the program says so and leaves the capture where it is. Afterwards you can empty the slots under **Library > Floor slots**.

---
[Contents](../README.md) · Before: [Around the window](window.md) · Next: [Presets and IRs](presets.md)
