# Two faults in the stock USB code, fixed

In every builder mix (`NAM_USB_FIX=1`, `floor/stage_usb_fix.py`). `NAM_USB_FIX=0 build_floor2.py --mix ...` builds a mix with USB as in stock.

Both are in the audio core's program (Cortex-M0, segment `0x20000000` of Entry 0) and both show only while an editor session is open.

## The faults (stock 3.80.0)

**The stall: USB stops for about 5 s.**
- The USB interrupt reports a control request to the control task. When another USB interrupt comes before the task has read the request, it reports
  the same one again.
- The task answers twice. The computer never fetches the second answer, and the task waits for that.

**The click: in audio played over USB.**
- At each frame mark the I2S interrupt has one word's time (2.6 us) before the hardware sends a word of its own.
- The USB interrupt keeps it out for longer when it has several finished packets to handle.
- During a click every input holds its left neighbour's sample, for up to 16 frames.
- Each click leaves one word more in the I2S queue, so after a few of them they stop until the audio stream starts again. **Many short runs show
  the fault, one long run hardly does.**

## The fixes

| | What changes | Where |
|---|---|---|
| Stall | A request counts only while the USB controller still holds it (`ENDPTSETUPSTAT` bit 0) | the request reader `0x2000137c` (rewritten in its place, 100 bytes), the two checks for one more request `0x200019ba`, `0x200019ec` |
| Click | Two words more in the I2S queue: 7.8 us instead of 2.6 | the first frame mark `0x20004716` |
| Click | The USB interrupt lets the I2S interrupt in between two packets | `0x20001696`, `0x20001700`, `0x200015b4` |

- The main processor's messages to the audio core (IRQ 1) have a higher priority than USB too, so they can now also come in between two packets. Read in
  the code: that interrupt sets its own flags and wakes tasks, nothing the USB interrupt is working on. It is not in the emulator test.
- The click fix's 44 bytes of code are at `0x20000140`, in an empty stretch of the same segment.
- Only Entry 0 changes, and its size stays. Every place must hold the stock bytes, or the build stops. No DSP memory is used.

## Tested on a Floor (2026-12-24)

The same bytes on the stock firmware, with a Raspberry Pi as the computer. For the clicks: steady tones into USB 3..8, an editor session that asks
for something about every 4 ms, every sample that came back checked, one-minute runs.

| | Stock | Stall fix alone | Both fixes |
|---|---|---|---|
| Stalls while an editor is busy | 118 in 9,000 reads | 0 in 18,000 | 0 in 9,000 |
| One-minute runs with a click, editor session open | 19 of 20 | 16 of 20 | 0 of 30 |
| One-minute runs with a click, no editor session | 0 of 10 | | |
| One hour with a busy editor | | | no click |

- **TonePush as the editor** (its command line, on the Pi), stock: a click in 3 of 6 two-minute runs while it was only connected, in 7 of 8 while it read
  preset names; 2 stalls in 60,000 reads.
- **HX Edit 3.82 on a Mac: not shown to be a problem.** Making backup after backup, stock clicked once in 10 minutes, the fixed build not at all, which
  proves nothing either way. USB never stopped in 2,000 audio starts on stock. So the faults matter for programs that talk to the Floor all the time.
- The two halves of the click fix were only tested together.
- An HX Unbound build with the same bytes (mix SPMN, einkahumor's fork) also ran there: 0 stalls in 9,000 reads.
- **This branch's build** (mix SMNLFIV and a build tag, 2027-01-01): 0 stalls in 27,000 reads, no click in 7 one-minute runs, NAM and the presets as before. 20 more
  one-minute runs with an editor session on the same code plus another fix (2027-01-02): no click.

## In an emulator

`tests/test_usb_fix.py` runs the audio core's own code (`HX_FLOOR_HXF` = the stock file; needs `unicorn`).

| | Stock | With the fixes |
|---|---|---|
| Moments at which an editor message makes USB stall | 144 of 3,093 | 0 |
| The same with a second request right after the first | 192 of 570 | 0 |
| Playback runs with clicks | 5 of 6 | 0 |
| Longest wait of the I2S interrupt | 6.9 us (limit 2.6) | 3.7 us (limit 7.8) |

Cycle counts are estimates, and the operating system is a stand-in.

## Not fixed by this

- In some runs USB 5/6 are one frame late from the start of the stream.
- A setting changed over USB can freeze the Floor until it is switched off; one change can be enough. Stock does it too: in 4 of 10
  runs right after a start, this branch's build in 6 of 10. Ten runs each can't tell these apart.
