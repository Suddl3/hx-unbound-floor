# UI internals

This note covers the Floor's on-screen UI and front panel: the render task and its buffer flip, views, layers and
overlays, the framebuffers, input events (keys, knobs, the four detect inputs), the records sent to the panel MCU,
the drawing and widget calls, the signal-flow (home) screen, the model browser, and the path a parameter knob turn
takes. It applies to firmware 3.80.0 only. All addresses are in Entry 0 (the ARM main program). The UI code is in
SDRAM (`0x28xxxxxx`); the kernel is in local SRAM (`0x1000xxxx`). ARM code is Thumb, so the addresses here are even;
add 1 to call one. FINDINGS.md already has the render loop, framebuffers, image widget, event post, the key codes
scanned on the unit, Focus View and the DSP meter; this note builds on those. Related notes:
[global_settings.md](global_settings.md), [footswitches.md](footswitches.md) (per-preset labels and colours),
[panel.md](panel.md) (what the panel MCU does with the LED and strip records), [fonts.md](fonts.md) (text and
fonts), [pictures.md](pictures.md) (the picture store) and [peripherals.md](peripherals.md) (Global EQ, tempo,
L6 Link, Variax).

## At a glance

One render pass, from a redraw request to the next frame:

```mermaid
sequenceDiagram
    participant A as any task
    participant R as render task 0x28089e60
    participant L as LCD driver
    participant D as GPDMA channel 7
    A->>R: request bytes (0x2808a060), semaphore 0x281752e8
    R->>R: paint the first shown layer and view node into back buffer k
    R->>L: hand over buffer k (0x100032f8)
    L-->>R: vsync
    R->>R: flip: the other buffer becomes the back buffer
    R->>D: copy list 0x281729cc + 0x320 x new index
    D-->>R: done (semaphore 0x2817300c)
    Note over R: both buffers now hold the frame just shown
```

## Key facts

### Screen, render task, views

- **Render task.** [verified offline] The task is `0x28089e60` (priority `0x14`). It waits on the semaphore
  `0x281752e8`, then reads and clears two request bytes: `0x28175304` (views) and `0x281752f0` (layers). For each
  requested list it paints the **first** node, in registration order, whose shown bit is set (FINDINGS.md says
  "topmost"; only one node is shown at a time, so it rarely matters).
- **Flip and back-buffer copy.** [verified offline, emulated] After painting back buffer k the task hands k to the
  LCD driver (`0x100032f8`), waits for vsync, flips the index at `0x28173654`, then copies the frame just shown into
  the new back buffer by DMA (GPDMA channel 7, list `0x281729cc + 0x320 * new index`, started by `0x10005864`, all
  `0xbb800` bytes) and waits for it on `0x2817300c`.
  - So **both buffers hold the same picture when a paint starts.** Content drawn over a view (such as the DSP meter)
    needs no per-buffer bookkeeping: one record of what was drawn last, wiped once, is enough.
  - Drawing outside the render task (a show handler using `0x2808a02c`) writes the back buffer; it appears with the
    next render pass, and the copy after that flip carries it into the other buffer.
- **Back-buffer clear.** [verified offline, emulated] `0x2808a0e0` (under mutex `0x2817590c`) blacks out the whole
  back buffer with a DMA fill on channel 7 (list `0x28173014 + 0x320 * index`, started by `0x10005958`) and waits on
  `0x2817300c`, which the channel's completion callback `0x28089820` gives. View show handlers call it before a full
  redraw (model browser, home, Global Settings). For drawn-over content: after a view change the screen starts black,
  so it must draw itself again rather than assume its old pixels are still there.
- **Views, layers, overlays.** [verified offline] A view or layer node is `0x18` bytes:
  `{u32 state (bit 0 = shown), paint(fb, data), handler(bit, on, data), data, prev, next}`. An overlay node is
  `0x14` bytes, `{state, handler, data, prev, next}`, with no paint function [emulated].
  - Register views with `0x2808a974(paint, handler, data)` (list `0x28175908`), layers with `0x2808a9d0` (list
    `0x281739e0`), overlays with `0x2808aa2c(handler, data)` (list `0x281737a0`).
  - **Pool sizes** [verified offline, emulated]: each pool has an 8-byte header and hands out **63 views, 21 layers
    and 15 overlays** (earlier notes said 64 / 22 / 16). App init `0x280933bc` registers 8 views, 12 layers and
    3 overlays, leaving 55, 9 and 12 free.
  - `0x2808a854` / `0x2808a8b4` / `0x2808a914` (view / layer / overlay) check that the node is in its pool, set or
    clear a state bit, then call the node's handler [emulated]. Every layer shares the paint `0x28090090`, which
    draws the 6-knob parameter panel (`0x280cc764`).
  - Current nodes: view `0x28185244`, layer `0x2818523c`, overlay `0x28185238` (`0x28092934(n)` tests overlay n);
    current view index byte `0x28185241`.
- **The eight views.** [verified offline] Nav index (the argument of `0x28092b54`) -> node variable (filled by app
  init `0x280933bc`) -> screen. An earlier version of this note had the index and node shifted for six of the eight
  views (it put the model browser at view 6): app init stores each node only after the next register call has
  started. Three reads agree on this table: the nav switch in `0x2808f724`, the change fan-out switch in
  `0x2809016c`, and the footswitch functions (tuner = view 6 + layer 7, Command Center = view 2 + layer 6).

| Nav index | Node variable | Screen | View data |
|---|---|---|---|
| 0 | `0x2818dbd8` | home (signal flow) | `0x2818c21c` |
| 1 | `0x2818a2e4` | model browser | `0x28188eb8` |
| 2 | `0x28180670` | Command Center | `0x281805b0` |
| 3 | `0x28188da8` | Global Settings menu | |
| 4 | `0x2818c100` | setlist | `0x2818ad84` |
| 5 | `0x2818ac14` | save / rename | `0x2818a380` |
| 6 | `0x2818f7a0` | tuner | `0x2818f73c` |
| 7 | `0x281887f8` | Global EQ | `0x28188710` |

- **Layers.** [verified offline, except 3, 5 and the role of 9: inferred] 1 block inspector (title bar + 6-knob
  panel), 3 save / rename inspector, 4 Global Settings page, 5 setlist inspector, 6 Command Center inspector, 7 tuner inspector,
  8 Global EQ inspector (`0x280c2a14`), 9 a confirmation panel (`0x280d8894`, below), 10 tempo inspector
  (`0x280ddf50`), 11 Controller Assign, 12 Bypass Assign. Layer 2 is unidentified. Overlays drive the footswitch
  scribble strips and LEDs [inferred].
- **Navigation.** [verified offline] To ask for a view, call `0x28092b54(view 0..7)`; for a layer,
  `0x28092bac(layer 1..12)`; for an overlay, `0x28092c04(overlay)`. Each call sets a bit in the mask `0x2818f830`
  and wakes the app task `0x2808ff54`, which drains its work items under the listener mutex; `0x2808f724` applies the
  change. "Go home" is view 0 plus layer 1. The view indexes 0..7 are hard-coded in `0x2808f724`.
- **Framebuffers.** [verified on a unit; published] 800x480, 16-bit RGB555 (`R<<10 | G<<5 | B`), row pitch `0x640`
  bytes. Two buffers, `0x285a3f50` and `0x2865f750`; back-buffer index at `0x28173654`. Get the back buffer with
  `0x2808a010` (no lock), or `0x2808a02c` (takes mutex `0x2817590c`) and release with `0x2808a054` [verified
  offline]. Colour arguments are 24-bit `0x00RRGGBB` (`0xFFFFFF` = no tint). Every draw call takes an anchor byte
  0..8, a 3x3 grid row by row: 0 = top-left, 4 = centre, 8 = bottom-right.

### Input

- **Events.** An event is 8 bytes: `{u8 class, u8 code, 2 unused, s32 value}`.
  - The post `0x2808b668` calls every listener of that class at once, in the posting task, under the mutex
    `0x28175a08`, so one code can act in several places at once (home view, block inspector, app listener). While
    the byte `0x28177adc` is set it drops classes 1, 2 and 6. [verified offline]
  - A listener is `{8-byte list node, +8 handler(ev, ctx), +0xC ctx, +0x10 u8 class, +0x11 name}`. Register with
    `0x2808c1a4` (or `0x2808c1e4` with a name); unregister with `0x2808c248`.
  - Classes: 1 key, 2 encoder (signed delta), 3 the 10 ms tick (the app times bypass actions with it,
    `0x2808fe58`), 5 detect inputs (below), 6 expression pedal (float). Class 4 code 0 sets global parameter 157
    (`0x9d`) as a float (`0x2808fe30`) [verified offline]; that it is the volume knob is [inferred].
- **Key and knob codes.** The panel buttons and encoders arrive as ready-made events from the front-panel MCU
  (task `0x2808b788`). Class 1 key values: 1 press, 2 release, 3 release before hold, 5 hold (about 1 s).
  - Key codes [verified on a unit; published]: 0 Save, 1 Menu, 2 Home, 5 Action, 7 page right, 9 / 10 / 11
    joystick down / left / right, 12..17 knob 1..6 press, 18 preset knob press, 19 joystick press, 31 TAP,
    `0x20..0x2C` footswitches. From the code [verified offline]: 8 is joystick up; in the browser 3 jumps to Amp.
  - **4 = Bypass**: on the home view and in the browser a release toggles the block's bypass [verified offline]. The
    block inspector's key listener `0x280afffc` arms a flag on press. On a hold, the app listener `0x280919d8`
    toggles the byte read and written by `0x281506ac` / `0x281506d4`, the Global EQ on/off getter and setter
    [verified offline], so a BYPASS hold turns Global EQ on or off [inferred: `0x280919d8` is not fully read]. The
    on-unit key scan saw no clear effect from 4 or 8 on the home view (open question 7).
  - **5 = Action**: in the Global Settings page inspector (`0x280c3838`) a press and release toggles the restore /
    factory-reset page (mode byte `+0x44`) [verified offline, emulated]. On the home screen it belongs to the block
    inspector layer, not the home view [verified offline].
  - **6 / 7 = page left / right**: Global Settings pages [verified offline, emulated]; in the block inspector a
    release of 6 or 7 calls `0x280afcd0` / `0x280afde4`, and both together are a chord [verified offline].
  - Class 2 codes: 0..5 the six knobs, 6 the preset knob, 7 the joystick encoder [verified offline]. The app's key
    listener sets `0x28188dac` while the joystick is held down on the home view; the app's class 2 listener
    `0x2808ffbc` handles only code 7 and, while `0x28188dac` is set, sets `0x28188dad` ("turned while held"), which
    the inspector knob listener and the home view read [verified offline].
  - The panel buttons' own LEDs are GPIO outputs set by `0x2808c0a4(key code, on)` [verified offline].
- **Detect inputs (class 5).** [verified offline, emulated] Every 10 ms `0x2808b6c0` compares four GPIO inputs
  (GPIO0 pin 10, GPIO1 pin 8, GPIO7 pin 4, GPIO6 pin 28 = codes 0..3) with the state word `0x28175a90`. On a change
  it posts `{class 5, code k, value 7 = pin high / 6 = pin low}` and writes a DSP parameter (1 / 0): codes 0 and 1
  to `0x108c` / `0x108d` on DSP 1, codes 2 and 3 to `0xf60` / `0xf61` on DSP 0 (table `0x2808c4a0`). `0x2808c2b0`
  resolves those parameters at boot and sets the gate byte `0x28175ad8`; nothing is posted before. The only class 5
  listener found is the factory test `0x280804a0`, which reports over MIDI.

### Panel MCU: LED rings and scribble strips

[verified offline, emulated] The task `0x28089844` (priority `0x28`) wakes on a semaphore, copies the records marked
dirty and sends each one to the panel MCU through uiComm `0x100028c0`. What each footswitch shows per preset is in
[footswitches.md](footswitches.md); what the panel does with each record (blink timing, strip fonts and icons, the
displays) is in [panel.md](panel.md).

- **LED records**: 12 x 12 bytes at `0x281751c0`, `{u8 index, u8 mode, u16 0, u32 word, u8 colour[3], 0}`, message
  type 3. Setters: `0x2808a130` (word `+4`), `0x2808a17c` (colour `+8`), `0x2808a1d8` (mode 0..3 stored as
  1 / 2 / 6 / 10; callers use 0 = off, 1 = on). Panel side [verified offline, panel firmware]: 1 off (colour kept),
  2 steady lit (word ignored), 6 blink in phase with every other mode-6 ring, 10 free-running blink; in the blink
  modes the word is the period, one cycle about 0.9 x word ms [inferred from the panel loop's timing].
- **Seen on a unit.** [verified on a unit, 2026-12-01, read-only memory reads] The strip and ring records hold the
  visible text and colours (footswitches.md has the values); mode 2 marks the selected preset; the TAP record held
  word 500 at 120 BPM in mode 2. The panel ignores the word in mode 2: the TAP flash comes from the main program
  switching the ring between modes 1 and 2 (`0x280dd6dc` / `0x280dd73c`) [verified offline]. The unselected preset
  rings were in mode 1 with a colour set; what they look like is open question 3.
- **Strip records**: 13 x `0x4a` bytes at `0x28174a38` (0..11 = FS1..FS12, 12 = the EXP indicator),
  `{u8 index, u8, u16 flags, ..., +8 text[0x15], +0x21 line 0 [12], +0x31 line 1 [12]}`, message type 2. Setters:
  `0x2808a420` (text), `0x2808a524(strip, line, str)`. Flags [verified offline, panel firmware]: 2 title text,
  4 line 0, 8 line 1, `0x10` / `0x20` icon A / B, `0x40` clear the strip first, `0x80` fill it white, `0x100` /
  `0x200` inverted on / off. `0x2808a264` sets `0x40` and, if it was already pending, drops the per-field bits: it
  blanks the strip (neither a toggle nor a plain "resend", as earlier names said). A full redraw sends `0x40` with
  the field bits; a field update without it leaves old pixels wherever a shorter new text does not cover them.
- **Block-family colours.** `0x2808ad58(block type, lit)` returns a pointer to three colour bytes (not an image
  index, as an earlier name said). Callers copy them into the footswitch LED colour (`0x2808a17c`) and into a stomp
  footswitch record (`+0x21`).

| Block family | Lit | Unlit |
|---|---|---|
| Distortion | `d0af00` | `080600` |
| Dynamics, EQ | `84ff00` | `080c00` |
| Modulation | `0032ff` | `00040d` |
| Delay | `06ff00` | `010900` |
| Reverb | `ff2d00` | `100400` |
| Pitch, Synth, Filter, Wah | `3200ff` | `03000b` |
| Volume, Pan, Send, Return, FX Loop | `00ff80` | `000d06` |
| Amp, Preamp, Cab | `ff0003` | `0c0002` |
| IR | `ff0028` | `0b0007` |
| all others (Input, Output, Split, Join, Looper, None) | `6bffce` | `07100c` |

### Drawing and widgets

- **Draw calls.** [verified offline] Hold the GUI mutex (`0x2808ee38` / `0x2808ee44`) whenever you touch widgets.
  - `0x2808cfd8(fb, x, y, w, h, rgb24, anchor)` fills a rectangle; `0x2808d170(fb, x, y, w, h, anchor)` clears one.
  - `0x2808c760(fb, str, maxLen, x, y, font, rgb24, anchor, keyed)` draws text, over several lines. Pass keyed 1
    for text over a picture; the stock labels pass 0, which paints each glyph cell's background black [verified
    offline, emulated]. Keep text to ASCII `0x20..0x7a`, single `\n` line breaks, and inside the screen. Fonts
    0..4: 10 regular, 13 bold, 23 bold, 13 light, 23 light; glyphs and measuring are in [fonts.md](fonts.md).
  - `0x2808cbec`, `0x2808cccc` and `0x2808ce7c` draw an image: plain, tinted, or keyed (pixel 0 is transparent),
    taking `(fb, stream, x, y, w, h, [rgb24,] anchor)`. `0x2808af14(index, &stream, &size)` opens a picture-store
    image. Entry 9 (the pixels) is read into a 16 MiB RAM window at boot [verified offline, pictures pass]; whether
    every glyph draw is served from that window is [inferred]. Format and adding pictures: [pictures.md](pictures.md).
- **Widgets.** [verified offline] Each widget owns a `0x28`-byte dirty object (mark `0x2808ee28`, erase the old area
  `0x2808eddc`). A widget is drawn only when it is both dirty and visible.
  - Image widget, `0x24` bytes: `{index, resolved index, tint, x, y, w, h, u8 anchor, u8 visible, dirty*}`. Calls:
    init `0x2808e78c(img, dirty)`, setImage `0x2808e604(img, index)`, setPos `0x2808e678`, setVisible `0x2808e744`,
    paint `0x2808e56c(fb, _, img)`.
  - Text label, `0x30` bytes: `{str, maxLen, x, y, w, h, font, rgb24, anchor, own buf, s16 spread, visible,
    dirty*}`. Calls: init `0x2808e200`, setText `0x2808df40(lbl, str, maxLen)`, setPos `0x2808e008`, setFont
    `0x2808e0b0`, setColor `0x2808e080`, setVisible `0x2808e1b0`, paint `0x2808de84`.
  - Rectangle (`0x1c` bytes), image list and text list follow the same pattern.
- **Slider.** [verified offline, emulated] `0x5c` bytes: `+0 x, +4 y, +8 u8 anchor, +9 u8 bipolar, +0xa u8 mode,
  +0xc fill colour, +0x10 track colour, +0x14 w, +0x18 h, +0x1c thumb colour, +0x20 / +0x24 thumb w / h,
  +0x28 / +0x2c thumb x / y, +0x30 float value, +0x3c u8 markers, +0x3d u8 visible, +0x58 dirty*`.
  - Calls: init `0x2808ddf8(s, dirty)`, setValue `0x2808d8f8(s, value)` with the float 0..1 in **r1** (not s0),
    setPos `0x2808db28`, setSize `0x2808dbec`, setColors `0x2808dc4c` (fill and track), setThumbColor `0x2808dd50`,
    setThumbSize `0x2808dcf0`, setBipolar `0x2808db84`, setVisible `0x2808ddb8`, paint `0x2808d2b4`.
  - The thumb sits at `x - anchor offset + value * (w - thumb w)`. Unipolar: fill colour left of the thumb, track
    colour right. Bipolar: track colour between the centre and the thumb, fill colour outside.
  - The parameter panel (`0x280ce02c`) makes six bars of 118 x 4 at x `0x41 + 0x86 * k`, y `0x1a9`: fill `6b6b6b`,
    track `4d4d4d`, thumb `979797`.

### The signal-flow (home) screen

Two objects: a grid model that mirrors the preset's blocks, and the view that draws it and takes the keys.
[verified offline unless tagged]

- **Positions.** A block position is `20 * path + n`: n = 0 input A, 1..8 row A, 9 output A, 10 input B, 11..18
  row B, 19 output B (as in HelixCore). With the selection's row byte 0, 10 is the split icon and 19 the merge icon.
  Column 0..15 to position `0x280d1af8`, position to column `0x280d1b24`.
- **Grid model** `0x2818c104` (`0x118` bytes, getter `0x280928a4`, init `0x280d36f0`). For path p and column col:
  `+0x4d + 16p + col` browser category (0 = empty), `+0x2d + 16p + col` bypass, `+0x70 + 4 * pos` model id (`0x2f2`
  = empty), `+0x21 + p` / `+0x23 + p` split / merge column (8 = none), `+0x25 + p` row B in use, `+0x2b + p` split
  bypass, `+0x113` freeze (core changes do not rebuild the grid while set). `+0x27 + p` / `+0x29 + p` are input-B /
  output-B flags [inferred: exact meaning open].
  - `0x280d1d38(model, path)` rebuilds a path from HelixCore. The change callback `0x280d1e7c`, called by the app
    fan-out `0x2809016c` before the view's, keeps it current: 1 / 3 (preset loaded) rebuilds both paths; 5 / 10 and
    5 / `0xf` (model at a position), 5 / `0x11` (bypass), 5 / `0x12` (split bypass), 5 / `0xe` (path). The
    preset-manager message 3 / `0x13` (selection changed, +4 new, +8 old position) also moves the I/O meter to the
    new block. Tick listener `0x280d19f8`: 15 ticks after the last cursor move it refreshes the model list for the
    new selection (`0x2814babc`).
- **Selection.** Position u32 at `0x281f1f58 + 0xd8`, row byte at `+0xdc` (under the DSP model lock). Read with
  `0x281043e8`; set with `0x281043ec(pos, row)`, which stores both and posts 3 / `0x13`.
- **View** `0x2818c21c` (`0x19bc` bytes): init `0x280d7488`, show / hide handler `0x280d7360` (earlier notes gave
  `0x280d735c`), paint `0x280d6be8` (redraws only changed widgets), full refresh `0x280d5ef4`, change callback
  `0x280d6064`.
  - Each path is painted as a whole (`0x280d42e0` paints, `0x280d41c4` erases, `0x280d3754` invalidates): grey row
    lines and connectors (`+0xd74..+0x10a4`), eight corner images (`+0x11b4 + 0x260p`), 16 block images (`+0x64 +
    0x4c0p + 0x4c * col`, x = 103 + 85 * (col & 7)), input A / B (`+0x9e4` / `+0xa30`), output A / B (`+0xb14` /
    `+0xb60`), split (`+0xc44`) and merge (`+0xcdc`) icons. Path centres y 126 and 270 (`0x280d8544`), rows 36
    above and below. Layout `0x280d38a0(view, path)`; lines `0x280d488c` [inferred: not read in full].
  - Block pictures: table `0x280d837c[category * 6 + i]`, i = 0 normal, 1 selected in move mode, 2 selected, plus 3
    when bypassed; Send / Return (category 17) and Looper (18) have their own sets; an empty slot is drawn only when
    selected. **There is no cursor widget**: the outline is the selected block's "selected" picture.
  - Single-path mode (byte `0x2818f624` = 1, path in `0x28093ed0`) paints one path, rows at y 162 / 234
    [inferred: what turns it on is not traced].
- **Title bar.** Preset number `+0x16c0` and name `+0x16f0`; "Bypass Assign" `+0x1720` / "Controller Assign"
  `+0x1750` replace them while layer 12 / 11 is up or the block inspector's mode is 3 (`0x280d5ac0`). Snapshot icon
  `+0x18bc`: picture `0x1ec + 2 * snapshot`, plus 1 when setting 73 Snapshot Edits = 1 (`0x280d56e0`). Global EQ
  indicator `+0x1870`: shown while setting `0xcb` = 1. `+0x1820`, set on block edits (`0x280d5d14`), is most likely
  the "edited" mark [inferred]. `+0x1674` shows in move mode.
- **Keys** ("sfv-sw" `0x280d5214`; like the two listeners below, added on show and removed on hide).
  - 8 / 9 cursor up / down between rows and paths (`0x280d2c80`); 10 / 11 left / right through the input, split,
    slots, merge and output stops (`0x280d285c`). Both end in `0x281043ec`.
  - Move mode (block inspector byte `0x28185254 + 0x60` = 1 or 2): 10 / 11 move the block or the split / merge one
    place (`0x280d23b0`, via `0x28139144` / `0x28138f94`, `0x28139e14`, `0x2813a2a8`); 8 / 9 move it to the other
    row or path (`0x280d3428`) [inferred for that call's rules].
  - 4 = BYPASS: the press arms a flag, the release toggles the block (`0x2813a7ec` reads, `0x2813a894(preset, pos,
    on)` writes); on the split icon it toggles the split bypass (`0x2813a0c8` / `0x2813a134`); on a looper block it
    opens the looper footswitch overlay. Save (0) pressed while BYPASS is held toggles setting 73.
  - Joystick release (19): leaves move mode; otherwise, if the joystick was not turned while held, it preselects the
    block's favorite (`0x280b2a38`) and opens the model browser (nav view 1 + layer 1), which writes the model.
  - Codes 3, 5 and 6 are not handled here; releases and holds of 12..17 only cancel an armed BYPASS.
- **Encoders** ("sfv-enc" `0x280d5c30`). Code 6 (preset knob) steps a pending preset 0..127; the tick listener
  "sfv-tk" `0x280d56b8` loads it (`0x28104484`) 30 ticks after the last turn. Code 7 (joystick wheel) moves the
  cursor when held with setting 104 Joystick Encoder = 0, or not held with 104 = 1; otherwise the block inspector
  takes the turn [inferred for that last part].
- **Blocks.** The home view never creates or deletes a block; it only moves them in move mode. Adding is "select a
  slot, release the joystick, pick in the browser"; clearing goes through the browser (None) or the block
  inspector's Action panel `0x280acb44` [inferred].
- **Layer 9** (data `0x28180674`, handler `0x280d8894`): a confirmation panel for "Copy Snapshot" and "Swap all
  assignments on footswitches" (`0x280d9570`, `0x280d9680`, `0x280bcb90`) [inferred: not read in full].

### Other screens

- **Global Settings, checked by emulation.** [verified offline, emulated] Running the page inspector on the stock
  image: page counts {4, 2, 2, 1, 1, 1} (`0x280c3e74`), keys 6 / 7 stop at the first and last page, and every knob
  resolves to the setting ID in the stock page tables, except two on the first page: Preferences knob 6 (ID 128)
  queues an app request carrying layer 9's data `0x28180674`, and MIDI/Tempo knob 6 (ID 15) depends on
  `0x2809305c`. The inspector's header icons are the u32[6] at `0x280c3ea4` (not the grid's icons).
- **Global EQ (view 7).** [verified offline] A static picture, the title and the on icon; no curve is drawn. Its
  knobs are layer 8. See [peripherals.md](peripherals.md).
- **Model browser.** [verified offline] View 1: data `0x28188eb8` (built by `0x280cc1bc`), handler `0x280cba0c`,
  paint `0x280cb84c`. Key listener `0x280cb230` (up, down, left, right, press); knob listener `0x280cb748` (joystick
  encoder only); core notifications `0x280c9d78`.
  - **Modes 3 / 4 / 5.** Besides the category and model columns, the view shows three short lists: mode 3 = split
    type (Y, A/B, Crossover, Dynamic = preset ids `0x101`, `0x100`, `0x102`, `0x233`; step `0x280cae70`); mode 4 =
    input source (17 entries, names at `0x28084d0c`; step `0x280caf38`, greying via `0x28148fd4`); mode 5 = output
    destination (13 entries, names at `0x28084f94`; step `0x280cb054`). The core notifications match: kind 7 input,
    kind 8 output, kind 5 / sub `0xb` split type, kind 5 / sub `0xa` model change.
  - **mlist_outputAvailable** `0x28147b58(core, output, &ok)`: Send 1/2 is blocked while either DSP's flags at
    `+0xab4` have any of `0x13` set, Send 3/4 for `0x2c`; all others pass. Path 2A / 2B / 2A+B are checked separately.
  - **Lists.** One static array per (category, subcategory): pointers at `0x28134220`, counts at `0x28134350`
    (76 entries each). An item is `0x30` bytes: `{u32 btype, u32 model, i32 second model or -1, u16 preset id,
    name[26], u8 available @+0x28, u32 DSP cost @+0x2c}`. **`item+0x2c` is the model's DSP cost**, written at boot by
    `0x2814bb30` (called from app init at `0x28093962`); it is 0 in the image.
  - Scrolling (`0x280caa00`) skips unavailable items and assigns each model to the block right away (`0x28148a84`).
    The block remembers the category and subcategory it came from (15 = IR, 12 = Amp).
- **Hiding or greying browser items.** [verified offline: the mechanism] `0x2814b604` recomputes availability for a
  block whenever the browser or inspector is shown. `0x2814babc` calls it (at `0x2814bae6`) and is called from
  14 places, so edits to `item+0x28` made anywhere else do not survive.
  - It visits categories 2..18 only (None and Favorites untouched; Looper only on its own path or when unused). Rules:
    at most 2 amps / preamps per DSP, the cab and IR counts, a per-DSP mode that restricts Amp+Cab, Amp or Preamp,
    Send and Return once each, some preset-id lists, then the DSP budget (`0x28135070`: used + item cost - current
    cost <= 9000).
  - It writes `item+0x28` (shared by both paths) and sets a subcategory's bit in `0x284e6660[path * 19 + cat]`
    (path = block id / 20) only when that subcategory has an available item; the category column tests the word for
    non-zero.
  - **Recipe** [inferred]: hook right after the `bl 0x2814b604` at `0x2814bae6`, still under the model lock. Clear
    `item+0x28` of the items to hide, clear the bits of subcategories left empty, zero the category word if none is
    left. Greyed items stay in the list (drawn grey by `0x280c9928`); the step functions skip them.
  - To remove an entry completely, edit the lists in the image: two boot passes read them once, `0x2813e6f4`
    (preset id below `0x341` to item; later lists overwrite earlier ones) and `0x2814bb30` (costs, first subcategory
    bits); everything else reads them live through the counts.
  - **A custom NAM subcategory** (a third Amp subcategory, index 2) needs no code change [verified offline]: both
    boot passes loop over the subcategory and item counts, and its items get their model's cost and fall under the
    Amp rules. Reusing stock amp preset ids only affects the block-type lookup, which gives Amp either way. A new
    top-level category hits many limits of 19.

### The knob step and the filter hook

- **Knob step path.** [verified offline] There is no IR/NAM slot list. The slot is the block's first parameter
  (1..128), turned with knob 1. A turn goes: inspector knob listener `0x280ae6d8` -> `0x280ab060` ->
  `core_adjustParam` `0x2814b134` (takes the core lock) -> `core_stepParam` `0x2814ad70`, whose call to `0x28122a48`
  at `0x2814ae34` computes the new value. The value goes out through `0x28120ea4` for every parameter [emulated];
  `0x2813ba7c` then passes a notification (kind 6, sub `0x14`, block, parameter, value) to the core's callback.
- **setting_step `0x28122a48`.** [verified offline, emulated] Arguments: `(ctx, metadata, current {u8 kind, u32
  value}, delta, [sp] output, [sp+4] layout, [sp+8] detent)`. (Earlier notes called the last two "is int" and
  "accel".) Layout 1 is a model parameter's metadata (kind `+0xc`, min `+0x14`, max `+0x18`); layout 0 a
  second-model record (kind `+8`, min `+0x14`, max `+0x1c`).
  - Kinds: 1 bool (positive delta gives 1, negative 0); 2 int (current + delta, clamped; when max - min is over
    `0x80` the step is delta * range / 50, rounded: 0..1000 with delta 3 gives +60); 3 float (unit-class step tables
    at `0x28121614`: 0.02 for class 0 on 0..10). Any other kind returns -47.
  - **Detent**: with the flag set the value moves one step per **4 counts**. The counter is one global word,
    `0x282c61d4`, shared by all knobs. A block-parameter knob turn uses layout 1 with the detent on.
- **The IR path inside the knob step.** [verified offline, emulated] For category 15, knob 1 (IR Single, or Dual
  slot A) or parameter 6 (Dual slot B), after the value has gone out, `0x2813cc14` fills a `0x5c`-byte descriptor
  (`+0` block id, `+4..+0x10` slot values A, B, A, B, `+0x14` / `+0x35` the IR id strings of A / B, `+0x58` count
  1 or 2) and `0x2813cbc8` stores it in **the core's 4-entry IR table** at `core+0xa98` (stride `0x5c`, by block id
  or the first free entry). Neither loads an IR into the DSP (earlier names said they did). Emulated: IR Single knob 1
  gives (6, 0, 6, 0) count 1, IR Dual knob 1 (6, 9, 6, 9) count 2, Dual parameter 6 (5, 8, 5, 8); other parameters
  and Amp blocks never reach this code.
- **Filter hook.** [verified on a unit: PR #37 patches the 8-byte window at `0x2814ae30` that holds this call] Wrap
  the 4-byte call at `0x2814ae34`.
  - **Frame at the call** [verified offline, emulated]: r0 = `core+0x505c`, r1 = metadata (`sp+0x4c`), r2 = current
    value (`sp+0x30`; old value at `[sp+0x34]`), r3 = delta; `[sp]` = output (`sp+0x38`; new value at `[sp+0x3c]`),
    `[sp+4]` = layout, `[sp+8]` = detent. Preset id `[sp+0x80]`, category `[sp+0x88]`, subcategory `[sp+0x89]`,
    parameter index (knob + 6 x page) `[r4+4]`. All offsets are from the caller's SP.
  - **Stack-argument rule**: a wrapper that pushes anything must place copies of the caller's `[sp]`, `[sp+4]` and
    `[sp+8]` at its own `[sp]`, `[sp+4]`, `[sp+8]` before calling `0x28122a48` (or call it with SP back at the
    caller's level).
  - With the detent on, every call feeds the shared counter and the value moves only every fourth count; a wrapper
    that skips slots should step the value itself rather than call `0x28122a48` again [inferred].
  - Don't take the IR mutex `0x2818f8b8` there: the core lock is already held, and taking it would reverse the lock
    order. A BL from here can't reach the local-SRAM caves, so jump through a relay in SDRAM.
  - Editor, preset and snapshot changes take other paths and are not filtered.

### Repaints and recipes

- **Forcing a repaint.** [verified offline] `0x2808a060(view, layer)`: argument 0 is the **view** flag, argument 1
  the **layer** flag; `0x2808a0ac()` asks for both. An incremental view also needs its widgets invalidated first
  (its refresh or show handler). Focus View gets a full redraw by posting keys 19 then 2 (a menu round trip).
  [verified on a unit; published]
- **Safe recipes.**
  - Global key or knob action: fill a `0x1c`-byte listener in RAM and call `0x2808c1a4` once, for example from a
    hook at the end of app init `0x280933bc`. No stock path is changed. Check which listeners already use the code
    (home view, block inspector `0x28185254`, app listener `0x280919d8`) first.
  - Drawing over a view: replace the node's paint pointer (node+4), call the stock paint, then draw. Keep one record
    of what you drew and wipe it before the stock paint; after a show handler has cleared the back buffer, draw
    everything again [inferred from the flip and clear above].
  - New full-screen view: register it at boot. To show it, hide the current view and show yours. Register your
    listeners on show and unregister them on hide. Leave when Home is pressed.
  - Model column look: `0x280c9798` (row drawing) or `0x2814786c` (row name source).

## Hook points

- **Home grid for a feature** (DSP meter, icons): read `0x2818c104` (`+0x4d`, `+0x2d`, `+0x70`, `+0x21` / `+0x23`)
  instead of calling HelixCore inside a paint; to keep per-block state, follow 1 / 3, 5 / 10 and 5 / `0x11` by
  wrapping `0x280d1e7c` [inferred].
- **Selection and cursor:** `0x281043e8` / `0x281043ec(pos, row)`; `0x280d285c` / `0x280d2c80(0x2818c104, path,
  +1 or -1)` [verified offline].
- **Home repaint:** `0x280d3754(view, path)` then a view redraw (`0x2808a060(1, 0)`), or `0x280d5ef4`; the refresh
  alone loses the stock selection outline (FINDINGS.md) [verified offline].

## Open questions

1. How the parameter panel shows the IR/NAM slot value (number or name). Reading `0x280adca8` / `0x280aeda0`.
2. Which jacks the four detect inputs are, and whether 7 (pin high) means a plug is in. A live read-only look at
   `0x28175a90` while plugging cables, or class 5 events in the event log.
3. What a mode-1 ring with a colour set looks like: the panel firmware turns it off, but the unselected preset
   rings were read in mode 1 with the Amp colour. Look at the unselected preset switches while reading
   `0x281751c0`.
4. Who reads the core's IR table at `core+0xa98`. Static reading outside the UI, then the DSP memory reader.
5. Which screen layer 2 is, and what Preferences knob 6 (layer 9's data, the confirmation panel) and MIDI/Tempo
   knob 6 (`0x2809305c`) do. Reading `0x28092d4c` and `0x2809305c`. (View 7 is answered: the Global EQ screen.)
6. Which button sends key code 3 (the browser treats it as "jump to Amp"), and a code-side confirmation of 18 and
   31, named from the unit scan only. A live event log while pressing each button.
7. Keys 4 and 8 on the home view: the code makes 4 a bypass toggle on release and 8 a cursor up, but the on-unit
   key scan saw no clear effect from either (its selection may have been an empty slot or an input / output stop).
   Press and release 4 with a real block selected, and 8 with the cursor on row B.
8. What turns single-path mode on (`0x2818f624`) and what the grid's `+0x27` / `+0x29` flags mean. A static read of
   the writers of `0x2818f624`, or a read-only look at the grid with a split preset loaded.

## Addresses

The addresses this note uses (**M** = inferred). The full high-confidence lists are in [addresses/](addresses/).

| Address | Name | | What |
|---|---|---|---|
| `0x100028c0` | uiComm_send (main) | H | waits for GPIO6\[24\] (= panel P3.0) to toggle, sends header {min(len,128), type} and payload |
| `0x10005864` | gpdma_startCopy | H | (list): programs ch7 from the first descriptor (the render task's post-flip copy) |
| `0x10005958` | gpdma_startFill | H | (list, value): stores value at 0x10081b84, programs ch7 (0x400021e0) from the first descriptor, config 0xc001; polls only if ch7 has no callback |
| `0x280804a0` | bon_onClass5 | H | BON factory-test class 5 listener (only class-5 listener found); reports over MIDI |
| `0x28089820` | uiDisplay_dmaDoneCb | H | GPDMA ch7 completion callback: gives sem 0x2817300c |
| `0x28089844` | uiDisplay_stripTask | H | task: waits sem 0x281752fc; copies dirty ring records to 0x28175250 and sends each with uiComm 0x28156a40(3, rec, 0xc); copies dirty strip records to 0x28174dfc, clears ... |
| `0x28089e60` | uiDisplay_renderTask | H | GUI paint loop: waits sem 0x281752e8, paints first visible layer node (list 0x281739e0) and view node (list 0x28175908) into back buffer, flips |
| `0x2808a010` | uiDisplay_backBufferNoLock | H | returns 0x285a3f50 + 0xbb800*\[0x28173654\] |
| `0x2808a02c` | uiDisplay_lockBackBuffer | H | takes mutex 0x2817590c, returns back buffer address |
| `0x2808a054` | uiDisplay_unlockBackBuffer | H | gives mutex 0x2817590c |
| `0x2808a060` | ui_requestRedraw | H | (view, layer): ORs \[0x28175304\]/\[0x281752f0\], signals render sem |
| `0x2808a0ac` | ui_requestRedrawAll | H | sets both request bytes |
| `0x2808a0e0` | uiDisplay_clearBackBuffer | H | Under mutex 0x2817590c starts GPDMA ch7 with the fill list 0x28173014+0x320*idx (source = fixed word 0x10081b84 set to 0, no src increment), waits for sem 0x2817300c ... |
| `0x2808a130` | uiDisplay_setLedRingValue | H | (see the note) |
| `0x2808a17c` | uiDisplay_setLedRingColor | H | (fs<12, 0x00BBGGRR): stores R,G at +8 and B at +0xa of the ring record, marks dirty, signals the strip task (sem 0x281752fc) |
| `0x2808a1d8` | uiDisplay_setLedRingMode | H | (fs<12, m): m 0->code 1 (off), 1->2 (lit), 2->6, 3->10 at record +1, marks dirty, signals |
| `0x2808a264` | uiDisplay_stripBlank (main) | H | sets strip flag 0x40 (panel: clear first); if already pending drops field bits 0xbe, i.e. blanks the strip (rename of uiDisplay_toggleStripFlag40) |
| `0x2808a420` | uiDisplay_setStripText | H | (strip<13, str) guard, worker 0x2808a426: copies up to 21 chars + NUL to record +8, sets bit 2, signals; line text 0x2808a524/0x2808a52a (12 chars at +0x21+0x10*line) |
| `0x2808a524` | uiDisplay_setStripLine | H | checked entry (strip <= 12) of 0x2808a52a |
| `0x2808a854` | view_setState | H | (node, bit, on): view pool 0x28175308..+0x600; calls node->handler(bit,on,data) |
| `0x2808a8b4` | layer_setState | H | (node, bit, on): layer pool 0x281737d0..+0x210 |
| `0x2808a914` | overlay_setState | H | (see the note) |
| `0x2808a974` | view_register | H | (paint, handler, data) -> node 0x18 B appended to list 0x28175908 |
| `0x2808a9d0` | layer_register | H | (paint, handler, data) -> list 0x281739e0 |
| `0x2808aa2c` | overlay_register | H | (handler, data) -> 0x14-byte node {state, handler, data, prev, next} appended to list 0x281737a0; pool gives 15 nodes |
| `0x2808ad58` | ui_categoryLedColour | H | (category, on) -> pointer to 3-byte R,G,B LED colour in table 0x2808ae40..0x2808ae8f (4 light orange, 5/6 yellow, 7 blue, 8 green, 9 dark orange, 10-13 violet ... |
| `0x2808af14` | gfx_imageOpen | H | thunk of 0x2808b5a4: (index, &stream, &size) |
| `0x2808b668` | ui_postEvent | H | synchronous dispatch to listeners of event class; drops classes 1,2,6 while \[0x28177adc\] |
| `0x2808b6c0` | ui_scanDetectInputs | H | Every 10 ms tick (gated by byte 0x28175ad8 set by 0x2808c2b0): reads 4 GPIO inputs (GPIO0\[10\], GPIO1\[8\], GPIO7\[4\], GPIO6\[28\]); on a change posts {class 5, code ... |
| `0x2808b788` | ui_panelCommTask | H | uiEvent.c task prio 0x41: reads uiComm 0x10002754, posts type-1 messages as events |
| `0x2808c0a4` | ui_setPanelButtonLed | H | (keyCode, on): non-footswitch button LEDs (codes 0-5, 8, 0x1f TAP) mapped to LED ids for 0x10006558; not used for the footswitch rings |
| `0x2808c1a4` | ui_addListener | H | (listener): name "unknown", list 0x281759d0 + 8*class |
| `0x2808c1e4` | ui_addListenerNamed | H | (listener, name) |
| `0x2808c248` | ui_removeListener | H |  |
| `0x2808c2b0` | ui_initDetectInputs | H | resolves the 4 DSP param ids of 0x2808c4a0 (dspSlot_findParam), sets gate 0x28175ad8, first scan |
| `0x2808c760` | gfx_drawText | H | (fb, str, maxLen, x, y, font, rgb24, anchor, keyed) -> width; maxLen only picks 0/1/more (2+ draws to the NUL); missing glyph advances by tracking only; \r\n or blank ... |
| `0x2808cbec` | blit | H | Copies w x 2 bytes per row, h rows, from the stream into the 800-px RGB555 frame; edge clipping shortens rows without skipping source pixels |
| `0x2808cccc` | blit_masked | H | opaque blit: reads each clipped row straight into the frame, then ANDs with the RGB555 colour unless colour == 0xffffff; rows read sequentially, so left/right/top ... |
| `0x2808ce7c` | gfx_blitImageKeyed | H | keyed blit: row into scratch 0x28177ae4, writes non-zero pixels (ANDed with the colour unless 0xffffff); same sequential-read clipping |
| `0x2808cfd8` | gfx_fillRect | H | (fb, x, y, w, h, rgb24, anchor) |
| `0x2808d170` | gfx_clearRect | H | (fb, x, y, w, h, anchor) black |
| `0x2808d2b4` | slider_paint | H | (fb, _, s): unipolar: +0xc colour left of thumb, thumb +0x1c, +0x10 colour right; bipolar (+9): +0x10 colour between centre and thumb, +0xc outside |
| `0x2808d8f8` | slider_setValue | H | (s, float 0..1 passed in r1) -> thumb x = x - anchor + value*(w - thumbW) |
| `0x2808db28` | slider_setPos | H | (s, x, y) |
| `0x2808db84` | slider_setBipolar | H | +9: fill from centre |
| `0x2808dbec` | slider_setSize | H | (s, w, h) |
| `0x2808dc4c` | slider_setColors | H | +0xc and +0x10 |
| `0x2808dcf0` | slider_setThumbSize | H | +0x20/+0x24 |
| `0x2808dd50` | slider_setThumbColor | H | +0x1c |
| `0x2808ddb8` | slider_setVisible | H | (s, v) +0x3d; hiding also clears markers +0x3c |
| `0x2808ddf8` | slider_init | H | (s 0x5c, dirty 0x28): zero, visible=1 |
| `0x2808de84` | label_paint | H | draws when node\[+0x24\]==1 and visible: gfx_drawText keyed 0 (or spread variant when s16 +0x28 != 0), then records the drawn box in the node (+0x10 w, h, x, y) |
| `0x2808df40` | label_setText | H | with an own buffer copies at most size-1 chars, then re-measures and marks dirty |
| `0x2808e008` | label_setPos | H |  |
| `0x2808e080` | label_setColor | H | rgb24 |
| `0x2808e0b0` | label_setFont | H | font 0..4 |
| `0x2808e1b0` | label_setVisible | H |  |
| `0x2808e200` | label_init | H | (label 0x30, dirty 0x28) |
| `0x2808e56c` | image_widget_paint | H | image_lookup(widget +4) then blit (tint -1) or blit_masked; w/h from the widget, item length unused |
| `0x2808e604` | image_setImage | H | Picture widget: resolves record -> widget +4 = item (+0x24), +0x14/+0x18 = w/h; marks dirty |
| `0x2808e678` | image_setPos | H |  |
| `0x2808e744` | image_setVisible | H |  |
| `0x2808e78c` | image_init | H | (img 0x24, dirty 0x28) |
| `0x2808eddc` | dirty_eraseOld | H | fills black over the old rect if dirty |
| `0x2808ee28` | dirty_mark | H |  |
| `0x2808ee38` | gui_lock | H | mutex 0x28178e6c |
| `0x2808ee44` | gui_unlock | H |  |
| `0x2808f724` | app_applyNav | H | view/layer/overlay switching from request mask 0x2818f830 |
| `0x2808fe30` | app_onVolumePot | H | app-tk class 4 listener: code 0 -> global param 0x9d (157) = float (type 3) |
| `0x2808fe58` | app_onTick | H | app-tk class 3 listener: ticks timed bypass actions (lists at 0x281807fc; +0x2c elapsed += 20, fire at +0x2a; set/toggle block bypass via 0x2813a7ec/0x2813a894) |
| `0x2808ff54` | app_task | H | waits on 0x2817f2a8, takes the listener mutex (0x2808c268), drains work items (fn at +8), releases (0x2808c274) |
| `0x2808ffbc` | app_onJoystickTurn | H | app-ew class 2 listener: only code 7; if byte 0x28188dac set, sets 0x28188dad (read by editInsp knob listener and home view) |
| `0x28090090` | layer_commonPaint | H | shared layer paint: draws the 6-knob parameter panel (0x280cc764) unless 0x28114aa0(); extra labels when the save view is up |
| `0x280919d8` | app_onKey | M | dispatch read: press codes 1..4, 18, 19; release 0, 4, 12..17, 19; hold of 4 toggles global byte +0x244; handlers not all read |
| `0x28092934` | app_isOverlay | H | (n 0..2) current overlay \[0x28185238\] == overlay node n (\[0x281855b8\], \[0x28185430\], \[0x28185498\]) |
| `0x28092b54` | app_requestView | H | (viewIdx 0..7) |
| `0x28092bac` | app_requestLayer | H | (layerIdx 1..12) |
| `0x28092c04` | app_requestOverlay | H | (overlayIdx 0..3) |
| `0x280933bc` | app_init2 | M | bl 0x28104274 (b.w presetMgmt_init 0x28106000) at 0x280934cc confirmed |
| `0x280ab060` | editInsp_knobTurned | H | (view, knob, delta, accel) -> 0x2814b134 for block params |
| `0x280ae6d8` | editInsp_onKnob | H | class 2 listener (codes 0..5 params, 7 joystick encoder) |
| `0x280afcd0` | editInsp_pageLeft | H | release of key 6 in the inspector: page +0x62 - 1 (or other block at page 0); with 7 held: chord |
| `0x280afde4` | editInsp_pageRight | H | release of key 7: page + 1 while < pageCount-1 (+0x63) |
| `0x280afffc` | editInsp_onKey | M | class 1: press 4/5/6/7 arm flags +0x90/+0x92/+0x93/+0x94; release 6 -> page left 0x280afcd0, 7 -> page right 0x280afde4; 12..17 knob presses; hold 12..17 |
| `0x280b2a38` | favorites_indexOfPosition | H | returns the favorite index linked to a block position, optionally re-matching via 0x280b2648 |
| `0x280c2a14` | globalEQInsp_handler | H | layer 8 show/hide: registers encoder (0x280c235c) and button (0x280c27b8) listeners, sets up panel, reads on/off |
| `0x280c3838` | gsInsp_onKey | H | GS inspector class 1: press+release 6/7 page left/right (bounded by g_gsPageCounts), 5 toggles mode +0x44 (factory-reset page) |
| `0x280c3e74` | g_gsPageCounts | H | u32\[6\] {4,2,2,1,1,1}: the GS inspector key listener stops page-right there (via literal 0x280c3b00) |
| `0x280c3ea4` | g_gsInspectorIcons | H | u32\[6\] {381,477,447,427,418,397}: inspector header icons (paint 0x280c2ee8, 0x280c312c); grid icons come from 0x280c4258's own tables |
| `0x280c9798` | modelListView_drawModels | H | 8 rows: name 0x2814786c, white/grey by 0x28147b34 |
| `0x280c9d78` | modelListView_onCoreNotify | H | core notification: kind 7 -> input index (mode 4), kind 8 -> output index (mode 5), kind 5/sub 0xb -> split type (mode 3, pid 0x101/0x100/0x102/0x233 -> 0..3), 5/0xa ... |
| `0x280caa00` | modelListView_stepModel | H | (view, dir): next available item, assigns it via 0x28148a84 |
| `0x280cae70` | modelListView_stepSplitType | H | mode 3 step: index +0x54 0..3 -> split pid {0x101 Y, 0x100 A/B, 0x102 Crossover, 0x233 Dynamic} via 0x28139f94 |
| `0x280caf38` | modelListView_stepInputSource | H | mode 4 step over table 0x280cc698 (0..16), skips unavailable (0x28148fd4), sets via 0x28139ac0 |
| `0x280cb054` | modelListView_stepOutput | H | mode 5 step over table 0x280cc6ac (0..12); Path 2A/2B/2A+B need 0x28091eac()==0 (or 0x280d1ac4); others via 0x28147b58; sets via 0x28139c4c |
| `0x280cb230` | modelListView_onKey | H | class 1: 8/9 up/down, 10/11 left/right, 19 press, 3 Amp |
| `0x280cb748` | modelListView_onKnob | H | class 2 code 7 (joystick encoder) |
| `0x280cb84c` | modelListView_paint | H | view 6 paint |
| `0x280cba0c` | modelListView_handler | H | view 6 show/hide handler |
| `0x280cc1bc` | modelListView_init | H | (data = 0x28188eb8, literal 0x280936dc): zero 0x142c bytes, build rects/images/lists, register core-notify 0x280c9d78 |
| `0x280ce02c` | paramPanel_setupWidgets | H | 6 value bars at x 0x41+0x86k, y 0x1a9, 118x4, colours 6b6b6b/4d4d4d/979797 |
| `0x280d19f8` | sfModel_onTick | H | class-3 tick: counts +0x20 down; at zero calls mlist_refreshForBlock 0x2814babc for the selected block (not a Ghidra function) |
| `0x280d1af8` | sf_colToPos | H | (path, col 0..15) -> block position 20*path + col+1 (row A) or 20*path + 11 + (col&7) (row B) |
| `0x280d1b24` | sf_posToCol | H | (model, pos) -> column; input B -> split column, outputs -> merge column |
| `0x280d1d38` | sfModel_rebuildPath | H | (model, path): reads the 16 slots of a path from HelixCore (block_desc_get, bypass 0x2813a7ec, split/merge positions 0x28139d30/0x2813a1c4) |
| `0x280d1e7c` | sfModel_onCoreChange | H | core/preset-manager change callback: 1/3 rebuild all, 5/10 and 5/0xf re-read the block at pos, 5/0x11 bypass, 5/0x12 split bypass, 5/0xe rebuild path, 7 path-end flags ... |
| `0x280d23b0` | sfModel_moveLeftRight | H | move mode, joystick left/right: moves the selected block one place (nudge 0x28139144 / 0x28138f94) or the split (0x28139e14) / merge (0x2813a2a8, output 0x28139c4c) ... |
| `0x280d285c` | sfModel_cursorLeftRight | H | (model, path, dir): moves the selection one stop along the path through inputs, split, slots, merge and outputs; ends in select_block 0x281043ec; sets the reselect ... |
| `0x280d2c80` | sfModel_cursorUpDown | M | (model, path, dir): moves the selection between rows and paths (and the single-path mode variants); only select_block calls; exact stop rules not traced |
| `0x280d3428` | sfModel_moveUpDown | M | move mode, joystick up/down: moves the selected item to the other row/path; clears its controller links (0x280a95ac), sets split/input B (0x28139ac0, 0x28139e14) or ... |
| `0x280d36f0` | sfModel_init | H | zeroes the model, sets merge columns to 8 and model ids to 0x2f2, installs change callback 0x280d1e7d and the class-3 tick listener 0x280d19f9 |
| `0x280d3754` | homeView_invalidatePath | H | (view, path) marks every widget of the path and the title widgets dirty |
| `0x280d41c4` | homeView_erasePath | H | (view, path, fb) erases all of a path's widgets |
| `0x280d42e0` | homeView_paintPath | H | (view, path, fb) paints all of a path's widgets (lines, corners, blocks, I/O, split, merge) |
| `0x280d488c` | homeView_layoutLines | M | (view, path): sets path line rects and connectors from model flags and I/O kinds; not read in full |
| `0x280d5214` | homeView_onKey | H | sfv-sw: 8/9 cursor up/down, 10/11 left/right (move in move mode), 4 BYPASS toggle on release, 0 with BYPASS held toggles setting 73, joystick release opens the model ... |
| `0x280d56b8` | homeView_onTick | H | sfv-tk: counts +0x19a1 down and loads the pending preset with 0x28104484 |
| `0x280d56e0` | homeView_setSnapshotIcon | H | (view, snapshot): +0x18bc picture 0x1ec + 2*snapshot (+1 when setting 73 Snapshot Edits = 1) |
| `0x280d5ac0` | homeView_updateTitle | H | switches the title between preset number+name, "Bypass Assign" (layer 12, or editInspView mode 3) and "Controller Assign" (layer 11); +0x61 = 0/1/2 |
| `0x280d5c30` | homeView_onEncoder | H | sfv-enc: code 6 steps the pending preset (+0x19a0, 30-tick delay); code 7 moves the cursor depending on setting 104 and the joystick-held flag 0x28188dac |
| `0x280d5d14` | homeView_setEdited | M | (view, on): sets +0x186d and shows picture 0x18b at x 500 when the title is normal; called on block edits after boot (0x281802bc) unless busy; probably the edited mark |
| `0x280d5ef4` | homeView_refresh | H | FINDINGS |
| `0x280d6064` | homeView_onCoreChange | H | (see the note) |
| `0x280d6be8` | homeView_paint | H | view 0 (signalFlowView) |
| `0x280d735c` | homeView_handler | H | view 0 |
| `0x280d7360` | homeView_showHandler | H | true entry of the view handler (ui.md lists 0x280d735c): on show registers sfv-enc/sw/tk, reads setting 0xcb, refreshes, moves the meter to the selected block; on hide ... |
| `0x280d7488` | homeView_init | H | builds title labels, title icons, link icons, move icon and both paths' widgets (0x280d4400); +4 = change callback 0x280d6065 |
| `0x280d837c` | tbl_blockPictures | H | u32\[19\]\[6\] picture ids per category: 0 normal, 1 selected in move mode, 2 selected, +3 bypassed (category 0 = 0x99) |
| `0x280d8544` | tbl_pathY | H | u32\[2\] path centre y = 126, 270 |
| `0x280d8894` | sfConfirm_handler | M | layer 9 handler (data 0x28180674): confirm panel for "Copy Snapshot" / "Swap all assignments on footswitches"; performs 0x280d9570 / 0x280d9680 / 0x280bcb90 |
| `0x280d9570` | snapshot_copy | H | (model, dst, src, full) dst,src<8 -> copyRecord, notify 0x44115 {src,dst}; used by 'Copy Snapshot' (0x280d8594 case 0, full=1) and select |
| `0x280d9680` | snapshot_swap | H | (model, a, b): swap two whole records (blocks, entries, tempo, LED, pedal, name, custom flag), both marked valid, current index follows, notify 0x44116 |
| `0x280dd6dc` | tap_ringOn (main) | H | FS12 ring lit (mode 2), colour by state; called right after 0x280dd6a8, so the record normally reads mode 2 |
| `0x280dd73c` | tap_ringOff (main) | M | FS12 ring dark (mode 1) if it was lit; with 0x280dd6dc gives the TAP flash. Gap: which event calls it per beat not traced |
| `0x280ddf50` | tempoInsp_handler | H | layer 10 show/hide: listeners for buttons (0x280ddcdc), knobs (0x280ddedc), tick (0x280ddac4); knobs 3..6 = settings 13, 76, 14, 15/16 |
| `0x281043e8` | core_selectedBlock | H | (&half) -> block id (thunk 0x28105668) |
| `0x281043ec` | select_block | H | (pos, row): stores the selection and posts preset-manager message {3, 0x13, new pos, old pos, row, old row} |
| `0x28104484` | preset_load | H | (setlist, preset): meters off, load via 0x28106e50, notifies 0x501/0x601/0x701 through 0x28105aa0; used by MIDI PC, editor, UI |
| `0x28120ea4` | appDsp_setParamLocked | H |  |
| `0x28122a48` | setting_step | H | (ctx, meta, cur{u8 kind,u32 v}, delta, out, layoutB, detent): kind 1 bool (sign of delta), 2 int (+delta, or delta*range/50 if range>0x80, clamp), 3 float (unit-class ... |
| `0x28134220` | g_mlItemLists | H | ptr\[76\] |
| `0x28134350` | g_mlItemCounts | H | u32\[76\] |
| `0x28135070` | modelTab_costFits | H | <= 9000 |
| `0x2813a0c8` | core_getSplitBypass | H | (preset, path, &out) -> split element bypass via core+0x10ac (true = active) |
| `0x2813a134` | core_setSplitBypass | H | (preset, path, on) -> appDsp_setBlockBypass on the path's split element |
| `0x2813ba7c` | core_notifyParamChanged | H | builds notification {ctx, kind 6, sub 0x14, block id, query\[9\], value\[5\]} and calls core callback \[core+0x42b8\] if set |
| `0x2813cbc8` | core_irTableStore | H | (core, desc): stores the 0x5c-byte desc in the core's 4-entry IR table at core+0xa98 (stride 0x5c), same block id or first free (-1); -0x13 when full |
| `0x2813cc14` | core_irDescFillIds | H | (core, desc 0x5c): writes the IR identity strings of slot A (+0xc) to +0x14 and, if count +0x58 >= 2, slot B (+0x10) to +0x35 (0x2809ba84); no DSP traffic |
| `0x2813e6f4` | core_buildPidItemTable | H | boot: preset id (<0x341) -> browser item pointer table (0x2813e7a8 literal) over all lists; later lists overwrite |
| `0x2814786c` | mlist_itemName | H |  |
| `0x28147b58` | mlist_outputAvailable | H | (core, outIdx, &ok): 7 (Send 1/2) ok iff (DSP0/DSP1 +0xab4) & 0x13 == 0; 8 (Send 3/4) iff & 0x2c == 0; others always ok |
| `0x28148a84` | block_assignModel | H | (ctx, blockId, desc) |
| `0x2814ad70` | core_stepParam | H | IR path for category 15; filter hook at 0x2814ae34 |
| `0x2814ae34` | hook_irNamFilterSite | H | bl 0x28122a48 inside core_stepParam (4-byte BL) |
| `0x2814b134` | core_adjustParam | H | (ctx, blockId, query, delta, accel) |
| `0x2814b604` | mlist_updateAvailability | H | writes item+0x28 and 0x284e6660 per block |
| `0x2814babc` | mlist_refreshForBlock | H | lock + 0x2814b604 |
| `0x2814bb30` | mlist_initAvailability | H | boot (app init 0x28093962): all items available, sub bits for non-empty lists, item+0x2c = DSP cost (block_cost_get) |
| `0x281506ac` | globalEQ_getOn | H | reads Global EQ on/off (store +0x244) under settings mutex into a byte |
| `0x281506d4` | globalEQ_setOn | H | sets Global EQ on/off: DSP param 0x107b on root slot 1, marks dirty 0x284e80a4, posts change id 0xcb via 0x2813b360 |
| `0x28173654` | g_backBufferIndex | H |  |
| `0x281737a0` | g_overlayList | H | head of the overlay node list (overlay_register) |
| `0x281739e0` | g_layerList | H |  |
| `0x28174a38` | g_stripRecords[13] | H | 13 scribble-strip records of 0x4a B (0..11 = FS1..FS12, 12 = EXP indicator): +2 u16 changed-field bits (2 title, 4/8 line 0/1, 0x10/0x20 slot 0/1, 0x40 blank, 0x80 ... |
| `0x281751c0` | g_ledRingRecords[12] | H | 12 LED-ring records of 0xc B (FS1..FS12): +0 index (filled on send), +1 mode code (1 off, 2 lit, 6, 10), +4 u32 value (blink/level, e.g. 0x14d, 500), +8 R, +9 G, +0xa B ... |
| `0x281752e8` | g_renderSem | H |  |
| `0x281752f0` | g_redrawLayersReq | H |  |
| `0x28175304` | g_redrawViewsReq | H |  |
| `0x28175908` | g_viewList | H |  |
| `0x28175a08` | g_listenerMutex | H |  |
| `0x28177adc` | g_inputBlocked | H | drops classes 1,2,6 in ui_postEvent |
| `0x28185238` | g_currentOverlayNode | H | current overlay node, compared by app_isOverlay / app_onPedal |
| `0x2818523c` | g_currentLayerNode | H |  |
| `0x28185244` | g_currentViewNode | H |  |
| `0x28188dac` | g_joystickTurnedHeld | H | set by app_onEncoder 0x2808ffbc when the joystick turns while held; blocks the browser open on release |
| `0x28188eb8` | g_modelListView | H | view data struct |
| `0x2818a2e4` | g_modelBrowserNode | H | correction: node pointer of nav view 1 = model browser (ui.md had setlist); \[0x2818c100\] = setlist (nav 4), \[0x28180670\] = Command Center (nav 2), \[0x281887f8\] = ... |
| `0x2818c104` | g_sfModel | H | signal-flow model (0x118 B): +0 change callback, +4 tick listener, +0x20 reselect countdown, +0x21/+0x23 split/merge column per path, +0x25 row B in use, +0x2b split ... |
| `0x2818c21c` | g_homeView | H | home view struct 0x19bc B (layout in findings.txt part 1) |
| `0x2818f624` | g_singlePathMode | M | when 1 the home view lays out and paints only the path in byte 0x28093ed0 (rows at y 162/234); what sets it not traced |
| `0x2818f830` | g_navRequestMask | H |  |
| `0x2818f8b8` | g_irMutex | H | IR table mutex |
| `0x281f1f58` | g_selection | H | +0xd8 u32 selected block position, +0xdc u8 row flag (pos 10 row 0 = split icon, pos 19 row 0 = merge icon); under dsp_model_lock |
| `0x284e6660` | g_mlAvailability | H | u32\[path*19+cat\] subcategory bitmask |
| `0x285a3f50` | g_framebuffer0 | H | second at 0x2865f750 |
