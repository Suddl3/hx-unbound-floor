# Front-panel MCU (Entry 3)

The Floor's front panel has its own microcontroller. It scans the panel buttons, the touch pads and the encoders,
lights the 12 footswitch LED rings and draws the 13 scribble strips; the main program only sends it records and
receives its input events over one UART. Its firmware is Entry 3 of the update file. This note is for a feature
that wants to change what the rings and strips show or to understand the input codes: what the chip is, how the
image is packed and updated, the link protocol, and what each record field does on the panel side. All of it was
read offline in the panel image and in the main program's matching code. Panel addresses are written
`panel:0x...`; main-program addresses are Entry 0 (Thumb, add 1 to call). The main-program side of the rings and
strips (records, setters, the panel task) is in [footswitches.md](footswitches.md) and [ui.md](ui.md).

## At a glance

```mermaid
sequenceDiagram
    participant M as main CPU uiComm
    participant P as panel MCU
    M->>P: reset pulse on GPIO7 pin 16
    P->>M: type 0 READY plus u32 version
    Note over M,P: every message is an 8-byte header u32 length, u32 type, then the payload
    P->>P: toggles P3.0 before each read (ready for one message)
    M->>P: type 3 LED-ring record, 12 bytes
    M->>P: type 2 scribble-strip record, 0x4a bytes
    M->>M: toggles GPIO7 pin 15 before each read
    P->>M: type 1 input event, 8 bytes, one per message
    Note over P: events are queued and flushed at most every third 10 ms tick
```

## Key facts

### Chip and image

- **Chip.** [verified offline] An NXP LPC177x/8x-class Cortex-M part (or the pin-compatible LPC407x/8x): the IOCON,
  GPIO, PLL0, clock-select and UART register layouts all match that family, there are 41 IRQ vectors and no FPU
  instructions. The exact part number is [inferred]: the updater erases sectors 0..17 (at least 128 KB of flash)
  and syncs the NXP boot loader at 12000 kHz. RAM is 32 KB local SRAM plus the peripheral SRAM at `0x20000000`.
- **Clock and RTOS.** [verified offline] 12 MHz internal oscillator, PLL0 x8 = 96 MHz (`panel:0x00000758`). A small
  preemptive RTOS (16 task slots, create `panel:0x000005b8`) ticks every 20 us; the sleep call `panel:0x10000440`
  takes microseconds. Internal events use the main program's 8-byte format `{u8 class, u8 code, 2 unused, s32 value}`
  with 7 classes x 64 listeners (register `panel:0x00001850`, post `panel:0x000016a4`).
- **Container header.** [verified offline] 16 bytes before the image: magic `0x31323334` ("1234" as stored), version
  `0x03150161`, the image length in words (`0x1d0d` = 7437 words = 29,748 bytes) and the 32-bit sum of all image
  words (`0xa00b92f5`, checked: it matches). **The container stores each 32-bit word of the header and image
  big-endian**; swap every word to get the little-endian flash image. The image is flash from address 0. Vector
  word 7 holds the NXP boot checksum (checked).
- **Reset.** [verified offline] `panel:0x000000e4` copies flash `0x5d7c..0x6774` to `0x10000000` (the RTOS core,
  SysTick and UART interrupt code run from RAM), flash `0x6774..0x7434` to `0x20000000` (font and icon pointer tables
  and the version word at `panel:0x20000004`), clears the rest and starts the init task `panel:0x00000746`.
- **How the main program updates it.** [verified offline] `0x2807c18c` checks the magic and the word sum, then
  `0x2807be40` holds GPIO7 pin 15 low (wired to the panel's P2.10, the NXP ISP-entry pin) and pulses GPIO7 pin 16
  (the panel reset [inferred: it is pulsed around boot and ISP, the panel has no code for it]) and opens UART0 for
  NXP's serial ISP protocol: sync, unlock, prepare and erase sectors 0..17, then 1 KB blocks written to RAM at
  `0x10000200` and copied to flash, each acknowledged or resent. When the main program decides to run it is not
  traced (open question).
- **Version.** [verified offline] The panel sends its version word in its READY message; `0x10002970` stores it
  (getter `0x10002afc`).
- **Tasks.** [verified offline] After `panel:0x00001d1c` (uiComm and READY, inputs, LEDs and strips): receive and
  apply messages `panel:0x00001a60` (blocking), key and encoder scan `panel:0x0000182c` (10 ms), encoder sampling
  `panel:0x00001704` (250 us), touch status `panel:0x000016f4` (10 ms), LED PWM `panel:0x000013b8` (6 x 2.16 ms),
  LED blink state `panel:0x000013c4` (~0.9 ms per pass), strip refresh `panel:0x00001350` (50 ms + transfer).

### The link

- **Physical.** [verified offline] UART0 on both sides, 250000 baud 8N1 (panel P0.2 / P0.3; main `0x10002970`).
  The panel receives into a 512-byte ring and sends in 16-byte FIFO bursts.
- **Handshake lines.** [verified offline] One line per direction, each a level that **toggles once per message**:
  the receiver flips its line before each read, and the sender waits until the line reaches the level it expects,
  then flips its expectation. Main GPIO7 pin 15 to panel P2.10: the main toggles it in its receive `0x10002754`,
  the panel's send `panel:0x000011d8` waits on it. Panel P3.0 to main GPIO6 pin 24: the panel toggles it in its
  receive `panel:0x00001144`, the main's send `0x100028c0` waits for it (polling every 100 us).
- **Framing.** [verified offline] An 8-byte header `{u32 length, u32 type}` (little-endian, only the low byte of
  the type is used), then the payload. The panel takes up to 128 payload bytes and discards any extra.
- **Message types.** [verified offline]

| Type | Direction | Payload |
|---|---|---|
| 0 | panel to main | 9 bytes: "READY" + u32 version, once after reset; the main checks the text |
| 1 | panel to main | 8 bytes: one input event; the main task `0x2808b788` posts it unchanged |
| 2 | main to panel | 0x4a bytes or more: one scribble-strip record |
| 3 | main to panel | 0x0c bytes or more: one LED-ring record |

  Other types and shorter payloads are ignored. On a UART error the panel's receive task stops for good; the
  main's error path re-inits uiComm and resets the panel.
- **Event batching.** [verified offline] Key and encoder events go into a double queue (2 x 100 entries,
  `panel:0x0000197e`); consecutive joystick-wheel events (class 2 code 7) are merged by adding their values. The
  queue is flushed (`panel:0x000019c8`) at most every third 10 ms tick, each event as its own type-1 message, so
  an input reaches the main program up to about 30 ms after its scan [inferred from the tick counts].

### Inputs

- **Keys (class 1).** [verified offline] Codes 0..0x1f, scanned every 10 ms (`panel:0x00001758`) with no extra
  debounce. Values: 1 press, 2 release, then 3 if released before the hold time, 5 hold after 100 scans (1.0 s).
  - Codes 0..0x13: 20 GPIO buttons, active low (pin table `panel:0x00002e40`). The main program's meanings are in
    ui.md (0 Save, 1 Menu, 2 Home, 4 Bypass, 5 Action, 6 / 7 page, 8..11 joystick, 12..17 knob presses, 18 preset
    knob press, 19 joystick press). Code 3 is an ordinary button input handled like the others.
  - Codes 0x14..0x1f: the 12 channels of a capacitive-touch controller (I2C0 at 400 kHz, device address 0x1c,
    registers matching an AT42QT2120 [inferred: no ID check is read], detect threshold 20 written at init,
    `panel:0x00002718`). Code `0x14+k` reads controller key bit [5, 4, 3, 2, 1, 0, 6, 7, 8, 9, 10, 11][k] (table
    `panel:0x00002f10`). The main program treats code 31 as TAP [verified on a unit, ui.md], so a TAP touch is
    channel 11 [inferred].
  - **Not from the panel:** the footswitch contacts, codes 0x20..0x2C, are scanned by the main CPU itself
    (`0x2808b7e0`) [verified offline].
- **Encoders (class 2).** [verified offline] Codes 0..7 (0..5 the six knobs, 6 the preset knob, 7 the joystick
  wheel, ui.md), value = signed count since the last 10 ms scan (zero is not sent). The pins are sampled every
  250 us (`panel:0x00000e54`). Encoders 0..5 count 4 steps per quadrature cycle (table `panel:0x00002e00`), 6 and 7
  one per cycle (table `panel:0x00002dc0`, a different part). Code 7 events are dropped while any of keys 8..11
  (the joystick directions) is held.

### LED rings (type 3)

- **Record.** [verified offline] `{+0 ring 0..11, +1 mode, +2 u16 unused, +4 u32 period, +8 R, +9 G, +0xa B,
  +0xb unused}`. Send ring numbers 0..11 only (FS1..FS12).
- **Modes** (jump table `panel:0x00001a9a`). [verified offline] The main's setter `0x2808a1d8` maps its 0/1/2/3 to
  these codes.

| Mode | Panel action |
|---|---|
| 1 | off; the stored colour is left as it was |
| 2 | steady lit in the record's colour; the period word is ignored |
| 6 | blink, synchronised: colour stored, half-period = word / 2, and every ring in this mode restarts in its dark phase, so all mode-6 rings blink in step from this moment |
| 10 | blink, free-running: as 6 but the other rings are not re-phased |
| 3, 4, 5, 7, 8, 9, others | ignored |

- **Blink timing.** [verified offline] The state task (`panel:0x000013c4`) flips a blinking ring between its colour
  and black every word/2 passes. One pass is a 900 us sleep plus the work for 12 rings, so a full period is about
  0.9 x word ms (500 gives about 2.2 Hz) [inferred: timing from the code, not measured].
- **TAP.** [verified offline] The TAP flash is made by the main program, not by a panel blink: `0x280dd6a8` sets
  FS12 to mode 6 with the tempo period, then `0x280dd6dc` sets it lit (mode 2) and `0x280dd73c` dark (mode 1). Which
  event drives each toggle is [inferred]. `0x280b3790` and `0x280b41cc` use mode 6 with 333 (a 3 Hz blink); no
  main-program call with mode 10 was found.
- **Colour and brightness.** [verified offline] One RGB colour per ring. PWM1 channels 1..6 drive two rings at a
  time over 6 multiplex phases of 2.16 ms (about 77 Hz per frame, `panel:0x00001080`). Each colour byte is halved
  (7-bit). There is no brightness command: brightness is the RGB values. All rings are black at power-on.

### Scribble strips (type 2)

- **Displays.** [verified offline] 13 monochrome 128 x 32 LCDs with ST7565-type controllers on one SPI bus (8 MHz),
  picked by a 4-bit select (0..12, `panel:0x00001da8`). Strip 12 is the EXP indicator. Contrast is fixed at init;
  there is no backlight or contrast command. Each has a 512-byte framebuffer at `panel:0x100011a0 + 0x200*i`
  (4 bands of 8 rows x 128 columns).
- **Redraw.** [verified offline] The refresh task sends all 13 framebuffers every 50 ms plus about 7-10 ms of
  transfer, so a change shows within about 60 ms.
- **Record as the panel reads it.** [verified offline]

| Offset | Field | Flag |
|---|---|---|
| +0 | strip 0..12 | |
| +2 | u16 flags | |
| +4..+7 | title x, y, align, font | |
| +8 | title text, 21 bytes (20 characters and a NUL) | 0x002 |
| +0x1d..+0x20 | line 0 x, y, align, font | |
| +0x21 | line 0 text, 12 bytes | 0x004 |
| +0x2d..+0x30 | line 1 x, y, align, font | |
| +0x31 | line 1 text, 12 bytes | 0x008 |
| +0x3d..+0x42 | icon A: x, y, align, draw mode, set, index | 0x010 |
| +0x43..+0x48 | icon B: same | 0x020 |

  Other flags: 0x040 clear the framebuffer to black first, 0x080 fill it white, 0x100 inverted display on, 0x200
  inverted off (applied at refresh). Bit 0 and bits 10..15 are unused. Work order: clear, fill, invert, title,
  line 0, line 1, icon A, icon B. End each text with a NUL inside its field.
- **Drawing.** [verified offline] Text (`panel:0x00002b60`) is drawn opaque; characters a font lacks are skipped.
  (x, y) is the anchor; align 0 centre/top, 1 right/top, 2 left/centre, 3 centre/centre, 4 right/centre,
  5 left/bottom, 6 centre/bottom, 7 right/bottom, anything else left/top. For centre and right alignment the panel
  drops trailing characters until the text starts at x >= 0. Keep every item inside the 128 x 32 area. Icons
  (`panel:0x00002988`) use draw mode 0 copy, 1 OR, 2 erase. Icon B is drawn only when icon A names a glyph, so
  fill icon A whenever B is used.
- **Partial updates.** [verified offline] Field bits without 0x040 draw over the old pixels, so a shorter new text
  leaves the old one's tail. A full redraw sends 0x040 with the field bits. The main's `0x2808a264` sets 0x040 and,
  if it was already pending, drops the field bits: it blanks the strip.
- **Fonts.** [verified offline] Six fonts of 128 glyph slots each (pointer lookup `panel:0x00002940`, extra column
  gaps 3, 3, 1, 1, 3, 2): 1 and 2 large 22 px capitals and digits (1 with a few more symbols, including up/down
  chevrons), 3 a 15 px font with nearly all printable ASCII, 4 font 3 in a 50% checkerboard (greyed), 5 a 14 px
  font of digits and a few capitals, 6 a 7 px font for unit text.
- **Icon sets** (+0x41 / +0x47). [verified offline; what each glyph means is our reading of the pictures] 0: 9
  note-value glyphs, 13 px. 1: 6 shapes, 26 px (triangles, circle, square, solid and greyed). 2: 12 items (small
  triangles, a full-strip frame, a dotted line, chevrons, a PRESET banner solid and greyed). 3: 18 items (snapshot
  camera icons 1..8 outline and filled, a SNAPSHOT banner with down and up chevrons). Use indexes below each set's
  count.

## Hook points

All on the main-program side; the panel image itself is not a sensible place for a feature. [inferred] unless
tagged.

- **What can be shown** is exactly what these two records describe. The panel keeps no other state, so resending
  every record restores the look after a panel reset [verified offline]. There is no message that writes pixels
  directly, so arbitrary graphics are not possible.
- **Unused capacity worth using:** the two icon slots with the built-in glyphs, the inverted flag (a cheap
  "selected" look), font 4 (greyed text), mode 10 (free blink) and mode 6 (re-phased whenever a mode-6 ring gets a
  new period: good for tempo-locked blinking).
- **Setting the extra strip fields** (position, alignment, font, icons, invert): the stock setters write only text.
  Write the fields into the record at `0x28174a38 + 0x4a*i` under the lock `0x28173a08` together with the flag bits,
  then call a stock setter for the same strip so it is marked dirty and the panel task `0x28089844` wakes.
- **Fixed in the panel image:** the 1 s hold time, the scan rates and the touch threshold. Changing them means
  reflashing the panel through the ISP path above, which a feature should avoid.

## Open questions

- **LED mode 1 on the unit.** The panel turns a ring off in mode 1 [verified offline], but a live read showed the
  unselected preset rings in mode 1 with a colour set (footswitches.md). Settle by looking at the rings in preset
  mode while peeking `0x281751c0`, or a capture of the type-3 messages.
- **Code 3 and the touch pads.** Which physical control (if any) is on code 3, and which pad each touch code
  0x14..0x1f is. Settle with a live event log while pressing and touching each control.
- **When the panel is reflashed.** The callers of `0x2807c18c` are not traced. A static read of its callers
  settles it.
- **LED brightness curve and blink period.** The PWM pulse's duty curve and the 0.9 ms pass time. Settle with a
  camera or scope at a few RGB values and periods.
- **Exact part number.** Read the part ID through ISP, or the PCB marking.

## Addresses

The addresses this note uses (**M** = inferred). The full high-confidence lists are in [addresses/](addresses/).

| Address | Name | | What |
|---|---|---|---|
| `0x10002754` | uiComm_receive (main) | H | toggles GPIO7\[15\] (= panel P2.10), reads header and payload; main task 0x2808b788 posts type 1 as events |
| `0x100028c0` | uiComm_send (main) | H | waits for GPIO6\[24\] (= panel P3.0) to toggle, sends header {min(len,128), type} and payload |
| `0x10002970` | uiComm_init (main) | H | pulses GPIO7\[16\] (panel reset), sets handshake lines, UART0 250000 8N1, waits for the panel's "READY"+version and stores the version |
| `0x2807be40` | uiIspComm_enterIsp (main) | H | holds GPIO7\[15\] low (panel ISP pin P2.10) and pulses GPIO7\[16\], opens UART0 for the NXP ISP |
| `0x2807c18c` | uiIspUpdate_run (main) | H | checks the "1234" magic and word sum, then NXP ISP: sync 12000, U 23130, P/E 0 17, W 0x10000200 1024 + C, OK/RESEND per block |
| `0x28089844` | uiDisplay_stripTask | H | task: waits sem 0x281752fc; copies dirty ring records to 0x28175250 and sends each with uiComm 0x28156a40(3, rec, 0xc); copies dirty strip records to 0x28174dfc, clears ... |
| `0x2808a1d8` | uiDisplay_setLedRingMode | H | (fs<12, m): m 0->code 1 (off), 1->2 (lit), 2->6, 3->10 at record +1, marks dirty, signals |
| `0x2808a264` | uiDisplay_stripBlank (main) | H | sets strip flag 0x40 (panel: clear first); if already pending drops field bits 0xbe, i.e. blanks the strip (rename of uiDisplay_toggleStripFlag40) |
| `0x2808b788` | ui_panelCommTask | H | uiEvent.c task prio 0x41: reads uiComm 0x10002754, posts type-1 messages as events |
| `0x2808b7e0` | ui_scanFootswitches | H | 13 switches, posts class 1 codes 0x20+k (1 press,2 rel,3 rel-before-hold,5 hold) |
| `0x280b41cc` | fsPerf_paintStompSwitch | M | (view, fs, hasNodes): writes the scribble strip (label = custom label or auto label, text via 0x2808a420) and LED ring (mode 1 + colour: node RGB, or slot colour if ... |
| `0x280dd6a8` | tap_setBlinkPeriod (main) | H | (period): FS12 ring to mode 6 (synced blink) with the period, when it changed |
| `0x280dd6dc` | tap_ringOn (main) | H | FS12 ring lit (mode 2), colour by state; called right after 0x280dd6a8, so the record normally reads mode 2 |
| `0x280dd73c` | tap_ringOff (main) | M | FS12 ring dark (mode 1) if it was lit; with 0x280dd6dc gives the TAP flash. Gap: which event calls it per beat not traced |
| `0x28174a38` | g_stripRecords[13] | H | 13 scribble-strip records of 0x4a B (0..11 = FS1..FS12, 12 = EXP indicator): +2 u16 changed-field bits (2 title, 4/8 line 0/1, 0x10/0x20 slot 0/1, 0x40 blank, 0x80 ... |
| `0x281751c0` | g_ledRingRecords[12] | H | 12 LED-ring records of 0xc B (FS1..FS12): +0 index (filled on send), +1 mode code (1 off, 2 lit, 6, 10), +4 u32 value (blink/level, e.g. 0x14d, 500), +8 R, +9 G, +0xa B ... |
| `panel:0x000000e4` | panel_reset | H | copies flash 0x5d7c..0x6774 to 0x10000000 and 0x6774..0x7434 to 0x20000000, zeroes bss, starts the RTOS with the init task |
| `panel:0x000005b8` | panel_taskCreate | H | (entry, prio, stack, size, arg): creates one of 16 task slots of 0x30 bytes |
| `panel:0x00000746` | panel_initTask | H | clock init, GPIO power, app init 0x1d1c, then idles |
| `panel:0x00000758` | panel_clockInit | H | 12 MHz IRC, PLL0 x8, CPU and peripheral clock 96 MHz (LPC177x/8x register layout, PLOCK bit 10) |
| `panel:0x00000e54` | enc_sample | H | (enc) quadrature step: table 0x2e00 (4 counts/cycle) for 0..5, 0x2dc0 (1 count/cycle) for 6..7, adds to the count |
| `panel:0x00001080` | led_pwmFrame | H | 6 multiplex phases: select lines P3.5/P0.23/P3.6 = phase, PWM1 ch1-3 = ring k, ch4-6 = ring k+6, value = colour byte / 2 |
| `panel:0x00001144` | uiComm_receive | H | toggles P3.0 (ready line to the main), reads 8-byte header {u32 len, u32 type}, payload up to the buffer size, discards the rest |
| `panel:0x000011d8` | uiComm_send | H | (type, buf, len): waits until main's line P2.10 reaches the expected level, flips the expectation, sends header {len<=128, type} and payload |
| `panel:0x00001350` | strip_refreshTask | H | task: writes all 13 framebuffers (4 pages, columns 127..0, XOR if inverted) to the LCDs, then sleeps 50 ms |
| `panel:0x000013b8` | led_pwmTask | H | task: loops led_pwmFrame with 2160 us per phase |
| `panel:0x000013c4` | led_stateTask | H | task: per pass (900 us sleep) applies off/lit and toggles blinking rings between colour and black every half-period passes |
| `panel:0x000016a4` | event_post | H | calls the listeners registered for the event's class |
| `panel:0x00001704` | enc_pollTask | H | task: samples all 8 encoders every 250 us |
| `panel:0x00001758` | input_scanKeys | H | 32 keys (0..0x13 GPIO active low, 0x14..0x1f touch): press 1, release 2 (+3 if before hold), hold 5 after 1.0 s |
| `panel:0x0000182c` | input_scanTask | H | task every 10 ms: encoder events, key events, then posts class 3 (flush tick) |
| `panel:0x00001850` | event_addListener | H | (class, {handler, ctx}) into a 64-slot list per class |
| `panel:0x0000197e` | evq_append | H | appends an 8-byte event (max 100); merges consecutive class 2 code 7 events by adding values |
| `panel:0x000019c8` | evq_flush | H | class 3 listener: when >= 3 ticks since last flush and events queued, swaps buffers and sends each as type 1 |
| `panel:0x00001a60` | panel_rxTask | H | task: receives messages; type 2 (>=0x4a) strip record, type 3 (>=0xc) LED record; other types ignored; stops forever on a UART error |
| `panel:0x00001a9a` | panel_ledModeSwitch | H | LED record mode jump table: 1 off, 2 lit (colour), 6 blink synced (state 2 + period), 10 blink free (state 3 + period), 3/4/5/7/8/9 ignored |
| `panel:0x00001d1c` | panel_appInit | H | uiComm init + READY, input init, LED/strip init, registers queue listeners for classes 1/2 and the flush on class 3, starts receive task 0x1a60 |
| `panel:0x00001da8` | strip_select | H | (display) puts the 4-bit display number on the select pins |
| `panel:0x00002718` | touch_init | H | I2C0 400 kHz, reset P3.23, change line P0.29; device 0x1c; reads regs 0..4, writes 0x14 to regs 0x10..0x1b (AT42QT2120-style detect thresholds) |
| `panel:0x00002940` | font_glyph | H | (char, font 1..6) -> glyph pointer from tables at 0x2000020c/0x2000000c/0x2000063c/0x2000043c/0x20000860/0x20000a60 |
| `panel:0x00002988` | strip_drawBitmap | H | (display, x, y, bitmap, align, mode 0 copy / 1 OR / 2 erase, gap) draws a {w,h,data} glyph at any y |
| `panel:0x00002b60` | strip_drawText | H | (display, font 1..6, text, x, y, align 0..7, mode): measures, drops trailing chars until x>=0 for centre/right, draws glyphs; no right/bottom clipping |
| `panel:0x00002e40` | input_keyPinTable | H | 20 (port,pin) pairs for key codes 0..0x13 |
| `panel:0x10000440` | panel_sleepUs | H | sleep the calling task for ceil(us/20) ticks (argument in microseconds) |
