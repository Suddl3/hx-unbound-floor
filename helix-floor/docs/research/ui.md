# UI internals

This note covers the Floor's on-screen UI: the render task, views and layers, the framebuffers, input events,
the drawing and widget calls, the home view, the model browser, and the path a parameter knob turn takes. It
applies to firmware 3.80.0 only. All addresses are in Entry 0 (the ARM main program). The UI code is in SDRAM
(`0x28xxxxxx`); the kernel is in local SRAM (`0x1000xxxx`). ARM code is Thumb, so the addresses here are even;
add 1 to call one. FINDINGS.md already has the render loop, framebuffers, image widget, event post, the key
codes scanned on the unit, Focus View and the DSP meter; this note builds on those. Global Settings has its own note.

## Key facts

- **Render task.** [verified offline] The task is `0x28089e60` (priority `0x14`). It waits on the semaphore
  `0x281752e8`, then reads and clears two request bytes: `0x28175304` (views) and `0x281752f0` (layers).
  - For each requested list it paints the **first** node, in registration order, whose shown bit is set.
    (FINDINGS.md says "topmost". In practice only one node is shown at a time, so it rarely matters.)
  - It paints into the back buffer, hands the frame to the LCD driver (which latches it at vsync), and then
    flips the buffer index.
- **Views, layers, overlays.** [verified offline] A node is `0x18` bytes:
  `{u32 state (bit 0 = shown), paint(fb, data), handler(bit, on, data), data, prev, next}`.
  - Views are registered with `0x2808a974(paint, handler, data)` (pool of 64 nodes, list `0x28175908`).
    Layers are registered with `0x2808a9d0` (pool of 22, list `0x281739e0`). Overlays are registered with
    `0x2808aa2c`; an overlay has no paint function [inferred: overlays drive the footswitch scribble strips
    and LEDs].
  - `0x2808a854` / `0x2808a8b4` / `0x2808a914` (view / layer / overlay) set or clear a state bit, then call
    the node's handler. App init `0x280933bc` registers 8 views, 12 layers and 3 overlays.
  - From the code: view 0 home, 3 Global Settings menu, 6 model browser; layer 1 block inspector (title bar +
    6-knob panel), layer 4 Global Settings page. Most other views are named by inference [inferred].
  - The current view node is stored at `0x28185244` and the current layer node at `0x2818523c`.
- **Navigation.** [verified offline] To ask for a view, call `0x28092b54(view 0..7)`; for a layer,
  `0x28092bac(layer 1..12)`; for an overlay, `0x28092c04(overlay)`. Each call sets a bit in the mask
  `0x2818f830` and wakes the app task. `0x2808f724` then applies the change. "Go home" is view 0 plus
  layer 1. The view indexes 0..7 are hard-coded in `0x2808f724`.
- **Framebuffers.** [verified on a unit; published]
  - The screen is 800x480, 16-bit RGB555 (`R<<10 | G<<5 | B`), with a row pitch of `0x640` bytes.
  - There are two buffers: `0x285a3f50` and `0x2865f750`. The back-buffer index is at `0x28173654`.
  - To get the back buffer, call `0x2808a010` (no lock), or `0x2808a02c` (takes mutex `0x2817590c`) and
    release it with `0x2808a054`. [verified offline]
  - Colour arguments are 24-bit `0x00RRGGBB` (converted to RGB555; `0xFFFFFF` = no tint). Every draw call
    takes an anchor byte 0..8, a 3x3 grid row by row: 0 = top-left, 4 = centre, 8 = bottom-right.
- **Events.** An event is 8 bytes: `{u8 class, u8 code, 2 unused, s32 value}`.
  - The post `0x2808b668` calls every listener of that class at once, in the posting task, under the mutex
    `0x28175a08`. While the byte `0x28177adc` is set it drops classes 1, 2 **and 6** (FINDINGS.md says only
    1 and 2). [verified offline]
  - A listener is `{8-byte list node, +8 handler(ev, ctx), +0xC ctx, +0x10 u8 class, +0x11 name}`. Register
    with `0x2808c1a4` (or `0x2808c1e4` with a name); unregister with `0x2808c248`.
  - Classes: 1 key, 2 encoder (signed delta), 3 the 10 ms tick, 6 expression pedal (float). Class 4, the
    volume pot as a float 0..1, is [inferred].
- **Key and knob codes.** The panel buttons and encoders arrive as ready-made events from the front-panel
  MCU (task `0x2808b788`).
  - Class 1 key values: 1 press, 2 release, 3 release before hold, 5 hold (about 1 s).
  - Key codes [verified on a unit; published]: 0 Save, 1 Menu, 2 Home, 5 Action, 7 page right, 9 / 10 / 11
    joystick down / left / right, 12..17 knob 1..6 press, 18 preset knob press, 19 joystick press, 31 TAP,
    `0x20..0x2C` footswitches.
  - From the code [verified offline]: 8 is joystick up, and in the browser 3 jumps to Amp.
  - Class 2 codes: 0..5 are the six knobs and 6 is the preset knob. 7, the joystick encoder, is [verified
    offline].
- **Draw calls.** [verified offline] Hold the GUI mutex (`0x2808ee38` / `0x2808ee44`) whenever you touch
  widgets.
  - `0x2808cfd8(fb, x, y, w, h, rgb24, anchor)` fills a rectangle. `0x2808d170(fb, x, y, w, h, anchor)`
    clears one to black.
  - `0x2808c760(fb, str, maxLen, x, y, font, rgb24, anchor, keyed)` draws text, over several lines.
  - `0x2808cbec`, `0x2808cccc` and `0x2808ce7c` draw an image: plain, tinted, or keyed (pixel 0 is
    transparent). They take `(fb, stream, x, y, w, h, [rgb24,] anchor)`.
  - `0x2808af14(index, &stream, &size)` opens a picture-store image. Fonts 0..4: 10 regular, 13 bold,
    23 bold, 13 light, 23 light.
- **Widgets.** [verified offline] Each widget owns a `0x28`-byte dirty object (mark `0x2808ee28`, erase the
  old area `0x2808eddc`). Painting is incremental: a widget is drawn only when it is both dirty and visible.
  - Image widget, `0x24` bytes: `{index, resolved index, tint, x, y, w, h, u8 anchor, u8 visible, dirty*}`.
    Calls: init `0x2808e78c(img, dirty)`, setImage `0x2808e604(img, index)`, setPos `0x2808e678`,
    setVisible `0x2808e744`, paint `0x2808e56c(fb, _, img)`.
  - Text label, `0x30` bytes: `{str, maxLen, x, y, w, h, font, rgb24, anchor, own buf, s16 spread, visible,
    dirty*}`. Calls: init `0x2808e200`, setText `0x2808df40(lbl, str, maxLen)`, setPos `0x2808e008`, setFont
    `0x2808e0b0`, setColor `0x2808e080`, setVisible `0x2808e1b0`, paint `0x2808de84`.
  - Rectangle (`0x1c` bytes), image list and text list follow the same pattern.
- **Home view.** [verified offline] View 0 is the signal-flow view: paint `0x280d6be8`, handler
  `0x280d735c`, data `0x2818c21c`. Its paint only redraws widgets that changed. The full refresh is
  `0x280d5ef4`, which invalidates its widgets.
- **Model browser.** [verified offline] View 6: data `0x28188eb8`, handler `0x280cba0c`, paint `0x280cb84c`.
  - Its key listener `0x280cb230` handles up, down, left, right and press. Its knob listener `0x280cb748`
    responds only to the joystick encoder.
  - The lists are static arrays, one per (category, subcategory). Pointers are at `0x28134220` and counts at
    `0x28134350`. Each item is `0x30` bytes: `{u32 btype, u32 model, i32 second model or -1, u16 preset id,
    name[26], u8 available @+0x28}`.
  - Scrolling (`0x280caa00`) skips items that aren't available and assigns each model to the block right
    away (`0x28148a84`). The block remembers the category and subcategory it came from (15 = IR, 12 = Amp).
- **Hiding browser items.** [verified offline: the mechanism] `0x2814b604` recomputes availability every
  time the browser or inspector is shown. It's called at `0x2814bae6` in `0x2814babc`. It writes
  `item+0x28` and the subcategory masks at `0x284e6660[path*19 + cat]`.
  - [inferred] A hook placed after that call can clear these. The entries then turn grey and are skipped,
    but they stay in the list.
  - To remove an entry completely, edit the lists at build time.
  - Add a subfolder rather than a new top-level category (Amp subfolder 3 is still free). A new category hits
    many limits of 19.
- **Knob step path.** [verified offline] There is no IR/NAM slot list. The slot is the block's first
  parameter (1..128), turned with knob 1. A turn goes: inspector knob listener `0x280ae6d8` -> `0x280ab060`
  -> `core_adjustParam` `0x2814b134` (takes the core lock) -> `core_stepParam` `0x2814ad70`, whose call to
  `0x28122a48` at `0x2814ae34` computes the new value. The value is then stored; for category 15 (IR) the
  slot is loaded into the block (`0x2813cc14` / `0x2813cbc8`), otherwise the parameter is sent through
  `0x2813eff0`. Listeners are notified through `0x2813ba7c`.
- **Filter hook.** [verified on a unit: PR #37 patches the 8-byte window at `0x2814ae30` that holds
  this call] Wrap the 4-byte call at `0x2814ae34`.
  - From the caller's frame [verified offline]: preset id `[sp+0x80]`, category `[sp+0x88]`, subcategory
    `[sp+0x89]`, old value `[sp+0x34]`, new value `[sp+0x3c]` (after the call), knob index `[r4+4]`,
    delta `r3`.
  - Don't take the IR mutex `0x2818f8b8` there: the core lock is already held, and taking it would reverse
    the lock order.
  - A BL from here can't reach the local-SRAM caves, so jump through a relay in SDRAM.
  - Editor, preset and snapshot changes take other paths and are not filtered.
- **Forcing a repaint.** [verified offline] `0x2808a060(view, layer)`: argument 0 is the **view** flag and
  argument 1 is the **layer** flag. `0x2808a0ac()` asks for both.
  - An incremental view also needs its widgets invalidated first (its refresh or show handler). Focus View
    gets a full redraw by posting keys 19 then 2 (a menu round trip). [verified on a unit; published]
- **Safe recipes.**
  - Global key or knob action: fill a `0x1c`-byte listener in RAM and call `0x2808c1a4` once, for example
    from a hook at the end of app init `0x280933bc`. No stock path is changed.
  - Drawing over a view: replace the node's paint pointer (node+4), call the stock paint, then draw. Keep
    track of what you drew in each framebuffer and wipe it before the stock paint (as the DSP meter does).
  - New full-screen view: register it at boot. To show it, hide the current view and show yours. Register
    your listeners on show and unregister them on hide. Leave when Home is pressed.
  - Model column look: `0x280c9798` (row drawing) or `0x2814786c` (row name source).

## Open questions

1. What arguments 5..7 of `0x28122a48` mean (the integer flag and acceleration), and the value-type codes.
2. How the parameter panel shows the IR/NAM slot value (as a number or as a name). This has not been traced.
3. What the DMA list started after each buffer flip does (`0x281729cc + 0x320*idx`), and what `0x2808a0e0`
   does. If they keep the two framebuffers in sync, overlays may not need to track each buffer.
4. What class 5 events mean (jack switches, `0x2808b6c0`).
5. Which screens view 7 and layers 2, 6, 9 and 11 are. These are guessed from their position only.
6. The panel MCU's full key and encoder code map, beyond the codes listed above.

## Addresses

The addresses this note uses (**M** = inferred). The full high-confidence list for this part is [addresses/ui.md](addresses/ui.md).

| Address | Name | | What |
|---|---|---|---|
| `0x28089e60` | uiDisplay_renderTask | H | GUI paint loop: waits sem 0x281752e8, paints first visible layer node (list 0x281739e0) and view node (list 0x28175908) into back buffer, flips |
| `0x2808a010` | uiDisplay_backBufferNoLock | H | returns 0x285a3f50 + 0xbb800*[0x28173654] |
| `0x2808a02c` | uiDisplay_lockBackBuffer | H | takes mutex 0x2817590c, returns back buffer address |
| `0x2808a054` | uiDisplay_unlockBackBuffer | H | gives mutex 0x2817590c |
| `0x2808a060` | ui_requestRedraw | H | (view, layer): ORs [0x28175304]/[0x281752f0], signals render sem |
| `0x2808a0ac` | ui_requestRedrawAll | H | sets both request bytes |
| `0x2808a854` | view_setState | H | (node, bit, on): view pool 0x28175308..+0x600; calls node->handler(bit,on,data) |
| `0x2808a8b4` | layer_setState | H | (node, bit, on): layer pool 0x281737d0..+0x210 |
| `0x2808a914` | overlay_setState | M | (node, bit, on): overlay pool 0x28173660..+0x140; handler at +4 |
| `0x2808a974` | view_register | H | (paint, handler, data) -> node 0x18 B appended to list 0x28175908 |
| `0x2808a9d0` | layer_register | H | (paint, handler, data) -> list 0x281739e0 |
| `0x2808aa2c` | overlay_register | M | (handler, data) -> list 0x281737a0 |
| `0x2808af14` | gfx_imageOpen | H | thunk of 0x2808b5a4: (index, &stream, &size) |
| `0x2808b668` | ui_postEvent | H | synchronous dispatch to listeners of event class; drops classes 1,2,6 while [0x28177adc] |
| `0x2808b788` | ui_panelCommTask | H | uiEvent.c task prio 0x41: reads uiComm 0x10002754, posts type-1 messages as events |
| `0x2808c1a4` | ui_addListener | H | (listener): name "unknown", list 0x281759d0 + 8*class |
| `0x2808c1e4` | ui_addListenerNamed | H | (listener, name) |
| `0x2808c248` | ui_removeListener | H |  |
| `0x2808c760` | gfx_drawText | H | (fb, str, maxLen, x, y, font, rgb24, anchor, keyed) |
| `0x2808cbec` | gfx_blitImage | H | (fb, stream, x, y, w, h, anchor) |
| `0x2808cccc` | gfx_blitImageTint | H | (fb, stream, x, y, w, h, rgb24, anchor) AND tint |
| `0x2808ce7c` | gfx_blitImageKeyed | H | (fb, stream, x, y, w, h, rgb24, anchor) 0 = transparent |
| `0x2808cfd8` | gfx_fillRect | H | (fb, x, y, w, h, rgb24, anchor) |
| `0x2808d170` | gfx_clearRect | H | (fb, x, y, w, h, anchor) black |
| `0x2808de84` | label_paint | H | (fb, _, label) |
| `0x2808df40` | label_setText | H | (label, str, maxLen) |
| `0x2808e008` | label_setPos | H |  |
| `0x2808e080` | label_setColor | H | rgb24 |
| `0x2808e0b0` | label_setFont | H | font 0..4 |
| `0x2808e1b0` | label_setVisible | H |  |
| `0x2808e200` | label_init | H | (label 0x30, dirty 0x28) |
| `0x2808e56c` | image_paint | H | (fb, _, img) uiImage.c |
| `0x2808e604` | image_setImage | H | (img, index) uiImage.c |
| `0x2808e678` | image_setPos | H |  |
| `0x2808e744` | image_setVisible | H |  |
| `0x2808e78c` | image_init | H | (img 0x24, dirty 0x28) |
| `0x2808eddc` | dirty_eraseOld | H | fills black over the old rect if dirty |
| `0x2808ee28` | dirty_mark | H |  |
| `0x2808ee38` | gui_lock | H | mutex 0x28178e6c |
| `0x2808ee44` | gui_unlock | H |  |
| `0x2808f724` | app_applyNav | H | view/layer/overlay switching from request mask 0x2818f830 |
| `0x28092b54` | app_requestView | H | (viewIdx 0..7) |
| `0x28092bac` | app_requestLayer | H | (layerIdx 1..12) |
| `0x28092c04` | app_requestOverlay | H | (overlayIdx 0..3) |
| `0x280933bc` | app_init | H | registers 8 views, 12 layers, 3 overlays, app listeners |
| `0x280ab060` | editInsp_knobTurned | H | (view, knob, delta, accel) -> 0x2814b134 for block params |
| `0x280ae6d8` | editInsp_onKnob | H | class 2 listener (codes 0..5 params, 7 joystick encoder) |
| `0x280c9798` | modelListView_drawModels | H | 8 rows: name 0x2814786c, white/grey by 0x28147b34 |
| `0x280caa00` | modelListView_stepModel | H | (view, dir): next available item, assigns it via 0x28148a84 |
| `0x280cb230` | modelListView_onKey | H | class 1: 8/9 up/down, 10/11 left/right, 19 press, 3 Amp |
| `0x280cb748` | modelListView_onKnob | H | class 2 code 7 (joystick encoder) |
| `0x280cb84c` | modelListView_paint | H | view 6 paint |
| `0x280cba0c` | modelListView_handler | H | view 6 show/hide handler |
| `0x280d5ef4` | homeView_refresh | H | FINDINGS |
| `0x280d6be8` | homeView_paint | H | view 0 (signalFlowView) |
| `0x280d735c` | homeView_handler | H | view 0 |
| `0x28122a48` | meta_stepValue | M | (metaCtx, meta, cur, delta, out, isInt, accel) |
| `0x28134220` | g_mlItemLists | H | ptr[76] |
| `0x28134350` | g_mlItemCounts | H | u32[76] |
| `0x2813ba7c` | core_notifyParamChanged | M |  |
| `0x2813cbc8` | core_commitIrForBlock | M |  |
| `0x2813cc14` | core_loadIrForBlock | M | called only for category 15 from 0x2814ad70 |
| `0x2814786c` | mlist_itemName | H |  |
| `0x28148a84` | block_assignModel | H | (ctx, blockId, desc) |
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
| `0x28175a08` | g_listenerMutex | H |  |
| `0x28177adc` | g_inputBlocked | H | drops classes 1,2,6 in ui_postEvent |
| `0x2818523c` | g_currentLayerNode | H |  |
| `0x28185244` | g_currentViewNode | H |  |
| `0x28188eb8` | g_modelListView | H | view data struct |
| `0x2818c21c` | g_homeView | H | home view data |
| `0x2818f830` | g_navRequestMask | H |  |
| `0x2818f8b8` | g_irMutex | H | IR table mutex |
| `0x284e6660` | g_mlAvailability | H | u32[path*19+cat] subcategory bitmask |
| `0x285a3f50` | g_framebuffer0 | H | second at 0x2865f750 |
