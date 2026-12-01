# Address index: UI (incl. the Global Settings screen)

Every **high-confidence** address found for this part of firmware 3.80.0 ([ui.md](../ui.md) explain it). An index from the mapping and verification passes of 2026-12-01, **not re-checked entry by entry**: use it to find things, and verify an entry before you build on it. Names are ours (see the [index](../README.md)).

| Address | Name | | What |
|---|---|---|---|
| `0x100057d4` | gpdma_buildCopyList | H | (list, maxBytes, dst, src, bytes): LPC43xx LLI chain, 0xfff words per descriptor, 32-bit, src+dst increment, IRQ on last |
| `0x10005864` | gpdma_startCopy | H | (list): programs ch7 from the first descriptor (the render task's post-flip copy) |
| `0x100058d4` | gpdma_buildFillList | H | (list, maxBytes, dst, bytes): same with fixed source 0x10081b84 (no src increment) |
| `0x10005958` | gpdma_startFill | H | (list, value): stores value at 0x10081b84, programs ch7 (0x400021e0) from the first descriptor, config 0xc001; polls only if ch7 has no callback |
| `0x280804a0` | bon_onClass5 | H | BON factory-test class 5 listener (only class-5 listener found); reports over MIDI |
| `0x28083660` | g_gsCategoryNames | H | 6 x char\[0x12\] |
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
| `0x2808a52a` | uiDisplay_setStripLine_nocheck | H | (see the note) |
| `0x2808a854` | view_setState | H | (node, bit, on): view pool 0x28175308..+0x600; calls node->handler(bit,on,data) |
| `0x2808a8b4` | layer_setState | H | (node, bit, on): layer pool 0x281737d0..+0x210 |
| `0x2808a914` | overlay_setState | H | (see the note) |
| `0x2808a974` | view_register | H | (paint, handler, data) -> node 0x18 B appended to list 0x28175908 |
| `0x2808a9d0` | layer_register | H | (paint, handler, data) -> list 0x281739e0 |
| `0x2808aa2c` | overlay_register | H | (handler, data) -> 0x14-byte node {state, handler, data, prev, next} appended to list 0x281737a0; pool gives 15 nodes |
| `0x2808aa94` | uiDisplay_init | H | LCD 800x480 init, buffers, node pools, creates strip task and render task (prio 0x14) |
| `0x2808ad58` | ui_categoryLedColour | H | (category, on) -> pointer to 3-byte R,G,B LED colour in table 0x2808ae40..0x2808ae8f (4 light orange, 5/6 yellow, 7 blue, 8 green, 9 dark orange, 10-13 violet ... |
| `0x2808ae90` | font_glyphExists | H | (see the note) |
| `0x2808aec0` | font_glyphImage | H | (byte, font) -> Entry 9 item index |
| `0x2808aedc` | font_glyphSize | H | (&{w,h}, byte, font) |
| `0x2808af00` | font_tracking | H | (font) -> extra px after each glyph (2,2,6,2,5) |
| `0x2808af14` | gfx_imageOpen | H | thunk of 0x2808b5a4: (index, &stream, &size) |
| `0x2808af3c` | gfx_imageInfo | H | Record of index; if type (+0x10) is 0: item = +0x24, w = +0x14, h = +0x18 |
| `0x2808afc0` | graphics_init | H | boot: opens Entry 8 (sector 0x130e9) and Entry 9 (0x1327c, two streams), looks up the 5 font names, copies each font's tracking + min(0x80, record word 10) glyph entries ... |
| `0x2808b16c` | gfxMeta_findByName | H | name -> record index; reads name pairs {offset, length} 32 at a time, length must be < 0x60 |
| `0x2808b28c` | gfxMeta_open | H | reads Entry 8's 0x24-byte header (magic 0x5b21255e): name table, name count, record offset, record count, font-table offset |
| `0x2808b31c` | gfxMeta_lookupName | H | Argument check, then gfxMeta_findByName; only caller graphics_init (fonts) |
| `0x2808b334` | gfxMeta_readRecord | H | (index, out) reads the 48-byte record at records + 0x30*index (index < record count) |
| `0x2808b3b4` | gfxMeta_readFontTable | H | (record, dst, max): requires record word 4 == 1; reads min(max, word 10) x 12 bytes from Entry 8 offset word 11 |
| `0x2808b498` | gfxRes_open | H | Entry 9 header (magic 0x2a5f3b5e): item count, item table, data offset; two stream objects |
| `0x2808b528` | gfxRes_seek | H | seeks the pixel stream under the store mutex (+0x1c) and releases it before the caller reads |
| `0x2808b5a4` | gfxRes_openItem | H | (index, &stream, &len): index < header count, reads {len, off} at table + 8*index, seeks the pixel stream to off |
| `0x2808b668` | ui_postEvent | H | synchronous dispatch to listeners of event class; drops classes 1,2,6 while \[0x28177adc\] |
| `0x2808b6c0` | ui_scanDetectInputs | H | Every 10 ms tick (gated by byte 0x28175ad8 set by 0x2808c2b0): reads 4 GPIO inputs (GPIO0\[10\], GPIO1\[8\], GPIO7\[4\], GPIO6\[28\]); on a change posts {class 5, code ... |
| `0x2808b788` | ui_panelCommTask | H | uiEvent.c task prio 0x41: reads uiComm 0x10002754, posts type-1 messages as events |
| `0x2808b7e0` | ui_scanFootswitches | H | 13 switches, posts class 1 codes 0x20+k (1 press,2 rel,3 rel-before-hold,5 hold) |
| `0x2808b8c0` | ui_scanTask | H | 10 ms task (no Ghidra function): volume pot (class 4, deadband 0.01) and the 3 pedals inline (same math as 0x2808bdc8); onboard pedal posts code 1 when toe state = 2 ... |
| `0x2808bca0` | ui_keyEvent | H | (code, down): press/hold/release state machine, posts class 1 |
| `0x2808bdc8` | ui_readPedal | H | (pedal 0..2, float*) raw 10-bit ADC; before boot-ready raw/1023; after: 4-sample average, running min/max auto-range, v=(clamp(raw,1.1*min,0.95*max)-lo)/(hi-lo); invert ... |
| `0x2808c05c` | ui_setOutput | H | (id, v): id 0x2d.. -> GPIO output (id-0x2d) via table 0x10006570/74; 0x39 -> 3 bits on outputs 12..14; 0x3a -> GPIO5\[15\] (inverted) |
| `0x2808c0a4` | ui_setPanelButtonLed | H | (keyCode, on): non-footswitch button LEDs (codes 0-5, 8, 0x1f TAP) mapped to LED ids for 0x10006558; not used for the footswitch rings |
| `0x2808c1a4` | ui_addListener | H | (listener): name "unknown", list 0x281759d0 + 8*class |
| `0x2808c1e4` | ui_addListenerNamed | H | (listener, name) |
| `0x2808c248` | ui_removeListener | H |  |
| `0x2808c268` | ui_lockListeners | H | mutex 0x28175a08 |
| `0x2808c274` | ui_unlockListeners | H |  |
| `0x2808c2b0` | ui_initDetectInputs | H | resolves the 4 DSP param ids of 0x2808c4a0 (dspSlot_findParam), sets gate 0x28175ad8, first scan |
| `0x2808c32c` | uiEvent_init | H | creates scan task (0x2808b8c0, prio 0x3b) and comm task (0x2808b788, prio 0x41) |
| `0x2808c4d0` | gfx_measureText | H | (&wh, str, len, font) -> lines: min(strlen,len) bytes; width = sum(w + tracking) - tracking over present glyphs, widest line; height = sum of tallest glyph per line ... |
| `0x2808c598` | gfx_measureTextSpread | H | (&wh, str, spread, font, anchor): w = spread + first and/or last glyph width by anchor, h = tallest glyph |
| `0x2808c6c8` | gfx_drawGlyph | H | one-byte path of gfx_drawText: anchors the glyph itself, opaque or keyed blit |
| `0x2808c760` | gfx_drawText | H | (fb, str, maxLen, x, y, font, rgb24, anchor, keyed) -> width; maxLen only picks 0/1/more (2+ draws to the NUL); missing glyph advances by tracking only; \r\n or blank ... |
| `0x2808c92c` | gfx_drawTextSpread | H | glyph i at x - dx(spread) + (int)(i*spread/(n-1) + 0.5), each glyph anchored again by its own size; always opaque |
| `0x2808cab4` | gfx_anchorOffset | H | anchor 0..8: dx 0 / w/2 (1,4,7) / w (2,5,8); dy 0 / h/2 (3,4,5) / h (6,7,8) |
| `0x2808cb10` | gfx_copyRect | H | (fb, srcFb, x, y, w, h, anchor) |
| `0x2808cbec` | blit | H | Copies w x 2 bytes per row, h rows, from the stream into the 800-px RGB555 frame; edge clipping shortens rows without skipping source pixels |
| `0x2808cccc` | blit_masked | H | opaque blit: reads each clipped row straight into the frame, then ANDs with the RGB555 colour unless colour == 0xffffff; rows read sequentially, so left/right/top ... |
| `0x2808ce7c` | gfx_blitImageKeyed | H | keyed blit: row into scratch 0x28177ae4, writes non-zero pixels (ANDed with the colour unless 0xffffff); same sequential-read clipping |
| `0x2808cfd8` | gfx_fillRect | H | (fb, x, y, w, h, rgb24, anchor) |
| `0x2808d170` | gfx_clearRect | H | (fb, x, y, w, h, anchor) black |
| `0x2808d1a0` | slider_updateDirty | H | recompute the dirty rectangle (bar + thumb, anchor) from x,y,w,h,thumb size |
| `0x2808d2b4` | slider_paint | H | (fb, _, s): unipolar: +0xc colour left of thumb, thumb +0x1c, +0x10 colour right; bipolar (+9): +0x10 colour between centre and thumb, +0xc outside |
| `0x2808d8f8` | slider_setValue | H | (s, float 0..1 passed in r1) -> thumb x = x - anchor + value*(w - thumbW) |
| `0x2808d9b8` | slider_setMarkersVisible | H | +0x3c |
| `0x2808db28` | slider_setPos | H | (s, x, y) |
| `0x2808db84` | slider_setBipolar | H | +9: fill from centre |
| `0x2808dbec` | slider_setSize | H | (s, w, h) |
| `0x2808dc4c` | slider_setColors | H | +0xc and +0x10 |
| `0x2808dc90` | slider_setFillColor | H | +0xc |
| `0x2808dcc0` | slider_setTrackColor | H | +0x10 |
| `0x2808dcf0` | slider_setThumbSize | H | +0x20/+0x24 |
| `0x2808dd50` | slider_setThumbColor | H | +0x1c |
| `0x2808dd80` | slider_setAnchor | H | +8 |
| `0x2808ddb8` | slider_setVisible | H | (s, v) +0x3d; hiding also clears markers +0x3c |
| `0x2808ddf8` | slider_init | H | (s 0x5c, dirty 0x28): zero, visible=1 |
| `0x2808de24` | label_invalidate | H |  |
| `0x2808de50` | label_erase | H | (fb, _, label) |
| `0x2808de84` | label_paint | H | draws when node\[+0x24\]==1 and visible: gfx_drawText keyed 0 (or spread variant when s16 +0x28 != 0), then records the drawn box in the node (+0x10 w, h, x, y) |
| `0x2808df40` | label_setText | H | with an own buffer copies at most size-1 chars, then re-measures and marks dirty |
| `0x2808e008` | label_setPos | H |  |
| `0x2808e080` | label_setColor | H | rgb24 |
| `0x2808e0b0` | label_setFont | H | font 0..4 |
| `0x2808e140` | label_setAnchor | H | u8 anchor at +0x20, dirty |
| `0x2808e198` | label_setBuffer | H | (label, buf, size): +0x24 buffer, +4 size |
| `0x2808e1b0` | label_setVisible | H |  |
| `0x2808e200` | label_init | H | (label 0x30, dirty 0x28) |
| `0x2808e22c` | textList_eraseAll | H |  |
| `0x2808e27c` | textList_paintAll | H |  |
| `0x2808e2cc` | textList_invalidateAll | H |  |
| `0x2808e314` | textList_setAllVisible | H |  |
| `0x2808e360` | textList_setItemVisible | H |  |
| `0x2808e390` | textList_setItemText | H |  |
| `0x2808e3c4` | textList_setItemColor | H |  |
| `0x2808e3f4` | textList_select | H | restores the old row's normal font (+0x18), gives the new row the selected font (+0x19) |
| `0x2808e43c` | textList_init | H | list {count, selected, x, y, row step, anchor, u8 font, u8 selected font, colour, labels*, nodes*, buffers**, buffer size}: one label per row |
| `0x2808e4c4` | image_invalidate | H |  |
| `0x2808e4e0` | image_erase | H | (fb, _, img) |
| `0x2808e56c` | image_widget_paint | H | image_lookup(widget +4) then blit (tint -1) or blit_masked; w/h from the widget, item length unused |
| `0x2808e604` | image_setImage | H | Picture widget: resolves record -> widget +4 = item (+0x24), +0x14/+0x18 = w/h; marks dirty |
| `0x2808e678` | image_setPos | H |  |
| `0x2808e6f4` | image_setAnchor | H |  |
| `0x2808e744` | image_setVisible | H |  |
| `0x2808e768` | image_getPos | H |  |
| `0x2808e778` | image_getSize | H |  |
| `0x2808e788` | image_isVisible | H |  |
| `0x2808e78c` | image_init | H | (img 0x24, dirty 0x28) |
| `0x2808e7bc` | imageList_eraseAll | H |  |
| `0x2808e810` | imageList_paintAll | H |  |
| `0x2808e864` | imageList_invalidateAll | H |  |
| `0x2808e8ac` | imageList_setItemImage | H |  |
| `0x2808e8c8` | imageList_setAllVisible | H |  |
| `0x2808e910` | imageList_setItemVisible | H |  |
| `0x2808e940` | imageList_select | H |  |
| `0x2808e988` | imageList_init | H |  |
| `0x2808e9ec` | rect_invalidate | H |  |
| `0x2808ea08` | rect_erase | H |  |
| `0x2808ea38` | rect_paint | H |  |
| `0x2808ea84` | rect_setColor | H |  |
| `0x2808eab4` | rect_setPos | H |  |
| `0x2808eb24` | rect_setSize | H |  |
| `0x2808eb98` | rect_setAnchor | H |  |
| `0x2808ebe8` | rect_setVisible | H |  |
| `0x2808ec30` | rect_init | H | (rect 0x1c, dirty) |
| `0x2808ec58` | dirty_setRect | H | (dirty, x, y, w, h, anchor, visible, merge) |
| `0x2808edc8` | dirty_clear | H |  |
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
| `0x280900d8` | app_onPedal | H | Class 6 listener: pedal code 0..2 -> src code+1; learn armed -> ctrl_learnFire(model,src,4); else ctrl_apply(model,src,0,value); then pedal-position popup on perform ... |
| `0x28092934` | app_isOverlay | H | (n 0..2) current overlay \[0x28185238\] == overlay node n (\[0x281855b8\], \[0x28185430\], \[0x28185498\]) |
| `0x28092998` | app_reshowView | H | mask bit 0 |
| `0x280929f8` | app_reshowLayer | H | mask bit 1 |
| `0x28092b04` | app_requestReset | H | ORs 0x100000 into nav mask 0x2818f830 and queues the nav work item |
| `0x28092b54` | app_requestView | H | (viewIdx 0..7) |
| `0x28092bac` | app_requestLayer | H | (layerIdx 1..12) |
| `0x28092c04` | app_requestOverlay | H | (overlayIdx 0..3) |
| `0x280931fc` | app_taskSetup | H | creates the app task, ir_init 0x2809c1a8, modelListModel_init 0x28126dd4, globals_init, variax init |
| `0x280941c0` | globalSettings_valueText | H | FINDINGS: (id, value, out, size) |
| `0x2809b790` | ir_setSlotHeader | H | (slot, hdr): copies 0x6c B into RAM table, rescans presence |
| `0x2809b824` | ir_clearAll | H | DSP msg 0xf1 per slot, reformat store |
| `0x2809b8dc` | ir_slotUsed | H | (slot0) -> file present |
| `0x2809b918` | ir_lengthForClass | H | (class) -> 0x200/0x400/0x800 |
| `0x2809b92c` | ir_slotName | H | (slot0, &ptr) -> 0x2818f8c8 + slot0*0x70 |
| `0x2809b958` | ir_copySlotHeader | H | (slot0, out 0x6c) |
| `0x2809b98c` | ir_renameSlot | H | (slot0, name) writes file, posts edit event 0x801 |
| `0x2809ba84` | ir_slotIdString | H | (slot1) -> record+0x49 (0 -> default) |
| `0x2809baa0` | ir_findSlotById | H | (idString) -> slot1 or -1 |
| `0x2809bb74` | ir_deleteSlot | H | (slot0) |
| `0x2809bc5c` | ir_readSlotData | H | (slot0, hdr, samples) |
| `0x2809bdb0` | ir_readSlotHeaderFile | H |  |
| `0x2809be54` | ir_sendSlotToDsps | H | DSP msg 0xf0 to both DSPs |
| `0x2809bf18` | irStore_write | H | emulated import: copy 1 first (seq 1), MD5 correct; wrong checksum -> raise -3, nothing written, returns 0 |
| `0x2809c0d0` | ir_loadAll | H | boot: fills RAM table 0x2818f8c0 (128 x 0x70) |
| `0x2809c1a8` | ir_init | H | emulated on a fake eMMC: rjfs_init + boot loop; every occupied IR file is rewritten each boot (seq +1, other copy) and sent to both DSPs |
| `0x2809c250` | ir_reformat | H | ir_clearAll, restore from the msgpack store, ir_boot_load_all |
| `0x280ab060` | editInsp_knobTurned | H | (view, knob, delta, accel) -> 0x2814b134 for block params |
| `0x280ae688` | editInsp_onTick | H | class 3 listener: timeouts at data+0x9c/+0xa0 |
| `0x280ae6d8` | editInsp_onKnob | H | class 2 listener (codes 0..5 params, 7 joystick encoder) |
| `0x280afcd0` | editInsp_pageLeft | H | release of key 6 in the inspector: page +0x62 - 1 (or other block at page 0); with 7 held: chord |
| `0x280afde4` | editInsp_pageRight | H | release of key 7: page + 1 while < pageCount-1 (+0x63) |
| `0x280b1740` | editInsp_layerHandler | H | layer 1 handler (data 0x28185254) |
| `0x280c235c` | globalEQInsp_onEncoder | H | knob turn (mode 0, knob<=6) -> 0x280c236e: setting_step on the page's ID and write via 0x28150914 source 1 |
| `0x280c2cd8` | globalSettings_slotToId | H | (insp, slot) -> setting ID from page tables |
| `0x280c2da4` | globalSettings_paintSlot | H | FINDINGS |
| `0x280c3838` | gsInsp_onKey | H | GS inspector class 1: press+release 6/7 page left/right (bounded by g_gsPageCounts), 5 toggles mode +0x44 (factory-reset page) |
| `0x280c3d24` | globalSettings_pageLayerHandler | H | layer 4 (data 0x281887fc) |
| `0x280c3e74` | g_gsPageCounts | H | u32\[6\] {4,2,2,1,1,1}: the GS inspector key listener stops page-right there (via literal 0x280c3b00) |
| `0x280c3e8c` | g_gsPrefsTable | H | Preferences IDs (2 pages) |
| `0x280c3ea4` | g_gsInspectorIcons | H | u32\[6\] {381,477,447,427,418,397}: inspector header icons (paint 0x280c2ee8, 0x280c312c); grid icons come from 0x280c4258's own tables |
| `0x280c40b0` | globalSettings_menuPaint | H | view 3 paint |
| `0x280c4130` | globalSettings_menuHandler | H | view 3 handler (data 0x2818884c) |
| `0x280c4258` | globalSettings_menuInit | H | 6 categories, firmware version label |
| `0x280c8dec` | modelListView_drawSplitTypes | H | mode 3: 4 rows "Split Y / Split A/B / Split Crossover / Split Dynamic" |
| `0x280c8edc` | modelListView_drawInputSources | H | (see the note) |
| `0x280c8fd0` | modelListView_drawOutputs | H | mode 5: 13 output destinations (None, Multi, Path 2A, 2B, 2A+B, 1/4", XLR, Send 1/2, 3/4, Digital, USB 1/2, 3/4, 5/6) from 0x28084f94 |
| `0x280c921c` | modelListView_syncFromBlock | H | reads block desc, sets cat/sub/idx/scroll |
| `0x280c9374` | modelListView_updateCatArrows | H | category column arrows (+0xe4 up if scroll>0, +0x108 down unless scroll 11, or 10 when a DSP has +0xa9c set); hidden in modes 3..5 |
| `0x280c9420` | modelListView_updateModelArrows | H | model column arrows (+0x174, +0x198) in mode 2 from scroll +0x49 and item count |
| `0x280c9490` | modelListView_drawCategories | H |  |
| `0x280c9658` | modelListView_drawSubcategories | H |  |
| `0x280c9798` | modelListView_drawModels | H | 8 rows: name 0x2814786c, white/grey by 0x28147b34 |
| `0x280c992c` | modelListView_drawFavorites | H |  |
| `0x280c9acc` | modelListView_layout | H | per-mode column visibility + redraw |
| `0x280c9d78` | modelListView_onCoreNotify | H | core notification: kind 7 -> input index (mode 4), kind 8 -> output index (mode 5), kind 5/sub 0xb -> split type (mode 3, pid 0x101/0x100/0x102/0x233 -> 0..3), 5/0xa ... |
| `0x280ca004` | modelListView_enterMode | H | (view, mode 0..7) |
| `0x280ca710` | modelListView_stepCategory | H | (view, dir) |
| `0x280ca8f8` | modelListView_stepSubcategory | H | (view, dir) |
| `0x280caa00` | modelListView_stepModel | H | (view, dir): next available item, assigns it via 0x28148a84 |
| `0x280cace8` | modelListView_stepFavorite | H |  |
| `0x280cae70` | modelListView_stepSplitType | H | mode 3 step: index +0x54 0..3 -> split pid {0x101 Y, 0x100 A/B, 0x102 Crossover, 0x233 Dynamic} via 0x28139f94 |
| `0x280caf38` | modelListView_stepInputSource | H | mode 4 step over table 0x280cc698 (0..16), skips unavailable (0x28148fd4), sets via 0x28139ac0 |
| `0x280cb054` | modelListView_stepOutput | H | mode 5 step over table 0x280cc6ac (0..12); Path 2A/2B/2A+B need 0x28091eac()==0 (or 0x280d1ac4); others via 0x28147b58; sets via 0x28139c4c |
| `0x280cb230` | modelListView_onKey | H | class 1: 8/9 up/down, 10/11 left/right, 19 press, 3 Amp |
| `0x280cb748` | modelListView_onKnob | H | class 2 code 7 (joystick encoder) |
| `0x280cb81c` | modelListView_setFavoriteIndex | H |  |
| `0x280cb84c` | modelListView_paint | H | view 6 paint |
| `0x280cba0c` | modelListView_handler | H | view 6 show/hide handler |
| `0x280cc1bc` | modelListView_init | H | (data = 0x28188eb8, literal 0x280936dc): zero 0x142c bytes, build rects/images/lists, register core-notify 0x280c9d78 |
| `0x280ce02c` | paramPanel_setupWidgets | H | 6 value bars at x 0x41+0x86k, y 0x1a9, 118x4, colours 6b6b6b/4d4d4d/979797 |
| `0x280d5ef4` | homeView_refresh | H | FINDINGS |
| `0x280d6be8` | homeView_paint | H | view 0 (signalFlowView) |
| `0x280d735c` | homeView_handler | H | view 0 |
| `0x280f8250` | ui_blockTypeInfo | H | (type 0..25, out 0x2c) |
| `0x280f827c` | ui_categoryInfo | H | (cat 0..18, out 0x2c): name, colours, icons |
| `0x280f835c` | g_blockTypeInfo | H | 26 x 0x2c |
| `0x280f87d4` | g_categoryInfo | H | 19 x 0x2c |
| `0x281043e8` | core_selectedBlock | H | (&half) -> block id (thunk 0x28105668) |
| `0x28114a1c` | core_ctx | H | ir_title CTX_FN (thunk 0x281474c0) |
| `0x28122a48` | setting_step | H | (ctx, meta, cur{u8 kind,u32 v}, delta, out, layoutB, detent): kind 1 bool (sign of delta), 2 int (+delta, or delta*range/50 if range>0x80, clamp), 3 float (unit-class ... |
| `0x28126bdc` | modelListModel_categoryName | H | table 0x28134030 |
| `0x28126c20` | modelListModel_subcategoryName | H | table 0x281344cc |
| `0x28126c70` | modelListModel_itemPtr | H | (cat, sub, idx, &ptr) |
| `0x28126cac` | modelListModel_itemName | H | copies item+0xe |
| `0x28126d38` | modelListModel_btypeOfUnlisted | H | (nameIndex, &btype): block type for 9 models not in any browser list (table 0x2812e1bc stride 0x44: Vintage Digital x2, Line 6 2204 Mod, Poly Sustain, Glitch Delay x2 ... |
| `0x28126db8` | modelListModel_subcategoryCount | H | table 0x28134480 |
| `0x28126dc4` | modelListModel_itemCount | H | table 0x28134350 |
| `0x281272c0` | modelListModel_findItem | H | model -> (cat, sub, idx) |
| `0x28134030` | g_mlCategoryNames | H | 19 x 26 |
| `0x28134220` | g_mlItemLists | H | ptr\[76\] |
| `0x28134350` | g_mlItemCounts | H | u32\[76\] |
| `0x28134480` | g_mlSubcategoryCounts | H | u32\[19\] |
| `0x281344cc` | g_mlSubcategoryNames | H | 19 x 4 x 26 |
| `0x2813aab8` | core_getParam | H | ir_title PARAM_FN |
| `0x2813ba7c` | core_notifyParamChanged | H | builds notification {ctx, kind 6, sub 0x14, block id, query\[9\], value\[5\]} and calls core callback \[core+0x42b8\] if set |
| `0x2813cbc8` | core_irTableStore | H | (core, desc): stores the 0x5c-byte desc in the core's 4-entry IR table at core+0xa98 (stride 0x5c), same block id or first free (-1); -0x13 when full |
| `0x2813cc14` | core_irDescFillIds | H | (core, desc 0x5c): writes the IR identity strings of slot A (+0xc) to +0x14 and, if count +0x58 >= 2, slot B (+0x10) to +0x35 (0x2809ba84); no DSP traffic |
| `0x2813d05c` | core_getBlockModelInfo | H | 0x50 B: +0xc pid, +0x14 cat, +0x15 sub |
| `0x2813e63c` | dsp_model_lock | H | (preset): preset 0 -> recursive mutex at core+8 (core = *0x284E5758); any other value locks address 8 |
| `0x2813e654` | core_unlock | H | FINDINGS |
| `0x2813e6f4` | core_buildPidItemTable | H | boot: preset id (<0x341) -> browser item pointer table (0x2813e7a8 literal) over all lists; later lists overwrite |
| `0x2814781c` | mlist_itemCount | H | HelixCoreExtensions |
| `0x28147848` | mlist_subCount | H |  |
| `0x2814786c` | mlist_itemName | H |  |
| `0x28147914` | mlist_subName | H |  |
| `0x28147ae4` | mlist_catAvailable | H |  |
| `0x28147b04` | mlist_subAvailable | H |  |
| `0x28147b34` | mlist_itemAvailable | H | item+0x28 |
| `0x28147b58` | mlist_outputAvailable | H | (core, outIdx, &ok): 7 (Send 1/2) ok iff (DSP0/DSP1 +0xab4) & 0x13 == 0; 8 (Send 3/4) iff & 0x2c == 0; others always ok |
| `0x28147b7c` | mlist_itemToModelDesc | H | 0x34 descriptor |
| `0x28148a84` | block_assignModel | H | (ctx, blockId, desc) |
| `0x28148a94` | block_recordToDesc | H |  |
| `0x28148ccc` | block_getDesc | H | (ctx, blockId, desc 0x34) |
| `0x2814ad70` | core_stepParam | H | IR path for category 15; filter hook at 0x2814ae34 |
| `0x2814ae34` | hook_irNamFilterSite | H | bl 0x28122a48 inside core_stepParam (4-byte BL) |
| `0x2814b134` | core_adjustParam | H | (ctx, blockId, query, delta, accel) |
| `0x2814b604` | mlist_updateAvailability | H | writes item+0x28 and 0x284e6660 per block |
| `0x2814babc` | mlist_refreshForBlock | H | lock + 0x2814b604 |
| `0x2814bb30` | mlist_initAvailability | H | boot (app init 0x28093962): all items available, sub bits for non-empty lists, item+0x2c = DSP cost (block_cost_get) |
| `0x28173654` | g_backBufferIndex | H |  |
| `0x281737a0` | g_overlayList | H | head of the overlay node list (overlay_register) |
| `0x281739e0` | g_layerList | H |  |
| `0x281752e8` | g_renderSem | H |  |
| `0x281752f0` | g_redrawLayersReq | H |  |
| `0x28175304` | g_redrawViewsReq | H |  |
| `0x28175308` | g_viewPool | H | pool gives 63 nodes (0x28175310..0x281758f8), layers 21 (0x281737d8..), overlays 15 (0x28173668..) |
| `0x28175908` | g_viewList | H |  |
| `0x281759d0` | g_listenerLists | H | 7 x 8 B list heads |
| `0x28175a08` | g_listenerMutex | H |  |
| `0x28177adc` | g_inputBlocked | H | drops classes 1,2,6 in ui_postEvent |
| `0x28178e6c` | g_guiMutex | H |  |
| `0x28185238` | g_currentOverlayNode | H | current overlay node, compared by app_isOverlay / app_onPedal |
| `0x2818523c` | g_currentLayerNode | H |  |
| `0x28185244` | g_currentViewNode | H |  |
| `0x28188eb8` | g_modelListView | H | view data struct |
| `0x2818a32c` | g_navRequestedOverlay | H |  |
| `0x2818a32e` | g_navRequestedLayer | H |  |
| `0x2818c21c` | g_homeView | H | home view struct 0x19bc B (layout in findings.txt part 1) |
| `0x2818f830` | g_navRequestMask | H |  |
| `0x2818f8b8` | g_irMutex | H | IR table mutex |
| `0x2818f8c0` | g_irTable | H | 128 x 0x70: +0 ch,+1 lenClass,+4 checksum,+8 name\[64\],+0x49 id\[33\],+0x6c present |
| `0x284e6660` | g_mlAvailability | H | u32\[path*19+cat\] subcategory bitmask |
| `0x285a3f50` | g_framebuffer0 | H | second at 0x2865f750 |
| `0x2971b950` | g_fontTables | H | per font id (stride 0x604): tracking word, then 128 x {width, height, Entry 9 item} (item -1 = none); next object at 0x2971d764 |
