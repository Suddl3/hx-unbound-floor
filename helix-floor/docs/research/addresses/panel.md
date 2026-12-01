# Address index: Front-panel MCU (Entry 3)

Every **high-confidence** address found for this part of firmware 3.80.0 ([panel.md](../panel.md) explain it). An index from the mapping and verification passes of 2026-12-01, **not re-checked entry by entry**: use it to find things, and verify an entry before you build on it. Names are ours (see the [index](../README.md)).

| Address | Name | | What |
|---|---|---|---|
| `0x10002754` | uiComm_receive (main) | H | toggles GPIO7\[15\] (= panel P2.10), reads header and payload; main task 0x2808b788 posts type 1 as events |
| `0x100028c0` | uiComm_send (main) | H | waits for GPIO6\[24\] (= panel P3.0) to toggle, sends header {min(len,128), type} and payload |
| `0x10002970` | uiComm_init (main) | H | pulses GPIO7\[16\] (panel reset), sets handshake lines, UART0 250000 8N1, waits for the panel's "READY"+version and stores the version |
| `0x2807be40` | uiIspComm_enterIsp (main) | H | holds GPIO7\[15\] low (panel ISP pin P2.10) and pulses GPIO7\[16\], opens UART0 for the NXP ISP |
| `0x2807c18c` | uiIspUpdate_run (main) | H | checks the "1234" magic and word sum, then NXP ISP: sync 12000, U 23130, P/E 0 17, W 0x10000200 1024 + C, OK/RESEND per block |
| `0x280dd6a8` | tap_setBlinkPeriod (main) | H | (period): FS12 ring to mode 6 (synced blink) with the period, when it changed |
| `0x280dd6dc` | tap_ringOn (main) | H | FS12 ring lit (mode 2), colour by state; called right after 0x280dd6a8, so the record normally reads mode 2 |
| `panel:0x000000e4` | panel_reset | H | copies flash 0x5d7c..0x6774 to 0x10000000 and 0x6774..0x7434 to 0x20000000, zeroes bss, starts the RTOS with the init task |
| `panel:0x000005b8` | panel_taskCreate | H | (entry, prio, stack, size, arg): creates one of 16 task slots of 0x30 bytes |
| `panel:0x00000718` | panel_sysTickInit | H | SysTick reload 96*20-1: one RTOS tick per 20 us |
| `panel:0x00000746` | panel_initTask | H | clock init, GPIO power, app init 0x1d1c, then idles |
| `panel:0x00000758` | panel_clockInit | H | 12 MHz IRC, PLL0 x8, CPU and peripheral clock 96 MHz (LPC177x/8x register layout, PLOCK bit 10) |
| `panel:0x000008d8` | uart_open | H | UART n pin/clock/baud/format setup, RX ring buffer, enables the UART IRQ |
| `panel:0x00000bac` | uart_read | H | blocking read from the UART RX ring buffer |
| `panel:0x00000c64` | uart_write | H | blocking write in 16-byte FIFO bursts |
| `panel:0x00000d58` | enc_init | H | 8 encoders, pins (A,B): P0.17/P4.8, P4.7/P0.19, P5.2/P0.21, P2.12/P4.5, P0.11/P2.13, P0.1/P4.3, P0.16/P4.9, P4.24/P1.14 |
| `panel:0x00000e54` | enc_sample | H | (enc) quadrature step: table 0x2e00 (4 counts/cycle) for 0..5, 0x2dc0 (1 count/cycle) for 6..7, adds to the count |
| `panel:0x00000f08` | input_readButton | H | (code<20) 1 when the pin reads low |
| `panel:0x00000f30` | led_pwmInit | H | PWM1 power, pins P3.24/25/26 and P1.23/24/26, prescale 3, outputs 1..6 enabled |
| `panel:0x00001048` | led_setPwmColour | H | (ring, rgb) writes the 3 bytes used by the PWM frame |
| `panel:0x00001080` | led_pwmFrame | H | 6 multiplex phases: select lines P3.5/P0.23/P3.6 = phase, PWM1 ch1-3 = ring k, ch4-6 = ring k+6, value = colour byte / 2 |
| `panel:0x00001144` | uiComm_receive | H | toggles P3.0 (ready line to the main), reads 8-byte header {u32 len, u32 type}, payload up to the buffer size, discards the rest |
| `panel:0x000011d8` | uiComm_send | H | (type, buf, len): waits until main's line P2.10 reaches the expected level, flips the expectation, sends header {len<=128, type} and payload |
| `panel:0x00001270` | uiComm_init | H | UART0 250000 8N1, handshake pins P2.10 in / P3.0 out, sends type 0 "READY"+u32 version (panel:0x20000004 = 0x03150161) |
| `panel:0x00001350` | strip_refreshTask | H | task: writes all 13 framebuffers (4 pages, columns 127..0, XOR if inverted) to the LCDs, then sleeps 50 ms |
| `panel:0x000013b8` | led_pwmTask | H | task: loops led_pwmFrame with 2160 us per phase |
| `panel:0x000013c4` | led_stateTask | H | task: per pass (900 us sleep) applies off/lit and toggles blinking rings between colour and black every half-period passes |
| `panel:0x000014d4` | led_setPeriod | H | (ring<12, period): half-period = period/2 (min 1); if the ring is in state 2, re-phases every state-2 ring (dark, counter 0) |
| `panel:0x00001560` | led_setColour | H | (see the note) |
| `panel:0x00001598` | led_setState | H | (ring<12, state 0 off / 1 lit / 2 blink synced / 3 blink free), resets the ring's blink counter |
| `panel:0x000015cc` | strip_fill | H | flag 0x80: framebuffer to 0xff |
| `panel:0x000015e0` | strip_clear | H | flag 0x40: framebuffer to 0 (black) |
| `panel:0x000015f4` | strip_setInvert | H | flags 0x100 / 0x200: inverted display on / off (byte at 0x10002ba0 + display) |
| `panel:0x00001600` | strip_framebuffer | H | (display) returns 0x100011a0 + display*0x200 (128x32, MSB = top pixel) |
| `panel:0x000016a4` | event_post | H | calls the listeners registered for the event's class |
| `panel:0x00001704` | enc_pollTask | H | task: samples all 8 encoders every 250 us |
| `panel:0x0000171c` | enc_postDeltas | H | reads-and-clears each count; posts class 2 {code, delta}; code 7 suppressed while keys 8..11 are held |
| `panel:0x00001758` | input_scanKeys | H | 32 keys (0..0x13 GPIO active low, 0x14..0x1f touch): press 1, release 2 (+3 if before hold), hold 5 after 1.0 s |
| `panel:0x0000182c` | input_scanTask | H | task every 10 ms: encoder events, key events, then posts class 3 (flush tick) |
| `panel:0x00001850` | event_addListener | H | (class, {handler, ctx}) into a 64-slot list per class |
| `panel:0x000018b8` | input_init | H | clears listener table, encoder table, touch controller init, first scans, starts tasks 0x1704/0x16f4/0x182c, posts class 3 |
| `panel:0x0000197e` | evq_append | H | appends an 8-byte event (max 100); merges consecutive class 2 code 7 events by adding values |
| `panel:0x000019c8` | evq_flush | H | class 3 listener: when >= 3 ticks since last flush and events queued, swaps buffers and sends each as type 1 |
| `panel:0x00001a60` | panel_rxTask | H | task: receives messages; type 2 (>=0x4a) strip record, type 3 (>=0xc) LED record; other types ignored; stops forever on a UART error |
| `panel:0x00001a9a` | panel_ledModeSwitch | H | LED record mode jump table: 1 off, 2 lit (colour), 6 blink synced (state 2 + period), 10 blink free (state 3 + period), 3/4/5/7/8/9 ignored |
| `panel:0x00001d1c` | panel_appInit | H | uiComm init + READY, input init, LED/strip init, registers queue listeners for classes 1/2 and the flush on class 3, starts receive task 0x1a60 |
| `panel:0x00001da8` | strip_select | H | (display) puts the 4-bit display number on the select pins |
| `panel:0x00001dd4` | strip_cmd | H | A0 low, one SPI byte |
| `panel:0x00001e14` | strip_data | H | A0 high, one SPI byte |
| `panel:0x00001e94` | strip_lcdInit | H | SSP1 8 MHz mode 3, A0 P1.30, reset P0.12, select P1.21/P1.20/P4.0/P1.22; per display ST7565-type init (A2 A0 C8 23 F8 00 81 28 2F), clear, AF on |
| `panel:0x00002718` | touch_init | H | I2C0 400 kHz, reset P3.23, change line P0.29; device 0x1c; reads regs 0..4, writes 0x14 to regs 0x10..0x1b (AT42QT2120-style detect thresholds) |
| `panel:0x0000283c` | touch_poll | H | reads regs 3 and 4 (key status) into a 16-bit mask |
| `panel:0x0000287c` | touch_isPressed | H | (k<12) key status bit table 0x2f10 \[5,4,3,2,1,0,6,7,8,9,10,11\] -> touch code 0x14+k |
| `panel:0x00002940` | font_glyph | H | (char, font 1..6) -> glyph pointer from tables at 0x2000020c/0x2000000c/0x2000063c/0x2000043c/0x20000860/0x20000a60 |
| `panel:0x00002988` | strip_drawBitmap | H | (display, x, y, bitmap, align, mode 0 copy / 1 OR / 2 erase, gap) draws a {w,h,data} glyph at any y |
| `panel:0x00002b60` | strip_drawText | H | (display, font 1..6, text, x, y, align 0..7, mode): measures, drops trailing chars until x>=0 for centre/right, draws glyphs; no right/bottom clipping |
| `panel:0x00002e40` | input_keyPinTable | H | 20 (port,pin) pairs for key codes 0..0x13 |
| `panel:0x00003a06` | font_gapTable | H | extra columns between characters per font 1..6: 3,3,1,1,3,2 |
| `panel:0x10000440` | panel_sleepUs | H | sleep the calling task for ceil(us/20) ticks (argument in microseconds) |
| `panel:0x2000040c` | icon_set2 | H | 12 items: small triangles, 128x32 frame, dotted line, bar, chevrons, PRESET banner solid/greyed (set 2) |
| `panel:0x2000083c` | icon_set0 | H | 9 note-value glyphs 13 px high (strip icon set 0) |
| `panel:0x20000c60` | icon_set3 | H | 18 items: camera icons 1..8 outline/filled (snapshots), SNAPSHOT banner with down/up chevrons (set 3) |
| `panel:0x20000ca8` | icon_set1 | H | 6 shapes 26 px: left/right triangles, circle, square, solid and greyed (set 1) |
