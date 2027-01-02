# When it will not connect

## "No Helix Floor found"

Try these in order. The program connects by itself as soon as it can.

1. Is the Floor switched on, and has it finished starting?
2. Close HX Edit, Line 6 Updater and every other program that uses the Floor.
3. Pull the USB cable out and plug it in again. Use a socket on the computer itself, not a hub.
4. Try another USB cable. Some cables only charge.
5. Close the program and open it again.
6. Switch the Floor off and on.

**Windows:** a computer that never had a Line 6 program also needs Line 6's USB driver. The program's first page says so if it is missing, and
where to get it.

**Linux:** choose **Help > Access to the Floor**, run the command it shows, and plug the cable in again.

## Other problems

| What happens | What to do |
|---|---|
| "Another program is using the Floor" | Close HX Edit, the Updater and any other editor |
| "The Floor does not answer" | Wait a moment. Then pull the USB cable and plug it in again. Last, switch the Floor off and on |
| Windows or macOS will not open the program | It is not signed: see [Install and connect](README.md) |
| "One thing from Line 6 is missing" | It needs HX Edit 3.82 or its Windows installer: follow the page |
| "Nothing was sent: what it needs was not downloaded" | Send again, and choose **Download** |
| There is no free number for a capture | [Take one off the Floor](captures.md#take-a-capture-off-the-floor) |
| A capture is on the Floor, but the block says EMPTY | The number lacks that version: [send it](captures.md#which-versions-should-i-send) |
| It asks for a **Developer file** | This happens only with older Floor tools. Choose the `.live.json` file from the builder that belongs to the firmware on your Floor |
| TONE3000 asks for a key | [Find captures on TONE3000](captures.md#find-captures-on-tone3000) |

## Report a problem

Write at the [project's issues page](https://github.com/Suddl3/hx-edit-unbound/issues). Say what you did, what happened, and which version you have
(**Help > About**). **Help > Open Log Folder** shows the program's log. Look through it for anything private before you share it.

---
[Contents](../README.md) · Before: [Settings and backup](settings-and-backup.md)
