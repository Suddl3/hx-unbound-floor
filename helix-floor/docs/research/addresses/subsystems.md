# Address index: Footswitches, controllers, MIDI, snapshots, tuner and meters

Every **high-confidence** address found for this part of firmware 3.80.0 (the subsystem notes explain it). An index from the mapping and verification passes of 2026-12-01, **not re-checked entry by entry**: use it to find things, and verify an entry before you build on it. Names are ours (see the [index](../README.md)).

| Address | Name | | What |
|---|---|---|---|
| `0x100011ec` | __aeabi_dadd | H | soft double add |
| `0x100014a8` | __aeabi_f2d | H | float -> double |
| `0x10001558` | __aeabi_dmul | H | (see the note) |
| `0x10001a8c` | __aeabi_d2iz | H | double -> int, truncating |
| `0x100062c4` | adc_read | H | (adc 0/1, ch, u32*) reads ADCn data register (0x400e3010/0x400e4010 + 4*ch), result bits 15:6 when DONE |
| `0x100065f4` | pot_readRaw | H | (0) -> ADC0 channel 7 (volume pot) 0..1023 |
| `0x10006644` | pedal_readRaw | H | (pedal 0..2) -> 10-bit ADC0 value via 0x100062c4; channels from bytes 0x1000c2dc = 2,5,3 |
| `0x100067ac` | midiDin_rxTask | H | Reads UART bytes, echoes each byte when soft-thru flag 0x10083f08 = 1, parses with 0x10006f28 into 0x10082c68 and calls the registered rx callback (0x10082cf0 = ... |
| `0x10006884` | midiDin_sendMsg | H | Encode (0x10007094) and write one message to UART 1 under mutex 0x10083d00 |
| `0x100068e0` | midiDin_sendL6Sysex | H | Writes F0 00 01 0C + payload + F7 (Line 6 manufacturer id) to DIN |
| `0x100069d0` | midiDin_init | H | DIN MIDI on UART 1 at 31250 baud, rx task 0x100067ac (prio 0x3d), sets ready flag 0x10082cd8 |
| `0x10006ac0` | l6LinkBC_watchdog | H | Every 100 ms: no bytes for 650 ms -> cb(0); bytes again -> cb(1); cb pointer 0x10083f0c |
| `0x10006b44` | l6LinkBC_rxTask | H | UART 3 bytes -> MIDI byte parser 0x10006f28 -> ring 0x285a3410 (4 x 0x50 B), signals semaphore 0x10084320 |
| `0x10006c04` | l6LinkBC_read | H | (msg, buf, size) next message from the ring; SysEx payload copied to buf |
| `0x10006ca4` | l6LinkBC_init | H | Opens UART 3, starts rx task 0x10006b45 (prio 0x41) and watchdog 0x10006ac1 (prio 0xf) |
| `0x10007094` | midi_encode | H | Message struct -> bytes. Types: 0 note off, 1 note on, 2 poly AT, 3 CC, 4 pitch bend (u16 at +10), 5 PC, 6 channel AT, 8..0x10 MMC (F0 7F 7F 06 01..09 F7: stop, play ... |
| `0x100072bc` | l6Link_topologyTimer | H | Timer handler: calls app callback with event 0 |
| `0x100072e8` | l6Link_truncateDevices | H | (n) drop devices from index n, set count, restart the 2 s timer that fires app event 0 |
| `0x100073a4` | l6Link_rxTask | H | Task (prio 0x3d): reads link messages, handles Line 6 discovery SysEx (7F 7F 20 n), routes device CCs to the unit rx fn and app event 1 |
| `0x1000777c` | l6Link_sendSysex | H | (bytes, len) packs bytes big-endian into words at 0x28082614 and writes them with header 0x4084xxxx via digitalAudioIo 0x1000967c |
| `0x10007800` | l6Link_announceAddress | H | Sends a fixed 8-byte message carrying the unit address via digitalAudioIo |
| `0x10007858` | l6Link_deviceCount | H | Returns connected unit count (0x28082540+0x78) |
| `0x100078a4` | l6Link_deviceByIndex | H | (i, &dev) device record 0x28082540+(i+1)*0x18 |
| `0x100078c8` | l6Link_deviceByAddress | H | (addr, &dev) device whose +0x10 equals addr |
| `0x1000792c` | l6Link_init | H | (app cb) brings up digitalAudioIo (0x100098a4) and l6LinkBC, starts task 0x100073a5, stores cb at 0x28082540+0x140 |
| `0x10007a30` | l6LinkDt_sendParam | H | (code, b, value, dev) Line 6 SysEx cmd 0x63 to a DT unit, value split 7-bit |
| `0x10007ad4` | l6LinkDt_onCc | H | DT rx: CC 0x12/0x13/0x49/0x4b/0x4d from a unit update the matching DT param object (clamped) |
| `0x10007d98` | l6Link_isDt | H | product byte (+0x11) == 0x15 |
| `0x10007da8` | l6LinkDt_bind | H | Binds a DT unit to an app record and builds its parameter objects |
| `0x100086f8` | l6Link_isPowercab | H | product byte == 0x23 |
| `0x10008708` | l6Link_powercabSubtype | H | 0 not Powercab, else +0x12 subtype (1 or 2) |
| `0x10008c38` | l6LinkT18_sendParam | H | Line 6 SysEx cmd 0x73 to a product-0x18 unit |
| `0x10008e98` | l6Link_isType18 | H | product byte == 0x18 (unidentified product) |
| `0x10008ea8` | l6LinkT18_bind | H | Binds a product-0x18 unit: 3 param objects, sends cmd 0x73 (0x10008c38) and the address announce |
| `0x10009068` | variaxDrv_sendRaw | H | Encodes a message and sends it (header type 2) |
| `0x100090c4` | variaxDrv_sendSysex | H | Sends F0 00 01 0C + payload + F7 (header type 2) |
| `0x100091ec` | variaxDrv_rxTask | H | Packet type 1 = connection status (sends 07 00 2A 01 on connect, calls status cb); type 3 = MIDI bytes -> parser -> message cb |
| `0x100094f4` | variaxDrv_isConnected | H | Returns connected byte 0x1008474c |
| `0x10009528` | variaxDrv_init | H | Opens message-stream port 0x113, starts rx task 0x100091ed (prio 0x3d) |
| `0x1000961c` | digitalAudioIo_sendCmd | H | sends {cmd<<24/1, value}: cmd 4 = rate code, cmd 1/2/3 = path enable 1 / disable 0 |
| `0x1000967c` | digitalAudioIo_sendBlock | H | sends cmd 5 data block (optional leading word); used by the L6 Link driver |
| `0x10009778` | digitalAudioIo_setRate | H | setting 7 Sample Rate (0 44.1, 1 48, 2 88.2, 3 96 kHz): disable path, set rate, enable path (skipped while L6 Link override) |
| `0x100097a8` | digitalAudioIo_setOutput | H | setting 6 Digital Output: 2 = S/PDIF, 3 = AES/EBU; re-sends path enables and rate |
| `0x10009850` | digitalAudioIo_l6LinkOverride | H | on: path 2 off, rate code 3, path 1 on; off: back to stored rate/path |
| `0x100098a4` | digitalAudioIo_open | H | opens the message stream on channel 0x212 (DSP B family, M); called by l6Link init 0x1000792c |
| `0x28082540` | g_l6Link | H | Driver state: device records 4 x 0x18 at +0x18 (+0 send fn, +4 rx fn, +8 app record, +0x10 address, +0x11 product, +0x12 subtype, +0x14 present), +0x78 count, +0x140 app ... |
| `0x28082684` | g_digitalAudioIo | H | driver state: +0 rate code, +1 output mode 2/3, +4 stream port, +0x1e4 port ptr, +0x3f8 L6 Link override, +0x3f9 open |
| `0x28082b0c` | globalEQ_labels | H | 13 x 27 B labels for 0xbe..0xca (Low Freq .. Apply EQ) |
| `0x280835c4` | globalEQ_pageTable | H | u16\[3\]\[6\] setting IDs per Global EQ inspector page; 0x17e = empty |
| `0x280836cc` | l6app_addressTable | H | u8\[4\]\[4\] L6 address per unit by unit count: {3},{1,2},{1,3,2},{1,1,2,2} |
| `0x280836dc` | g_l6app | H | appL6Link object 0x1630 B: DT records 4x0x1bc at +0, product-0x18 records 4x0x88 at +0x6f0, Powercab records 4x0x348 at +0x910 |
| `0x2808bdb0` | pedal_isConnected | H | (pedal) -> cal +0x12 |
| `0x2808c140` | pedal_postVirtual | H | (pedal, value 0..127) posts class 6 with value/127; only caller 0x280c7d98 (MIDI CC 1-3 global functions). Not the scan task's poster |
| `0x2808c280` | pedal_setPolarity | H | (pedal, inv) writes cal +0x11; called by setting_set/limits for settings 0x44..0x46 (EXP 1-3 polarity) |
| `0x280928ac` | ctrl_getModel | H | Returns 0x28180750 (controllers model) |
| `0x28092fac` | app_postWork | H | Queue a signal {link,link,callback} on the app work list 0x2817f2b4 and wake sem 0x2817f2a8 unless already queued |
| `0x28093018` | app_isBusy | H | Returns byte 0x2818a325; MIDI and other async requests are dropped while it is set |
| `0x28096080` | l6_settingLabels | H | Long labels for setting IDs 0xfa..0x17d, 27 B each (Powercab Remote .. DT Select) |
| `0x2809cbb4` | midiClk_rxTick | H | Queues an 8-byte clock event {port 0 USB/1 DIN, kind 3, -, -, u32 time} into ring 0x28196948 (mutex 0x28196940, sem 0x28196938) when 0x28195624\[0\] and \[1\] are set ... |
| `0x2809d09c` | variax_sendR | H | (sub, value) Line 6 SysEx F0 00 01 0C <family> <model> 52 sub value F7 to guitar and USB, only if model==5 and version >= "0180" |
| `0x2809d140` | variax_applyGuitarControl | H | CC 7 / CC 79 -> Volume/Tone Knob settings (Global or Per Preset, respecting Lock Control); PC n<60 -> Model = n+1 |
| `0x2809d358` | variax_onGuitarMsg | H | Rx from the Variax port: mirror CC/PC/Line 6 SysEx to USB ch 16, parse name/model/info/'R' replies, answer identity request |
| `0x2809d740` | variax_clearState | H | Resets the Variax state block 0x28196e84 |
| `0x2809d884` | variax_onUsbMsg | H | Rx from USB: CC/PC on ch 16 forwarded to the guitar on ch 1, identity request answered for the guitar, Line 6 family-07 SysEx forwarded |
| `0x2809da44` | variax_isConnected | H | Syncs state +0 with driver connected byte, clears state on drop; returns connected |
| `0x2809dae0` | variax_sendModel | H | PC to the guitar (and USB mirror) then two short queries |
| `0x2809db90` | variax_sendTone | H | CC 79 to the guitar and USB mirror |
| `0x2809dc0c` | variax_sendVolume | H | CC 7 to the guitar and USB mirror |
| `0x2809dc88` | variax_sendLocks | H | Lock Control value 1..7 -> three 'R' commands (sub 3 volume, 2 tone, 1 pickup select; 0 = locked) from tables 0x2809e3e8/3f0/3f8 |
| `0x2809dd20` | variax_sendTuning | H | Six custom string tunings as 'R' sub 4 SysEx (newer guitars only) |
| `0x2809de7c` | variax_sendStringLevels | H | Six string levels (float x 0x7ffffe, nibble split) as cmd 7F 05 SysEx |
| `0x2809e11c` | variax_modelNameText | H | Value text for 0x22/0x2d: copies the guitar's model name 0x28196e98 |
| `0x2809e180` | variax_appInit | H | Sets up input channel 0x28196dd4 (USB+Variax rx), outputs 0x28196e0c (Variax) and 0x28196e48 (USB), sends start-up queries if a guitar is up |
| `0x280a114c` | cc_sendCC | H | (cc, slot) sends Control Change: channel = param1-1 or base channel (setting 9), CC# param2, value param3, via 0x28111190(cc+0x38, msg) |
| `0x280a12d0` | cc_sendBankProg | H | (cc, slot) sends CC0 (param2-1), CC32 (param3-1) and Program Change (param4-1), each only if nonzero |
| `0x280a15f8` | cc_init | H | Registers tick listener, creates MIDI out channel (route 3) and attaches it to the MIDI manager, starts cc_waitTask |
| `0x280a1d00` | cc_snapshotCommand | H | command-center action byte: 1 next, 2 previous, >=3 select (byte-3) |
| `0x280a1e58` | cc_waitTask | H | 1 ms task (prio 0x10): counts instant wait timers down and fires the expired instant command |
| `0x280a2020` | cc_fireSwitch | H | (cc, slot, pressed, ?) footswitch/toe command on press/release: CC, CC toggle, Bank/Prog, Note on/off, MMC, Ext Amp outputs 0x36/0x37, CV out, Hotkey, HX ... |
| `0x280a2284` | cc_sendOnPresetLoad | H | Sends instant 1-6 (or arms wait = value*50 ms) and re-sends FS CC-toggle / CV-toggle / Ext Amp states after a preset load |
| `0x280a257c` | cc_onPresetEvent | H | Preset-management event handler: event {1,6} -> cc_sendOnPresetLoad; {3,0x11} -> 0x2809c580 (hotkey release, name M) |
| `0x280a25c4` | cc_fireInstant | H | (cc, slot, useWait) sends one instant command now or arms its timer (+0x1f8) with value*5 |
| `0x280a26b8` | cc_onExpPedal | H | (cc, ev, slot) real entry (Ghidra puts it at 0x280a26c0): class 6 only; type 3 sends CC min+(max-min)*v, type 10 drives CV out |
| `0x280a2b6c` | cc_getType | H | (cc, slot) -> type byte +0x74+slot; 0x280a2c7c (cc,slot,k) -> param +0x8c+7*slot+k |
| `0x280a2c8c` | cc_setParam | H | (cc, slot, k, v) stores a param, syncs FS LED state for toggle kinds, snapshot copy, posts 0x24112 if changed |
| `0x280a3ae8` | cc_typeNames | H | 22 command types (10 B): 0 None,1 MIDI CC,2 CC Toggle,3 MIDI CC (EXP),4 Bank/Prog,5 Note On,6 MMC,7/8 Ext Amp,9/10 CV Out,11 CV Toggle,12/13 Hotkey,14 HX Preset,15 HX ... |
| `0x280a45f8` | cc_typeLayout | H | u8\[22\]\[7\] param kind per type and param index (kind 1 MIDI Ch, 2 CC#, 3 value, 6/7 dim/lit, 8-10 bank/prog, 30 wait time...); limits per kind {min,max,?,default} at ... |
| `0x280a4d54` | cc_slotNames | H | 24 slots, 0x13 B each: 0-5 Instant 1-6, 6-17 Footswitch 1-12, 18 EXP Toe Switch, 19-21 EXP 1-3, 22 Variax Volume Knob, 23 Variax Tone Knob |
| `0x280a4f90` | cc_expListener | H | Class 6 listener (registered by 0x280a55f0): pedal 0..2 -> cc_onExpPedal slot 19+pedal, skipped while overlay 2 is shown; 0x280a4fbc = Variax knob (route 4 MIDI CC) -> ... |
| `0x280a7168` | ctrl_freeSlot | H | (model, i) frees entry i (slot=0x40, kind/src cleared, unlinked) and sends the editor change event 0x14110 |
| `0x280a7314` | ctrl_removeSlot | H | (model, i, refreshFs) frees entry i with footswitch label refresh and snapshot cleanup (0x280da8d4) |
| `0x280a73c0` | ctrl_notifyEditor | H | Builds the 0x3c-byte change record for an entry and posts event 0x14110 (0x280ea058); 0x280a8c10 is the same with a null check |
| `0x280a7524` | ctrl_unpackEntry | H | Reads one entry from preset msgpack map: keys 0 src,1 cc#,2 min,3 max,4 kind or block ref,5 block,6..13 kind fields |
| `0x280a7930` | ctrl_sourceName | H | (src) -> name string from 0x280aaff0, src >= 20 -> default string |
| `0x280a7950` | ctrl_apply | H | (model, src, cc#, float bits in r3, soft-float) walks the source's list; kind0 lerps min..max (bool: <0.5 min) and sets the block param via HelixCore_2813abdc; kind1 ... |
| `0x280a806c` | ctrl_learnActive | H | Returns learn-armed byte +0x2558; 0x280a80e8 clears it |
| `0x280a8078` | ctrl_learnArmParam | H | Arms learn for a block param: sets cb/ctx, block +0x2560, half +0x2564, sel +0x2568, param +0x256c, flag +0x2570, +0x2558=1 kind 0 |
| `0x280a80a8` | ctrl_learnArmSetting | H | Arms learn for a global setting (kind 1; target +0x2564, setting id +0x2560) |
| `0x280a80cc` | ctrl_learnArmBypass | H | Arms learn for block bypass (kind 2; block +0x2560) |
| `0x280a83dc` | ctrl_assignSetting | H | (model, src, cc#, target, settingId u16) assign/replace a global-setting entry (kind 1); src 0 = unassign |
| `0x280a8730` | ctrl_assignBypass | H | (model, src, cc#, block, threshold %, u16) assign a block-bypass entry (kind 2); src 0 = remove; seeds state from current pedal position |
| `0x280a89ec` | ctrl_copyBlock | H | Copies all entries that target a block into the buffer model+0x134c (count +0x254c); 0x280a91d4 pastes them onto another block (M) |
| `0x280a8d68` | ctrl_assignParam | H | (model, src, cc#, block, sel, param, flag u8, half) assign/replace a block-parameter entry (kind 0); min/max seeded from the param limits (0x2814a834); errors with "Too ... |
| `0x280a9110` | ctrl_learnFire | H | (model, src, cc#) when learn armed (+0x2558) assigns the armed target to the moved controller by kind (+0x2559), then calls callback +0x2550(+0x2554); src 11/17 refused |
| `0x280aaff0` | ctrl_sourceNames | H | Controller source ids: 0 None, 1-3 EXP Pedal 1-3, 4 Variax Vol, 5 Variax Tone, 6-17 Footswitch 1-12, 18 MIDI CC, 19 Snapshots (u32 string ptrs) |
| `0x280b1c00` | favorites_insertRaw | H | inserts/overwrites an entry from a block copy (kinds 6/7 only) |
| `0x280b20f0` | favorites_count | H | count at model+0xa800 (max 128) |
| `0x280b20fc` | favorites_getName | H | copies entry name (+1) |
| `0x280b224c` | favorites_restoreAssigns | H | reapplies the favorite's footswitch, colour and controller assignments to a position |
| `0x280b234c` | favorites_entry | H | model + idx*0x150 |
| `0x280b2648` | favorites_match | H | compares a block's model and parameters (floats within 1e-6) with each favorite and records the match in HelixCore |
| `0x280b2a38` | favorites_indexOfPosition | H | returns the favorite index linked to a block position, optionally re-matching via 0x280b2648 |
| `0x280b2aa4` | favorites_matchAll | H | runs the match for positions 0..31 |
| `0x280b2dd8` | favorites_get | H | opens the Favorites rJFS store if needed and returns the 0xa808 B model (0x28198530 + handle+0x4c) |
| `0x280b2e34` | favorites_save | H | writes the whole 0xa808 B model to the store |
| `0x280b4078` | expToe_getState | H | Returns byte +0x41 of perform view 0x281854a0 = EXP toe state (1 EXP 1, 2 EXP 2, 0 external EXP 2 present); +0x42 previous |
| `0x280b6320` | fsPerf_stompToggle | H | (view, fs): walks the switch's node list; type 1: toggle node+0x20, refresh colour, call HelixCoreExtensions_281483d0(preset, blockPos, on, 1) (looper blocks go to ... |
| `0x280b7a04` | fsPerf_doSwitch | H | (view, fs): commits a pending assignment if armed, then dispatches on the switch function type (table 0x28185324): type-1 index jump at 0x280b7a70 'subs r3,#1; cmp ... |
| `0x280b7a7c` | fsPerf_typeJumpTable | H | 20 Thumb targets for types 1..0x14: 1 tap/tuner, 2 stomp 0x280b7c5b, 3/4 bank up/down, 5/6 preset +/-, 7/8 snapshot +/-, 9/10 mode change, 0xb/0xc no-op (0x280b7a61) ... |
| `0x280b7fd8` | fsPerf_onKey | H | 'perfV-sw' class-1 listener (ctx 0x281854a0): press (value 1) of code 0x20+k (k<12) sets pressed\[k\] (view+0x6b+k) and calls 0x280b7a04(view, k) once; release (value 2) ... |
| `0x280b90d0` | fsPerf_overlayHandler | H | overlay handler (no Ghidra function): on show registers 'perfV-sw' listener (handler 0x280b7fd8, class 1) and repaints all strips via 0x280b6238; on hide unregisters and ... |
| `0x280bc9dc` | fsStomp_unassignNode | H | (model, fs, j): unlinks node j; if the switch list becomes empty, clears all 8 nodes and the momentary/label/colour flags; posts 0xc10d and core notice (twin 0x280bc85c ... |
| `0x280bd74c` | fsStomp_listHead | H | (model, fs) -> &slot list sentinel (model + 0x20*(fs+1)) |
| `0x280bd76c` | fsStomp_firstNode | H | (model, fs<13) -> first assignment node or 0 when empty |
| `0x280bdd20` | fsStomp_autoLabel | H | (model, fs, out): auto label when no custom label: "MULTIPLE (n)" for n>=2 visible nodes, favourite name or node name for one node |
| `0x280bde54` | fsStomp_setLabel | H | (model, fs, str): copies up to 0x11 bytes (16 chars + NUL) into slot +0xa under the model mutex; editor cmd handler 0x280f2f48 calls it then setLabelFlag(1) |
| `0x280bdea0` | fsStomp_setLabelFlag | H | (model, fs, on): writes slot +9, posts editor notice 0xc10e {3, fs} and marks preset changed (0x281049f0); getter 0x280bde80, label pointer getter 0x280bde34 |
| `0x280bdef0` | fsStomp_colourIndexToRgb | H | (model, idx, on) -> 0x00BBGGRR LED colour, bright when on (e.g. Red ff,00,03), dim when off (0c,00,02); 0x280bdfd0 is the same for (model, fs) using the slot colour and ... |
| `0x280be100` | fsStomp_setColourIndex | H | (model, fs, idx 0..11 = Auto, White, Red, Dark Orange, Light Orange, Yellow, Green, Turquoise, Blue, Violet, Pink, Off; names at 0x280c1da0 stride 0x10): writes slot ... |
| `0x280be144` | fsStomp_setColourFlag | H | (model, fs, on): writes slot +0x1b (use the custom colour), posts 0xc10e, marks preset changed; getter 0x280be124 |
| `0x280be1a8` | fsStomp_getMomentary | H | (model, fs) -> slot +8; when set, 0x280b7a04 acts on release too (momentary); setter 0x280be1c8 (editor cmd 0x3a) also notifies Command Center switch fs+6, posts 0xc10e |
| `0x280be2b0` | fsStomp_fillBlockNode | H | (model, fs, j, blockPos): reads block type/state from the core, writes type 1, on = enabled, name (model name, or Input/Output/Split.../Join/Impulse Response), RGB from ... |
| `0x280be60c` | fsStomp_armPendingAssign | H | (model, cb, ctx, blockPos): arms 'press a switch to assign' (+0x14 = 1); 0x280be600 reads, 0x280be604 clears; armed by bypassAssignInspView 0x2809ed38 |
| `0x280bf734` | fsStomp_assignBlockBypass | H | (model, fs, blockPos, assign): assign=1 moves the block from any other switch and adds a type-1 node in the first free slot (-0x1f = full, or looper on fs 12); assign=0 ... |
| `0x280bfc8c` | fsStomp_commitPendingAssign | H | (model, fs): on the next switch press, assigns the pending block (0x280bf734) and calls cb(ctx); returns -0x1e looper switch, -0x22 looper to populated switch, -0x1f ... |
| `0x280c145c` | fsStomp_serialize | H | writes the model as msgpack map {7: EXP mode byte (view+0x41), 8: array\[13\] of node maps}; each node map: 10 slot, 11 node (0x280c0d80: 5 name, 6 RGB, 7 on, 8 target ... |
| `0x280c1704` | fsStomp_loadPreset | H | key 3 loader: {7 EXP byte, 8 array 13 of node lists, 5 string list}; node-map jump table 0x280c1b3a keys 8..16 (8 = legacy layout shift); others -> -3 |
| `0x280c2288` | globalEQInsp_panelSetup | H | sets colours/styles of the six-knob panel for the Global EQ inspector |
| `0x280c24b4` | globalEQInsp_paintKnobs | H | draws the six knob labels/values of the current page and the BYPASS hint |
| `0x280c2608` | globalEQInsp_onSettingChange | H | repaints knobs when a setting 0xbe..0xca changes (msg type 9) |
| `0x280c265c` | globalEQInsp_setModeUi | H | draws mode 0 knobs, mode 1 action, mode 2 "Reset Global EQ?" dialog |
| `0x280c277c` | globalEQInsp_setMode | H | changes +0x40 mode (keeps previous in +0x41) and repaints |
| `0x280c27b8` | globalEQInsp_onButton | H | button codes: 4 toggle on/off, 6/7 page, 0xc..0x11 reset knob setting, 5 action mode, mode 2 knob 6 reset all |
| `0x280c2a14` | globalEQInsp_handler | H | layer 8 show/hide: registers encoder (0x280c235c) and button (0x280c27b8) listeners, sets up panel, reads on/off |
| `0x280c2aa0` | globalEQInsp_init | H | clears the 0x50 B inspector struct and sets its change callback 0x280c2608 |
| `0x280c2ab8` | globalEQView_onSettingChange | H | shows/hides the on-icon when setting 0xcb changes |
| `0x280c2b04` | globalEQView_paint | H | repaints only the on-icon |
| `0x280c2c0c` | globalEQView_init | H | view 2: static image 0x1b0, "Global EQ" title, on-icon 0x1af at (0x307,0xf) |
| `0x280c4490` | l6app_activePowercabMode | H | Reads setting 0xfa (Powercab Remote); returns setting 0xfc (Per Preset) or 0x120 (Global) Powercab Mode, 0 when Off |
| `0x280c44f4` | l6app_getObject | H | Returns the appL6Link object 0x280836dc |
| `0x280c44fc` | l6app_pushPowercabSetting | H | (obj, id, src, dev) Powercab setting 0xfa..0x143 changed: picks units by Speaker Select (0xfb/0x17c) and unit subtype, calls each param's send fn; 0xfc/0x120 re-push the ... |
| `0x280c53f4` | l6app_pushPowercabGroup | H | Helper: offsets a Powercab param id by unit index (+0xc) and Global mode (+0x24), then 0x280c44fc |
| `0x280c5480` | l6app_pushDtSetting | H | (obj, id, src, dev) DT setting 0x144..0x17d changed: honours DT Remote 0x144 and DT Select 0x145, sends to matching DT units |
| `0x280c59a0` | l6app_onLinkEvent | H | Driver event callback: event 0 = re-enumerate units (address table 0x280836cc) and push all settings; event 1 = knob moved on a unit -> setting write 0x28150914 with ... |
| `0x280c61d8` | l6app_init | H | (obj) memset 0x1630 B and l6Link_init(0x280c59a1); called from boot sequence at 0x28115a42 |
| `0x280c61f4` | looper_notifyListeners | H | Calls every looper-state listener in list 0x281b8768 (mutex 0x281b8760) with (state, ctx) |
| `0x280c622c` | looper_sendParam | H | Sets a looper block parameter through HelixCore_2813abdc: normal loopers use tables 0x280c78dc (param index) / 0x280c78ec (value) for 13 commands; models ... |
| `0x280c7604` | looper_command | H | For each looper block in list 0x281b8770 (mutex 0x281b8778): cmd 0-3 -> ops 0x280c6d3c/0x280c6c80/0x280c67a8/0x280c6b40, 4 -> 0x280c6dec, 5/6 and 7/8 set flags ... |
| `0x280c7a98` | midiIO_deferredWork | H | Callback of signal 0x281b8854, runs in the app task: pending PC/preset-step load (flag 0x281b8851 -> 0x28104484(setlist 0x281b87c8, preset 0x281b87c4)), looper-block cmd ... |
| `0x280c7cc8` | midiIO_onProgramChange | H | PC on base channel (omni honours 0x281b8910): setlist = pending CC32 bank or current (0x281043c0), checks the preset exists (0x281055c4), stores target and raises the ... |
| `0x280c7d98` | midiIO_globalCC | H | Global CC map (cc,val): 1-3 EXP pedal -> class-6 event via 0x2808c140; 49-53/54-58 -> footswitch key codes 0x20-0x24/0x26-0x2a and 59 -> 0x2c queued in ring 0x281b8780 ... |
| `0x280c8720` | midiIO_onCC | H | CC filter on msg{+8 ch,+9 cc,+10 val}: CC 4..31, 33..48 and >81 go to the controller/learn layer 0x280a7950(appData, source 0x12 = MIDI CC, cc, val/127) (or 0x280a9110 ... |
| `0x280c87b8` | midiIO_rxDin | H | DIN input callback (msg kind 1 = channel/realtime, 2 = sysex): MIDI Thru (setting 10) forwards to both outs; CC -> 0x280c8720 if channel = setting 9 (16 = omni); PC -> ... |
| `0x280c89e8` | midiIO_rxUsb | H | USB input callback, the same body as 0x280c87b8 except PC accepted when setting 12 is 2 or 3 and clock events use port 0 |
| `0x280c8c18` | midiIO_send | H | Send one MIDI message struct: PC (type 5) routed by setting 77 MIDI PC Send (1 DIN, 2 USB, 3 both, 0 none); every other type goes to USB out 0x281b8860 and DIN out ... |
| `0x280c8cf0` | midiIO_init | H | Called from app_init2 0x280933bc: creates mutex 0x281b8844, the deferred-work signal 0x281b8854 {0,0,0x280c7a99}, MIDI clock rx/tx init ... |
| `0x280d19f8` | sfModel_onTick | H | class-3 tick: counts +0x20 down; at zero calls mlist_refreshForBlock 0x2814babc for the selected block (not a Ghidra function) |
| `0x280d1ab4` | sfModel_hasRowB | H | (model, path) -> byte +0x25+path |
| `0x280d1ae4` | sfModel_category | H | (model, path, col) -> browser category at +0x4d+16*path+col (0 when > 18) |
| `0x280d1af8` | sf_colToPos | H | (path, col 0..15) -> block position 20*path + col+1 (row A) or 20*path + 11 + (col&7) (row B) |
| `0x280d1b24` | sf_posToCol | H | (model, pos) -> column; input B -> split column, outputs -> merge column |
| `0x280d1c24` | sfModel_modelIds | H | (model, &out) -> pointer to the 40 model ids at +0x70 |
| `0x280d1c2c` | sfModel_linkFavorites | H | once per favorites change (flag favorites+0xa804) asks 0x280b2a38(fav, pos, 1) for every occupied slot |
| `0x280d1d38` | sfModel_rebuildPath | H | (model, path): reads the 16 slots of a path from HelixCore (block_desc_get, bypass 0x2813a7ec, split/merge positions 0x28139d30/0x2813a1c4) |
| `0x280d1e7c` | sfModel_onCoreChange | H | core/preset-manager change callback: 1/3 rebuild all, 5/10 and 5/0xf re-read the block at pos, 5/0x11 bypass, 5/0x12 split bypass, 5/0xe rebuild path, 7 path-end flags ... |
| `0x280d23b0` | sfModel_moveLeftRight | H | move mode, joystick left/right: moves the selected block one place (nudge 0x28139144 / 0x28138f94) or the split (0x28139e14) / merge (0x2813a2a8, output 0x28139c4c) ... |
| `0x280d285c` | sfModel_cursorLeftRight | H | (model, path, dir): moves the selection one stop along the path through inputs, split, slots, merge and outputs; ends in select_block 0x281043ec; sets the reselect ... |
| `0x280d36f0` | sfModel_init | H | zeroes the model, sets merge columns to 8 and model ids to 0x2f2, installs change callback 0x280d1e7d and the class-3 tick listener 0x280d19f9 |
| `0x280d3754` | homeView_invalidatePath | H | (view, path) marks every widget of the path and the title widgets dirty |
| `0x280d41c4` | homeView_erasePath | H | (view, path, fb) erases all of a path's widgets |
| `0x280d42e0` | homeView_paintPath | H | (view, path, fb) paints all of a path's widgets (lines, corners, blocks, I/O, split, merge) |
| `0x280d4400` | homeView_initPathWidgets | H | (view, path): 16 block images, I/O, split and merge images, grey line rects, connectors, corner images; geometry from 0x280d8544 |
| `0x280d5214` | homeView_onKey | H | sfv-sw: 8/9 cursor up/down, 10/11 left/right (move in move mode), 4 BYPASS toggle on release, 0 with BYPASS held toggles setting 73, joystick release opens the model ... |
| `0x280d56b8` | homeView_onTick | H | sfv-tk: counts +0x19a1 down and loads the pending preset with 0x28104484 |
| `0x280d56e0` | homeView_setSnapshotIcon | H | (view, snapshot): +0x18bc picture 0x1ec + 2*snapshot (+1 when setting 73 Snapshot Edits = 1) |
| `0x280d5ac0` | homeView_updateTitle | H | switches the title between preset number+name, "Bypass Assign" (layer 12, or editInspView mode 3) and "Controller Assign" (layer 11); +0x61 = 0/1/2 |
| `0x280d5c30` | homeView_onEncoder | H | sfv-enc: code 6 steps the pending preset (+0x19a0, 30-tick delay); code 7 moves the cursor depending on setting 104 and the joystick-held flag 0x28188dac |
| `0x280d6064` | homeView_onCoreChange | H | (see the note) |
| `0x280d7360` | homeView_showHandler | H | true entry of the view handler (ui.md lists 0x280d735c): on show registers sfv-enc/sw/tk, reads setting 0xcb, refreshes, moves the meter to the selected block; on hide ... |
| `0x280d7488` | homeView_init | H | builds title labels, title icons, link icons, move icon and both paths' widgets (0x280d4400); +4 = change callback 0x280d6065 |
| `0x280d794c` | tbl_inputPictures | H | 0x18 B per input source: picture ids for the input A/B images (index from 0x28139a24) |
| `0x280d7ae4` | tbl_outputPictures | H | 0x18 B per output destination (index from 0x28139bb0) |
| `0x280d837c` | tbl_blockPictures | H | u32\[19\]\[6\] picture ids per category: 0 normal, 1 selected in move mode, 2 selected, +3 bypassed (category 0 = 0x99) |
| `0x280d8544` | tbl_pathY | H | u32\[2\] path centre y = 126, 270 |
| `0x280d8c68` | snapshotRecord_copy | H | (model, dst, src, full): copy blocks, used param/CC entries, tempo, pedal; full=1 also name, custom flag, LED and sets dst valid |
| `0x280d8efc` | snapshotRecord_init | H | (model, rec, name): tempo 120.0, valid/custom 0, LED 0, pedal 2, block bytes 0 (split positions from core), param slots 0x40, CC slots 0x18, name strncpy 11 |
| `0x280d9570` | snapshot_copy | H | (model, dst, src, full) dst,src<8 -> copyRecord, notify 0x44115 {src,dst}; used by 'Copy Snapshot' (0x280d8594 case 0, full=1) and select |
| `0x280d95d0` | snapshot_copyToClipboard | H | current record -> clipboard model+0x16dc (editor cmd 0x5a 'Z') |
| `0x280d9624` | snapshot_pasteClipboard | H | clipboard -> current record (editor cmd 0x5a '\['; the caller then re-selects the current snapshot) |
| `0x280d9680` | snapshot_swap | H | (model, a, b): swap two whole records (blocks, entries, tempo, LED, pedal, name, custom flag), both marked valid, current index follows, notify 0x44116 |
| `0x280d9a68` | snapshot_resetAll | H | clear both entry counts, all positions follow snapshot, re-init all 8 records with default names (preset load paths) |
| `0x280d9c34` | snapshot_recordParam | H | (model, ctlIdx, value5): update the current record's entry for controller-assignment ctlIdx (unless Discard) or append a new entry to all 8 records; count model+0x16d5 ... |
| `0x280d9fa4` | snapshot_coreListener | H | model+0 listener: preset load 1/5 suspend, 1/6 resume + backup; 2/0xd clears recall flag; kind 5 bypass events store block on/off (ignored while recalling or source 4) ... |
| `0x280da8d4` | snapshot_removeParam | H | (model, ctlIdx): delete that param entry from all 8 records, shift the rest, count-1 (called when a controller assignment is cleared) |
| `0x280db13c` | snapshot_getBlockFollows | H | (model, pos) -> model+0x16ac\[pos\] (pos>=40 -> 1) |
| `0x280db14c` | snapshot_setBlockFollows | H | (model, pos, flag): model+0x16ac\[pos\]=flag, copies live block on/off into all 8 records, hdi event 0xe02, notify 0x4411a if changed (editor cmd 0x66, edit inspector) |
| `0x280db1ec` | snapshot_select | H | select/recall snapshot (model, n<8) -> 0 or -0x2e; reselect toggles back if setting 103; invalid target gets a copy of current without core calls; else per position ... |
| `0x280dbbc0` | snapshot_getCurrent | H | returns model+0x16d7 (no lock); 17 callers |
| `0x280dbc44` | snapshot_getName | H | (model, n) -> &name (model+n*0x2d4+0x2d2), NUL-terminated <=10 chars |
| `0x280dbc54` | snapshot_rename | H | (model, n, name): custom flag=1, strncpy 10 into +0x2d2, notify 0x44114 (editor cmd 0x59) |
| `0x280dbc94` | snapshot_resetName | H | custom flag=0, name back to 'SNAPSHOT n+1', notify 0x4411b |
| `0x280dbd18` | snapshot_captureLive | H | before preset save (editor 0x45-0x47, save view): copy live block on/off, param values, CC states, Preset BPM (if Per Snapshot) and EXP toggle into the current record |
| `0x280dc07c` | snapshot_setPedalState | H | stores EXP toggle state 1/2 into current record +0x2d1 unless Snapshot Edits=Discard; called by EXP toggle 0x280b4e44; recalled at the end of select |
| `0x280dc178` | snapshotModel_init | H | boot constructor (app init 0x280933bc): clear 0x1a48 B, mutexes, listener ptr, all positions follow snapshot, names 'SNAPSHOT n', tempo 120, empty lists |
| `0x280dc214` | snapshot_serialize | H | msgpack map {6 cur, 7 nCC, 8 nParam, 9 40, 10 \[8 x {0 valid, 1 CC list, 2 param list, 3 \[40 x \[false, not-on\]\], 4 name, 14 custom, 5 f32 tempo, 11 pedal, 12 LED}\] ... |
| `0x280dd7c8` | tapTempo_onTap | H | tap: interval from micros, >1714286 us restarts; average of up to the last 8; BPM=60e6/avg clamped 40..240; setting 16 (Tempo Select<2) or 15 (Global) via 0x28150914(src ... |
| `0x280ddaf0` | tempoInsp_paintKnob | H | draws one tempo knob; shows "External" when mode flag 0x2818a32c set |
| `0x280ddd74` | tempoInsp_onKnob | H | steps the knob's setting and writes it through 0x28150914 source 7; locked for Tempo/BPM when mode flag set |
| `0x280ddf50` | tempoInsp_handler | H | layer 10 show/hide: listeners for buttons (0x280ddcdc), knobs (0x280ddedc), tick (0x280ddac4); knobs 3..6 = settings 13, 76, 14, 15/16 |
| `0x280dea64` | tunerInspView_show | H | Tuner settings page: pushes mode, reference, offsets on and six string offsets to HelixCore (0x2813b2d8, 0x2813b0ac, 0x2813b134, 0x2813b1bc x6, 0x2813b250) |
| `0x280dfc70` | tunerView_showHide | H | Tuner overlay show/hide: on show paints the overlay, reads setting 100, registers listeners, sets I/O meter mode (0x281474e0/0x28147590), disables meters 0x2814e028 and ... |
| `0x280e0000` | ctrlSer_writeRecord | H | Packs one entry into the 0x40-byte record at 0x281b9f8c (inverse of 0x280e0114), adds the element index and writes it as msgpack bin16 |
| `0x280e0114` | ctrl_entryKindFields | H | Shows per-kind entry fields: kind0 +0x30 i32 selector (-2 / -3 from +0x3c==0/1), +0x34 u32 param index, +0x38 u8 flag, +0x3c u32, +0x40 u8; kind1 +0x30 u16 setting id ... |
| `0x281043c0` | preset_currentSetlist | H | Current setlist index (0x28105608) |
| `0x281043d4` | preset_currentIndex | H | Current preset index |
| `0x28104484` | preset_load | H | (setlist, preset): meters off, load via 0x28106e50, notifies 0x501/0x601/0x701 through 0x28105aa0; used by MIDI PC, editor, UI |
| `0x2811007c` | midiManager_rxUsb | H | Same for USB into 0x282c4adc, also gated by 0x282c4ad8 (USB MIDI rx on) |
| `0x28110104` | midiManager_rxDin | H | Copies the driver message into 0x282c4ac4 (kind 1 channel msg / 2 sysex ptr+len) and calls every registered DIN input channel's callback, only when 0x28110744 = 1 |
| `0x28110248` | midiManager_addInput | H | Links an input channel into the per-port lists mgr+4 (DIN) / +0xc (USB) / +0x14 (Variax) by its port mask (+4: bit0 DIN, bit1 USB, bit2 Variax) |
| `0x28110508` | midiManager_addOutput | H | Fills an output channel's send functions by port mask: DIN +0x14 raw 0x100068e1 / +0x20 msg 0x10006885; USB +0x18 0x2810fe85 / +0x24 0x2810fda1; Variax +0x1c 0x10009069 ... |
| `0x28110668` | midi_setRxEnabled | H | Writes 0x28110744 (MIDI input dispatch on/off). The editor's exclusive session pseudo-command 0xFF passes 0 and 0xFE passes 1, so MIDI input is ignored while a session ... |
| `0x28110680` | midiManager_init | H | Hooks the three ports: DIN (midiDin_100069a4 rx cb 0x28110104), USB (0x2810ff38 rx cb 0x2811007c), Variax VDI (variax_100094a4 rx cb 0x28110188); port-enabled bytes ... |
| `0x28110ce0` | midiChannel_sendMsg | H | Send a message struct on all ports of a channel; reads setting 11 (MIDI Over USB) and returns early unless its record type byte is 1; the USB port also needs the value ... |
| `0x28110eb4` | midiCh_init | H | (chan, route, handler) sets route mask, clears owner; 0x28110508 (mgr, chan) attaches it and fills the send fns |
| `0x28111040` | midiChannel_sendRaw | H | Send raw bytes (sysex) on the channel's ports |
| `0x28111190` | midiChannel_send | H | Checks the channel is registered, then 0x28110ce0 |
| `0x281111ac` | midiCh_sendCC | H | (chan, ch, cc, val) builds type-3 message and sends; 0x281111ec (chan, ch, prog) sends Program Change; 0x28111228 (chan, code) MMC (switch not read: M) |
| `0x28118c88` | dspflow_setInputSource | H | (.., path, source<=16) sets an input block source; drives variax mode commands; source 1 Multi, 4 Variax, 5 Variax Magnetics, 13 S/PDIF |
| `0x28126180` | tuner_onValue | H | tuner subscription callback; uses its own mutex (param), not the model lock |
| `0x281266ec` | tuner_init | H | Tuner object (0x218 B, at HelixCore core+0x42e0, global 0x282c69b4): finds DSP child 0xfe3, subscribes its output with cb 0x28126180, looks up params ... |
| `0x2813a0c8` | core_getSplitBypass | H | (preset, path, &out) -> split element bypass via core+0x10ac (true = active) |
| `0x2813a134` | core_setSplitBypass | H | (preset, path, on) -> appDsp_setBlockBypass on the path's split element |
| `0x2813aefc` | helixCore_getTempo | H | (core, out5) copies the effective tempo {u8 3, f32 BPM} under the core lock |
| `0x2813afbc` | helixCore_tunerEnable | H | (preset, on, cb): core lock; 0x2813de54 stores cb at core+0x44f8 and sets the tuner-on param via 0x281263a8; then 0x2813bb9c |
| `0x2813b134` | helixCore_tunerSetOffsetsOn | H | -> 0x28126454 sets +0xc4/+0xc8 |
| `0x2813b1bc` | helixCore_tunerSetStringOffset | H | (preset, string 0..5, cents) -> 0x28126474 |
| `0x2813bbd8` | helixCore_postMeterChange | H | Builds a 0xa4-byte change record (type 0x280c, kind, output id, level, present flag = level > -1) and calls core listener core+0x42cc |
| `0x2813c784` | helixCore_tempoPtr | H | core+0x1268 u8 source (1=Global): returns core+0x1269 Global BPM else core+0x126e Preset BPM (each {u8 tag 3, f32}); written by 0x2813c5e0 for ids 14/15/16 |
| `0x2814bd60` | meter_onValue | H | I/O level meter callback, called inside the DSP receive task (1000cc74 -> 1000fcd4); takes dsp_model_lock whenever the level moved |
| `0x2814c1a8` | meter_enableAt | H | (preset, position, on): input positions use records core+0x44fc+i*0xb0 (on flag +8, sub +0x4c), output positions core+0x47bc+i*0xb0 (on +8, stereo +9, subs +0x4c/+0x98) ... |
| `0x2814ce3c` | meter_enablePath | H | (core, path, on): toggles the meters of the path's input/output positions (table 0x2814e854: {0,9,10,19},{20,29,30,39}) and of split/merge per topology 0x28146fc4 |
| `0x2814da30` | meter_disableAll | H | Unsubscribes every I/O meter; wrapper 0x2814e028 takes the core lock; called by preset load 0x28104484 and the tuner |
| `0x281506ac` | globalEQ_getOn | H | reads Global EQ on/off (store +0x244) under settings mutex into a byte |
| `0x281506d4` | globalEQ_setOn | H | sets Global EQ on/off: DSP param 0x107b on root slot 1, marks dirty 0x284e80a4, posts change id 0xcb via 0x2813b360 |
| `0x28150914` | setting_setById | H | (ctx=*(0x282c69b0), id<0x17e, &{u8 tag, u32}, source) -> setting_set 0x2814f448; ids 15/16 need tag 3 (float) and go to both DSPs (sub 0x84) only while mode flag ... |
| `0x28150b44` | globalEQ_resetAll | H | writes the stored default of every ID 0xbe..0xca through setting_set |
| `0x28151070` | globalEQ_initFromDsp | H | finds the two Global EQ blocks (models 0x1069/0x106a), fills each record's param info and reads current values from DSP |
| `0x281517cc` | globalEQ_dspParamIds | H | u32\[14\] DSP parameter ids for 0xbe..0xcb: 0x1d,0x24,0x27,0x2b,0x2e,0x30,0x33,0x36,0x38,0x3b,0x40,0x44, then 0x107c (Apply EQ), 0x107b (on/off) on root slot 1 |
| `0x28174a38` | g_stripRecords[13] | H | 13 scribble-strip records of 0x4a B (0..11 = FS1..FS12, 12 = EXP indicator): +2 u16 changed-field bits (2 title, 4/8 line 0/1, 0x10/0x20 slot 0/1, 0x40 blank, 0x80 ... |
| `0x281751c0` | g_ledRingRecords[12] | H | 12 LED-ring records of 0xc B (FS1..FS12): +0 index (filled on send), +1 mode code (1 off, 2 lit, 6, 10), +4 u32 value (blink/level, e.g. 0x14d, 500), +8 R, +9 G, +0xa B ... |
| `0x28175a10` | g_pedalPlugCount[3] | H | Ticks with raw<1000 per jack pedal; >29 (~300 ms) marks connected; raw>=1000 resets cal and count |
| `0x28175a14` | g_pedalCal[3] | H | Per pedal 0x14 B: +0 min raw, +4 max raw (seeded 450/750 onboard, 950/200 jacks), +8 last posted value, +0xc deadband 0.01, +0x10 curve (1 = squared, never set), +0x11 ... |
| `0x28175a50` | g_pedalAvg[3] | H | Per pedal 0x14 B: u32\[4\] last raw samples, +0x10 count, +0x11 ring index |
| `0x28180398` | g_commandCenter | H | Command Center model (getter 0x280928bc): +0 preset-event handler 0x280a257d, +4 tick listener (0x280a10e0 ext-amp pulse timers +0x20/+0x24), +0x38 MIDI out channel ... |
| `0x28180750` | g_controllersModel | H | Controller-assignment model (getter 0x280928ac): +0 preset-event handler ptr (0x280a9aa9), +4 mutex, +0xc+8*src list head per source (20), +0xac+8*src 2nd list ... |
| `0x2818089c` | ctrl_entry[64] layout | H | Entry = model+0x14c+0x48*i: +0 list link, +8 2nd link, +0x10 u8 source id, +0x14 u32 MIDI CC#, +0x18/+0x20 typed min/max {u8 type 1 bool/2 int/3 float/8,9 int, +4 ... |
| `0x281855bc` | g_fsStompModel | H | fsStompModel object (0x1880 B, ends 0x28186e3c), returned by app_280928d4: +0 notify handler ptr (0x280bfe2d), +4 mutex, +0xc/+0x10 pending-assign callback/ctx, +0x14 ... |
| `0x281855dc` | fsStomp_switchSlot[13] | H | per-switch slot 0x20 B (fs 0..11 = FS1..FS12, 12 = EXP toe switch): +0 list head/sentinel (8 B), +8 u8 momentary flag, +9 u8 custom-label flag, +0xa char label\[17\] (16 ... |
| `0x2818577c` | fsStomp_assignNode[13][8] | H | assignment node 0x38 B: +0 next, +4 prev, +8 slot j (8 = free), +9 type (0 none, 1 block bypass, 2 controller/param, 3 Command Center item, 4 type-4 with u16 at +0x10 ... |
| `0x28188dac` | g_joystickTurnedHeld | H | set by app_onEncoder 0x2808ffbc when the joystick turns while held; blocks the browser open on release |
| `0x2818a2e4` | g_modelBrowserNode | H | correction: node pointer of nav view 1 = model browser (ui.md had setlist); \[0x2818c100\] = setlist (nav 4), \[0x28180670\] = Command Center (nav 2), \[0x281887f8\] = ... |
| `0x2818c104` | g_sfModel | H | signal-flow model (0x118 B): +0 change callback, +4 tick listener, +0x20 reselect countdown, +0x21/+0x23 split/merge column per path, +0x25 row B in use, +0x2b split ... |
| `0x2818dbdc` | g_snapshotModel | H | snapshot model object, 0x1a48 B, returned by app_280928c4; +0 listener fn 0x280d9fa5, +4 mutex, +0xc 8 snapshot records of 0x2d4, +0x16ac u8\[40\] per-position 'bypass ... |
| `0x2818dbe8` | snapshotRecord[8] | H | record n at 0x2818dbe8+n*0x2d4 (model+0xc): +0 u8\[40\] block on/off per position, +0x28 u8\[40\] backup, +0x50 64x7 param entries {ctlIdx(0x40 free), tag, u32 value, u8 ... |
| `0x2818f2b2` | g_currentSnapshot | H | current snapshot index u8 0..7 (model+0x16d7); read by snapshot_getCurrent, MIDI CC69, FS up/down, editor cmd 0x17; written only by select/swap/parse |
| `0x28196dd4` | variax_inChannel | H | MIDI input channel, port mask 6; +0x1c USB rx 0x2809d885, +0x28 Variax rx 0x2809d359, +0x34 status 0x2809d82d |
| `0x28196e0c` | variax_outChannel | H | MIDI output channel, port mask 4 (Variax VDI) |
| `0x28196e48` | variax_usbMirrorChannel | H | MIDI output channel, port mask 2 (USB) for the Workbench bridge |
| `0x28196e84` | g_variax | H | Variax state: +0 connected, +1 name, +0x14 model name, +0x27 list, +0x40 device info, +0x60 identity (+0x65 model u16, +0x67 version) |
| `0x281b8780` | midiIO_keyRing | H | 32 x 2-byte {key code, CC value} ring filled by 0x280c7d98 (CCs 49-59, 71) and drained by 0x280c7a98; indices 0x281b87c0 (read), 0x281b87c1 (write) |
| `0x281b8840` | midiIO_pending | H | Pending-action block: +0 looper cmd, +0x0c bank (CC32) with +0x0d valid flag, +0x0e CC81 value, +0x0f looper pending, +0x10 CC81 pending, +0x11 PC pending, +0x12 ... |
| `0x281b9f44` | g_tapState | H | tap state: 0x281b9f70 last tap us, 0x281b9f44 count, 0x281b9f48 u32\[8\] intervals, 0x281b9b42 armed, 0x281b9b43 ring full, 0x281b9b40 LED ring flashing |
| `0x281f1f58` | g_selection | H | +0xd8 u32 selected block position, +0xdc u8 row flag (pos 10 row 0 = split icon, pos 19 row 0 = merge icon); under dsp_model_lock |
| `0x282c69b4` | tuner_obj | H | Pointer to the tuner object: +0x14 note (0x80 none), +0x18 deviation in 0.1 cent, +0x20/0x48/0x70/0x98 DSP param ids, +0xc8 offsets on, +0xf0 + 0x28*s string offset (s ... |
| `0x284e6990` | g_globalEQ_store | H | Global EQ settings store: 14 records x 0x2c B for IDs 0xbe..0xcb (+0 DSP param id, +4 type, +8 value, +0x1c DSP param handle, +0x18/+0x28 default type/value) |
| `0x284e9620` | g_globalEQ_blk0 | H | pointer to DSP root-slot-1 child with model 0x1069 (Global EQ instance 1) |
| `0x284e9624` | g_globalEQ_blk1 | H | pointer to DSP root-slot-1 child with model 0x106a (Global EQ instance 2); band writes go to both |
