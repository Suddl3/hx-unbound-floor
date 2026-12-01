# Address index: UI (incl. the Global Settings screen)

Every **high-confidence** address found for this part of firmware 3.80.0 ([ui.md](../ui.md) is the note). An index from one mapping pass of the main program, **not re-checked entry by entry**: use it to find things, and verify an entry before you build on it. Names are ours (see the [index](../README.md)).

| Address | Name | | What |
|---|---|---|---|
| `0x28083660` | g_gsCategoryNames | H | 6 x char[0x12] |
| `0x28089e60` | uiDisplay_renderTask | H | GUI paint loop: waits sem 0x281752e8, paints first visible layer node (list 0x281739e0) and view node (list 0x28175908) into back buffer, flips |
| `0x2808a010` | uiDisplay_backBufferNoLock | H | returns 0x285a3f50 + 0xbb800*[0x28173654] |
| `0x2808a02c` | uiDisplay_lockBackBuffer | H | takes mutex 0x2817590c, returns back buffer address |
| `0x2808a054` | uiDisplay_unlockBackBuffer | H | gives mutex 0x2817590c |
| `0x2808a060` | ui_requestRedraw | H | (view, layer): ORs [0x28175304]/[0x281752f0], signals render sem |
| `0x2808a0ac` | ui_requestRedrawAll | H | sets both request bytes |
| `0x2808a854` | view_setState | H | (node, bit, on): view pool 0x28175308..+0x600; calls node->handler(bit,on,data) |
| `0x2808a8b4` | layer_setState | H | (node, bit, on): layer pool 0x281737d0..+0x210 |
| `0x2808a974` | view_register | H | (paint, handler, data) -> node 0x18 B appended to list 0x28175908 |
| `0x2808a9d0` | layer_register | H | (paint, handler, data) -> list 0x281739e0 |
| `0x2808aa94` | uiDisplay_init | H | LCD 800x480 init, buffers, node pools, creates strip task and render task (prio 0x14) |
| `0x2808ae90` | font_glyphExists | H | (ch, font) |
| `0x2808aec0` | font_glyphImage | H | (ch, font) -> image index |
| `0x2808aedc` | font_glyphSize | H | (&wh, ch, font) |
| `0x2808af00` | font_tracking | H | (font) -> extra advance |
| `0x2808af14` | gfx_imageOpen | H | thunk of 0x2808b5a4: (index, &stream, &size) |
| `0x2808af3c` | gfx_imageInfo | H | (&handle, &wh, index) via meta record |
| `0x2808afc0` | graphics_init | H | opens eMMC part 8 (0x130e9) and part 9 (0x1327c), loads 5 fonts |
| `0x2808b16c` | gfxMeta_findByName | H | name -> meta index (graphicsMetaManager.c) |
| `0x2808b28c` | gfxMeta_open | H | reads meta header |
| `0x2808b31c` | gfxMeta_lookupName | H | wrapper of 0x2808b16c |
| `0x2808b334` | gfxMeta_readRecord | H | (index, out48) |
| `0x2808b3b4` | gfxMeta_readFontTable | H | reads glyph table of a font record |
| `0x2808b498` | gfxRes_open | H | graphicsResourceManager.c: pixel store header |
| `0x2808b528` | gfxRes_seek | H |  |
| `0x2808b5a4` | gfxRes_openItem | H | (index, &stream, &size) |
| `0x2808b668` | ui_postEvent | H | synchronous dispatch to listeners of event class; drops classes 1,2,6 while [0x28177adc] |
| `0x2808b788` | ui_panelCommTask | H | uiEvent.c task prio 0x41: reads uiComm 0x10002754, posts type-1 messages as events |
| `0x2808b7e0` | ui_scanFootswitches | H | 13 switches, posts class 1 codes 0x20+k (1 press,2 rel,3 rel-before-hold,5 hold) |
| `0x2808b8c0` | ui_scanTask | H | 10 ms: footswitches, jacks, volume pot (class 4), 3 exp pedals (class 6), tick (class 3) |
| `0x2808bca0` | ui_keyEvent | H | (code, down): press/hold/release state machine, posts class 1 |
| `0x2808c034` | ui_isKeyDown | H | (code) bitset 0x28175ad0 |
| `0x2808c1a4` | ui_addListener | H | (listener): name "unknown", list 0x281759d0 + 8*class |
| `0x2808c1e4` | ui_addListenerNamed | H | (listener, name) |
| `0x2808c248` | ui_removeListener | H |  |
| `0x2808c268` | ui_lockListeners | H | mutex 0x28175a08 |
| `0x2808c274` | ui_unlockListeners | H |  |
| `0x2808c32c` | uiEvent_init | H | creates scan task (0x2808b8c0, prio 0x3b) and comm task (0x2808b788, prio 0x41) |
| `0x2808c4d0` | gfx_measureText | H | (&wh, str, len, font) -> lines |
| `0x2808c598` | gfx_measureTextSpread | H | (&wh, str, width, font, anchor) |
| `0x2808c6c8` | gfx_drawGlyph | H | (fb, ch, x, y, font, rgb24, anchor, keyed) |
| `0x2808c760` | gfx_drawText | H | (fb, str, maxLen, x, y, font, rgb24, anchor, keyed) |
| `0x2808c92c` | gfx_drawTextSpread | H | (fb, str, maxLen, x, y, width, font, rgb24, anchor) |
| `0x2808cab4` | gfx_anchorOffset | H | (&dxdy, w, h, anchor 0..8) |
| `0x2808cb10` | gfx_copyRect | H | (fb, srcFb, x, y, w, h, anchor) |
| `0x2808cbec` | gfx_blitImage | H | (fb, stream, x, y, w, h, anchor) |
| `0x2808cccc` | gfx_blitImageTint | H | (fb, stream, x, y, w, h, rgb24, anchor) AND tint |
| `0x2808ce7c` | gfx_blitImageKeyed | H | (fb, stream, x, y, w, h, rgb24, anchor) 0 = transparent |
| `0x2808cfd8` | gfx_fillRect | H | (fb, x, y, w, h, rgb24, anchor) |
| `0x2808d170` | gfx_clearRect | H | (fb, x, y, w, h, anchor) black |
| `0x2808de24` | label_invalidate | H |  |
| `0x2808de50` | label_erase | H | (fb, _, label) |
| `0x2808de84` | label_paint | H | (fb, _, label) |
| `0x2808df40` | label_setText | H | (label, str, maxLen) |
| `0x2808e008` | label_setPos | H |  |
| `0x2808e080` | label_setColor | H | rgb24 |
| `0x2808e0b0` | label_setFont | H | font 0..4 |
| `0x2808e140` | label_setAnchor | H |  |
| `0x2808e198` | label_setBuffer | H | (label, buf, size) |
| `0x2808e1b0` | label_setVisible | H |  |
| `0x2808e200` | label_init | H | (label 0x30, dirty 0x28) |
| `0x2808e22c` | textList_eraseAll | H |  |
| `0x2808e27c` | textList_paintAll | H |  |
| `0x2808e2cc` | textList_invalidateAll | H |  |
| `0x2808e314` | textList_setAllVisible | H |  |
| `0x2808e360` | textList_setItemVisible | H |  |
| `0x2808e390` | textList_setItemText | H |  |
| `0x2808e3c4` | textList_setItemColor | H |  |
| `0x2808e3f4` | textList_select | H | swaps normal/selected font |
| `0x2808e43c` | textList_init | H |  |
| `0x2808e4c4` | image_invalidate | H |  |
| `0x2808e4e0` | image_erase | H | (fb, _, img) |
| `0x2808e56c` | image_paint | H | (fb, _, img) uiImage.c |
| `0x2808e604` | image_setImage | H | (img, index) uiImage.c |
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
| `0x28092998` | app_reshowView | H | mask bit 0 |
| `0x280929f8` | app_reshowLayer | H | mask bit 1 |
| `0x28092b54` | app_requestView | H | (viewIdx 0..7) |
| `0x28092bac` | app_requestLayer | H | (layerIdx 1..12) |
| `0x28092c04` | app_requestOverlay | H | (overlayIdx 0..3) |
| `0x280933bc` | app_init | H | registers 8 views, 12 layers, 3 overlays, app listeners |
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
| `0x2809bf18` | ir_importSlot | H | (slot0, hdr, samples) |
| `0x2809c0d0` | ir_loadAll | H | boot: fills RAM table 0x2818f8c0 (128 x 0x70) |
| `0x2809c1a8` | ir_init | H |  |
| `0x280ab060` | editInsp_knobTurned | H | (view, knob, delta, accel) -> 0x2814b134 for block params |
| `0x280abe2c` | editInsp_buildTitle | H | block title; IR name sites 0x280ac3e6/0x280ac400 (dual), 0x280ac918/0x280ac932 (single) |
| `0x280ae688` | editInsp_onTick | H | class 3 listener: timeouts at data+0x9c/+0xa0 |
| `0x280ae6d8` | editInsp_onKnob | H | class 2 listener (codes 0..5 params, 7 joystick encoder) |
| `0x280b1740` | editInsp_layerHandler | H | layer 1 handler (data 0x28185254) |
| `0x280c235c` | globalSettings_onKnob | H | FINDINGS: steps setting via 0x28122a48 |
| `0x280c2cd8` | globalSettings_slotToId | H | (insp, slot) -> setting ID from page tables |
| `0x280c2da4` | globalSettings_paintSlot | H | FINDINGS |
| `0x280c3d24` | globalSettings_pageLayerHandler | H | layer 4 (data 0x281887fc) |
| `0x280c3e8c` | g_gsPrefsTable | H | Preferences IDs (2 pages) |
| `0x280c40b0` | globalSettings_menuPaint | H | view 3 paint |
| `0x280c4130` | globalSettings_menuHandler | H | view 3 handler (data 0x2818884c) |
| `0x280c4258` | globalSettings_menuInit | H | 6 categories, firmware version label |
| `0x280c921c` | modelListView_syncFromBlock | H | reads block desc, sets cat/sub/idx/scroll |
| `0x280c9490` | modelListView_drawCategories | H |  |
| `0x280c9658` | modelListView_drawSubcategories | H |  |
| `0x280c9798` | modelListView_drawModels | H | 8 rows: name 0x2814786c, white/grey by 0x28147b34 |
| `0x280c992c` | modelListView_drawFavorites | H |  |
| `0x280c9acc` | modelListView_layout | H | per-mode column visibility + redraw |
| `0x280ca004` | modelListView_enterMode | H | (view, mode 0..7) |
| `0x280ca710` | modelListView_stepCategory | H | (view, dir) |
| `0x280ca8f8` | modelListView_stepSubcategory | H | (view, dir) |
| `0x280caa00` | modelListView_stepModel | H | (view, dir): next available item, assigns it via 0x28148a84 |
| `0x280cace8` | modelListView_stepFavorite | H |  |
| `0x280cb230` | modelListView_onKey | H | class 1: 8/9 up/down, 10/11 left/right, 19 press, 3 Amp |
| `0x280cb748` | modelListView_onKnob | H | class 2 code 7 (joystick encoder) |
| `0x280cb81c` | modelListView_setFavoriteIndex | H |  |
| `0x280cb84c` | modelListView_paint | H | view 6 paint |
| `0x280cba0c` | modelListView_handler | H | view 6 show/hide handler |
| `0x280d5ef4` | homeView_refresh | H | FINDINGS |
| `0x280d6be8` | homeView_paint | H | view 0 (signalFlowView) |
| `0x280d735c` | homeView_handler | H | view 0 |
| `0x280f8250` | ui_blockTypeInfo | H | (type 0..25, out 0x2c) |
| `0x280f827c` | ui_categoryInfo | H | (cat 0..18, out 0x2c): name, colours, icons |
| `0x280f835c` | g_blockTypeInfo | H | 26 x 0x2c |
| `0x280f87d4` | g_categoryInfo | H | 19 x 0x2c |
| `0x281043e8` | core_selectedBlock | H | (&half) -> block id (thunk 0x28105668) |
| `0x28114a1c` | core_ctx | H | ir_title CTX_FN (thunk 0x281474c0) |
| `0x28126bdc` | modelListModel_categoryName | H | table 0x28134030 |
| `0x28126c20` | modelListModel_subcategoryName | H | table 0x281344cc |
| `0x28126c70` | modelListModel_itemPtr | H | (cat, sub, idx, &ptr) |
| `0x28126cac` | modelListModel_itemName | H | copies item+0xe |
| `0x28126db8` | modelListModel_subcategoryCount | H | table 0x28134480 |
| `0x28126dc4` | modelListModel_itemCount | H | table 0x28134350 |
| `0x281272c0` | modelListModel_findItem | H | model -> (cat, sub, idx) |
| `0x28134030` | g_mlCategoryNames | H | 19 x 26 |
| `0x28134220` | g_mlItemLists | H | ptr[76] |
| `0x28134350` | g_mlItemCounts | H | u32[76] |
| `0x28134480` | g_mlSubcategoryCounts | H | u32[19] |
| `0x281344cc` | g_mlSubcategoryNames | H | 19 x 4 x 26 |
| `0x2813aab8` | core_getParam | H | ir_title PARAM_FN |
| `0x2813d05c` | core_getBlockModelInfo | H | 0x50 B: +0xc pid, +0x14 cat, +0x15 sub |
| `0x2813e63c` | core_lock | H | FINDINGS |
| `0x2813e654` | core_unlock | H | FINDINGS |
| `0x2814781c` | mlist_itemCount | H | HelixCoreExtensions |
| `0x28147848` | mlist_subCount | H |  |
| `0x2814786c` | mlist_itemName | H |  |
| `0x28147914` | mlist_subName | H |  |
| `0x28147ae4` | mlist_catAvailable | H |  |
| `0x28147b04` | mlist_subAvailable | H |  |
| `0x28147b34` | mlist_itemAvailable | H | item+0x28 |
| `0x28147b7c` | mlist_itemToModelDesc | H | 0x34 descriptor |
| `0x28148a84` | block_assignModel | H | (ctx, blockId, desc) |
| `0x28148a94` | block_recordToDesc | H |  |
| `0x28148ccc` | block_getDesc | H | (ctx, blockId, desc 0x34) |
| `0x2814ad70` | core_stepParam | H | IR path for category 15; filter hook at 0x2814ae34 |
| `0x2814ae34` | hook_irNamFilterSite | H | bl 0x28122a48 inside core_stepParam (4-byte BL) |
| `0x2814b134` | core_adjustParam | H | (ctx, blockId, query, delta, accel) |
| `0x2814b604` | mlist_updateAvailability | H | writes item+0x28 and 0x284e6660 per block |
| `0x2814babc` | mlist_refreshForBlock | H | lock + 0x2814b604 |
| `0x28173654` | g_backBufferIndex | H |  |
| `0x281739e0` | g_layerList | H |  |
| `0x281752e8` | g_renderSem | H |  |
| `0x281752f0` | g_redrawLayersReq | H |  |
| `0x28175304` | g_redrawViewsReq | H |  |
| `0x28175908` | g_viewList | H |  |
| `0x281759d0` | g_listenerLists | H | 7 x 8 B list heads |
| `0x28175a08` | g_listenerMutex | H |  |
| `0x28177adc` | g_inputBlocked | H | drops classes 1,2,6 in ui_postEvent |
| `0x28178e6c` | g_guiMutex | H |  |
| `0x2818523c` | g_currentLayerNode | H |  |
| `0x28185244` | g_currentViewNode | H |  |
| `0x28188eb8` | g_modelListView | H | view data struct |
| `0x2818a32c` | g_navRequestedOverlay | H |  |
| `0x2818a32e` | g_navRequestedLayer | H |  |
| `0x2818a32e` | g_navRequestedView | H |  |
| `0x2818c21c` | g_homeView | H | home view data |
| `0x2818f830` | g_navRequestMask | H |  |
| `0x2818f8b8` | g_irMutex | H | IR table mutex |
| `0x2818f8c0` | g_irTable | H | 128 x 0x70: +0 ch,+1 lenClass,+4 checksum,+8 name[64],+0x49 id[33],+0x6c present |
| `0x284e6660` | g_mlAvailability | H | u32[path*19+cat] subcategory bitmask |
| `0x285a3f50` | g_framebuffer0 | H | second at 0x2865f750 |
| `0x2971b950` | g_fontTables | H | 5 x 0x604 |
