# HX Edit Unbound: install and connect

HX Edit Unbound is the computer program for a Helix Floor with HX Unbound. You need it for NAM: captures can only reach the Floor
from a computer. It also edits presets, makes backups and changes the HX Unbound settings.

![The program with a preset open](../img/app-window.png)

It comes in two forms:

- **The standalone program**, which this part describes. It talks to the Floor by itself. Its window says **HX Unbound**.
- **The add-on for Line 6's HX Edit**, which works inside HX Edit. It can do much the same, but looks different in places.

This part describes standalone version 0.1.3. Careful: its window and its file are called **HX Unbound**, like the firmware. This manual always calls the
program HX Edit Unbound.

> **Warning:** the standalone program is a test version. Make a full backup of your Floor first: with HX Edit if you have it and no
> preset has a NAM block, otherwise with [Create Backup](settings-and-backup.md#back-up-the-floor) in this program.

## What you need

| Computer | File to download |
|---|---|
| Windows 10 or 11, 64-bit | the one that ends in `win64.zip` |
| Mac with an Apple chip, macOS 14 or newer | the one that ends in `macos-arm64.zip` |
| Linux, 64-bit | the one that ends in `linux-x64.tar.gz` |

You also need the names and pictures of Line 6's models. The program reads them from **HX Edit 3.82**, or from its installer. It asks for
this at the first start.

> **Note:** nobody has yet tried it on a Mac with a real Floor. On Linux it was tried with a Floor only inside Windows.

## Install it on Windows

1. Open the [download page](https://github.com/Suddl3/hx-edit-unbound/releases) and find the newest release whose name has **standalone** in it.
2. Download the `win64.zip` file and unpack it into a folder of its own.
3. Open **HX Unbound.exe** in that folder.
4. Windows warns you, because the program is not signed. Choose **More info**, then **Run anyway**.
5. If you have HX Edit 3.82, the program finds it. If not, follow the page it shows: it opens Line 6's download, notices the file in
   your Downloads folder and offers **Use it**. You do not have to install HX Edit. Line 6 asks you to sign in; an
   account is free.
6. If this PC never had a Line 6 program, it also needs Line 6's USB driver. The same page says so, and where to get it.

## Install it on a Mac

1. Download the `macos-arm64.zip` file, unpack it, and move **HX Unbound** to your Applications folder.
2. Open it. macOS stops it the first time.
3. Go to **System Settings > Privacy & Security** and choose **Open Anyway** beside HX Unbound. Open it again.
4. The program asks for HX Edit's installer. Take the one **for Windows**, on a Mac too: it is only read, not installed.

On a Mac, use Command where this manual says Ctrl.

## Install it on Linux

1. Download the `linux-x64.tar.gz` file, unpack it, and run **hx-unbound** in it.
2. The program asks for HX Edit's installer. Take the one **for Windows**: it is only read.
3. Choose **Help > Access to the Floor**. It shows one command that lets you use the Floor. Run it in a terminal.
4. Pull the USB cable out and plug it in again.

## Connect the Floor

1. Close HX Edit and every other program that uses the Floor. Only one can talk to it at a time.
2. Connect the Floor with a USB cable and switch it on.
3. Wait. The program connects by itself and shows the preset you have loaded.

Does it say **No Helix Floor found**? See [When it will not connect](wont-connect.md).

## The first time you use NAM

The first time you send a capture or a picture, the program asks to download two small tools: the NAM converter and the Floor tools. Choose
**Download**. Together they are about 7 MB, and you may be asked once for each. With **Not now** nothing is sent, and you are asked again next time.

If you used the add-on before, the program copies your captures from it. The add-on keeps its own.

---
[Contents](../README.md) · Before: [Cheat sheet](../cheat-sheet.md) · Next: [Around the window](window.md)
