# Address index: Editor (USB) protocol

Every **high-confidence** address found for this part of firmware 3.80.0 ([editor_protocol.md](../editor_protocol.md) explain it). An index from the mapping and verification passes of 2026-12-01, **not re-checked entry by entry**: use it to find things, and verify an entry before you build on it. Names are ours (see the [index](../README.md)).

| Address | Name | | What |
|---|---|---|---|
| `0x20002f98` | m0ipc_send | H | M0; {u16 chan,u16 type,u32 len}+data into the shared ring |
| `0x200037e0` | usbBulk_outTask | H | M0; reads bulk OUT bytes, forwards to the M4 with ipc_send(3,0,len,buf) |
| `0x20003844` | usbBulk_onIpcTx | H | M0; channel-3 callback: M4 data -> bulk IN 0x81 |
| `0x2000388c` | usbBulk_init | H | M0; struct 0x200081a0: IPC chan 3, IN 0x81, OUT 0x01, 512-B packets |
| `0x280a170c` | ccModel_setValue | H | (model, slot, type, idx, delta): value += delta clamped to the type's min/max; field kinds 0x0d/0x15 with 0/1 on slots 6..18 also set the switch momentary; per-snapshot ... |
| `0x280a34c0` | ccModel_typeAllowed | H | slot 0-5: types 0,8,0x12-0x14 + table; 6-18 (footswitches 1-13): 0,1,2,4,5 + table; 19-23: 0,3,10 |
| `0x280a80fc` | ctrl_findParam | H | (model, block, half, -, param, flag, &idx) -> entry ptr of a kind-0 assignment or 0; 0x280a8184 same for setting id, 0x280a81e8 / 0x280a8254 for bypass (non-MIDI / MIDI) |
| `0x280a8184` | ctlModel_findById | H | kind 1, u16 id at +0x30 |
| `0x280a81e8` | ctlModel_findBypass | H | kind 2, controller type != 0x12, pos |
| `0x280a8254` | ctlModel_findBypass12 | H | kind 2, controller type == 0x12, pos |
| `0x280b1d30` | favorites_addFromBlock | H | copies a block (HelixCore_281384b0, 0x122 B) plus its footswitch and two controller assignments into entry idx, saves |
| `0x280b1ed8` | favorites_delete | H | removes an entry, shifts, saves, notifies |
| `0x280b1f94` | favorites_rename | H | writes name, saves, notifies the editor (0x28104ba0) |
| `0x280b200c` | favorites_swap | H | swaps two entries, saves, notifies |
| `0x280b2af4` | favorites_insertEntry | H | inserts or replaces a full 0x150 B entry (librarian path), saves |
| `0x280b2c54` | favorites_applyToPosition | H | (model, idx, pos) loads the favorite into a block position (HelixCoreExtensions_28147dc8, Looper category via _28147e94) and restores its assignments |
| `0x280e9014` | appEditServer_selectService | H | svc=body\[0\] (<=6), calls the open hook or echoes svc |
| `0x280e9080` | appEditServer_start | H | stream port 0xED server (editor) |
| `0x280e916c` | svc5_handler | H | returns the length: later service-5 data is consumed and ignored |
| `0x280e9174` | svc5_identityOpen | H | service 5 open hook: only svc 5; reply 24 B {u8 5, 'P21\0', 0..., u32 *(0x282c5808) @+0xc, u32 0x03800020 @+0x10, u32 0x07d01f5e @+0x14} |
| `0x280e927c` | msgPortMux_start | H | stream port 0xEF server (librarian/updater/identity) |
| `0x280e9374` | svc3_openHook | H | service 3 (updater) open hook: only svc 3, else -3 |
| `0x280e9480` | reqPool_allocJob | H | 0x48-B jobs: +8 stream,+0xC len,+0x18 cmd,+0x20 buf,+0x24 fn,+0x30 ctx |
| `0x280e971c` | reqPool_allocBuffer | H | 1..32 x 512-B blocks from a 16 KB pool |
| `0x280e973c` | reqPool_freeBuffer | H | frees the job buffer |
| `0x280e9888` | usbRequests_workerTask | H | waits on its job semaphore (untimed), pops one job, runs it to the end; jobs run one at a time |
| `0x280e99d8` | bandstationMsgServer_sendReply | H | (stream,data,len): header {0,svc,len}+data under the stream lock |
| `0x280e9a78` | bandstationMsgServer_sendTyped | H | same with an explicit header type (echo/refuse) |
| `0x280e9b3c` | bandstationMsgServer_session | H | server+0x1e8 mask: no store to it anywhere (scan of every str #0x1e8 / port+0x1e0); servers are bss (0x281bb7d0 0xED, 0x281bbcdc 0xEF, 0x281c66d0 0xF0) so the mask is 0 ... |
| `0x280e9e10` | bandstationMsgServer_task | H | accept loop, then session |
| `0x280eac14` | svc1_usbFileManager | H | service 1 (usbFileManager.c): byte commands over the store registry: 0x20/0x40/0x05/0x90 mode, 0 size, 1 open (store byte 5, file byte 1), 2 list stores, 3 read/write ... |
| `0x280eb450` | usbRequests_init | H | Requests worker |
| `0x280eb478` | usbNotify_queue | H | queue to the notify sender |
| `0x280eb49c` | usbRequests_allocJob | H | -> 0x280e9480(pool,stream,len,0,asyncFn,0) |
| `0x280eb4fc` | usbRequests_queueJob | H | queue to the worker |
| `0x280eb594` | svc4_handler | H | returns 0: data sent on the notify stream is ignored |
| `0x280eb598` | notifySvc_open | H | svc 4 select: sets the notify sink |
| `0x280ebb1c` | notifyServer_start | H | stream port 0xF0 |
| `0x280ed488` | usbReply_initBuffers | H | reply buffers at boot |
| `0x280ed4d8` | usbSession_getMode | H | current mode byte |
| `0x280ed4e4` | usbSession_acquire | H | -32 if another mode holds it |
| `0x280ed524` | usbSession_release | H | pseudo-cmd 0xFE |
| `0x280ed570` | usbReply_getWriter | H | (svc)->{ctx,write} |
| `0x280ed594` | usbReply_prefixLenPtr | H | per-service prefix length word |
| `0x280ed5b8` | usbReply_prefixBuf | H | 100 B per service |
| `0x280ed5dc` | usbReply_prefixReset | H | clears the prefix |
| `0x280ed620` | usbReply_writeHead | H | {0x66: u16 seq, 0x67: status, 0x68: ... |
| `0x280ed704` | usbReply_streamFile | H | file as msgpack str, 512-B reads |
| `0x280ed960` | usbReply_send | H | (stream,seq,status,payload or NULL,len) |
| `0x280edac0` | usbReply_sendError | H | (stream,seq,err) -> status 0xFF {0x6f:err} |
| `0x280edbc4` | usbReply_sendOkNil | H | (stream,seq) |
| `0x280edcf8` | usbNotify_sendCompletion | H | {0x69:1 or 0x14, 0x6a:{seq,status,result}} on notify |
| `0x280eddfc` | usbReply_streamFileWithHead | H | movs r3,#1; b 0x280ed704 |
| `0x280ede04` | usbReply_streamFileArray | H | array of files |
| `0x280edfac` | usbReply_buildErrResult | H | err>=0 -> nil else {0x6f:err} |
| `0x280ee06c` | edReply_elementRecord | H | replies {0x0d pos, 0x18 record (0x28100940)} or nil when the record kind is 8; used by 0x1a/0x1b/0x27/0x28/0x2d |
| `0x280ee1ec` | usbSvc_cmdBeginSession | H | pseudo-cmd 0xFF: exclusive mode (svc2->1, svc6->2) |
| `0x280ee2a8` | usbSvc_dispatch | H | hf_usbServiceMessageHandler.c; parse {0x66,0x64,0x65}, validator->sync/async; no Ghidra function |
| `0x280ee594` | libCmds_registerAll | H | inits 0x280f0528 + librarian ids; repo trampoline site |
| `0x280ee62c` | libcmd11_ping | H | created; requires {0x52: x} (validator 0x280f0d84, else -3); reply ok nil |
| `0x280ee6f0` | mpBuf_append | H | bounded buffer writer used by the reply builders |
| `0x280ee718` | libcmd01_getPresetNames | H | hx_ctl CMD_LIB_PRESET_LIST |
| `0x280ee7b8` | libcmd02_writeSetlistFile | H | async: writes setlist 0x6b's file whole (-46 if over the store's file limit), calls 0x28106104 and 0x28105ca0 (setlist reload: inferred), posts event 0x302; completion ... |
| `0x280ee8ec` | libcmd03_renameSetlist | H | async: 0x281042fc -> 0x28105538 copies 16 chars into the setlist names (Globals file 3) unless unchanged; completion always 0/nil |
| `0x280ee914` | libcmd0e_getSetlistFileTags | H | sync {0x6b/0x7e setlist}: reads the setlist file (<=0x1e03 B else -42) and replies array16(128) of {file index: change tag u32 (rjfs_fileTag) or nil when the file is ... |
| `0x280eed28` | libcmd10_clearPreset | H | sync {0x6b,0x6c}: deletes the slot's file in the preset, raw and marketplace stores, names the slot 'New Preset', rewrites the setlist; -21 if the slot has no file ... |
| `0x280eed6c` | libcmd06_renamePreset | H | async: preset_renameInSetlist (0x28104358) for (0x6b, 0x6c), event 0x801; completion always 0/nil |
| `0x280eed94` | libcmd07_swapPresets | H | async; {0x6b setlist, 0x6c a, 0x6c b} (fixmap 3, 0x6c twice): swaps the two presets' places in the current setlist and rewrites the setlist file (-3 if not the current ... |
| `0x280eee4c` | libcmd68_endSetlistBatch | H | sync, no params: clears the batch flag; reply nil |
| `0x280eeea4` | libcmd69_listStores | H | sync, no params: reply array(10) of {0x6d: registry name} (store registry 0x281c500c). Boot order gives 0 IR, 1 Globals, 2 Presets, 3 Raw Presets, 4 Factory Presets, 5 ... |
| `0x280eeee4` | libcmd6b_exportStoreFile | H | (see the note) |
| `0x280eefd4` | libcmd72_storeFavorite | H | sync {0x76 idx, 0x22 record, \[0x1f insert\], \[0x6d name last\]}: writes the record at idx (overwrite, or insert+shift when 0x1f!=0, append when idx>=count; >=128 ... |
| `0x280ef054` | libcmd78_moveFavorite | H | sync {0x76 from, 0x4c to, \[0x1f insert\]}: copies entry from->to (insert or overwrite), deletes the original, fixes preset links and numbering; reply nil or error |
| `0x280ef16c` | libcmd73_swapFavorites | H | sync {0x76 a, 0x4c b}: exchanges two favourites, saves, posts preset-mgmt event; reply nil; out of range -> status 0xFF with error code 0 (nil result) |
| `0x280ef1c8` | libcmd74_deleteFavorite | H | sync {0x76 idx}: deletes the entry, shifts the rest down, unlinks/decrements preset blocks' favourite links, renumbers, saves; reply nil; error -> status 0xFF code 0 |
| `0x280ef23c` | libcmd75_renameFavorite | H | sync {0x76 idx, 0x6d name last}: copies up to 17 B of the name into the entry, saves; reply nil |
| `0x280ef274` | libcmd08_importPresetAndName | H | async; as 0x05 (preset file 0x6e to setlist 0x6b slot 0x6c, marketplace flag -> market store) and also sets the slot's name 0x6d in the setlist index (0x28104358) ... |
| `0x280ef428` | libcmd71_getFavorite | H | sync {0x76 idx}: reply the full favourite map {0x76 idx, 0x44 byte0, 0x6d name, 0x40 block record, 0x23 footswitch {0x46,0x41}, 0x20/0x21 controller assignments} ... |
| `0x280ef4dc` | libcmd6a_exportStore | H | sync {0x6b/0x7e store}: store must be 0-3 or 5 (user stores) else -46; streams every file as an array of str (0x280ede04) |
| `0x280ef5e0` | libcmd70_listFavorites | H | sync, no params; reply array of {0x76 index, 0x40 model id, 0x69 second model id (-1 none), 0x6d name} per favourite. Store: <=128 x 0x150-B entries, count at +0xa800 ... |
| `0x280ef830` | libcmd6c_storeInfo | H | sync {0x6b/0x7e store}: same check; reply {0x6d name, 0x7f number of files} |
| `0x280ef91c` | libcmd12_getPresetAttrs | H | created; sync {0x6b,0x6c}: reply {0x6d name ('default name' fallback), 0x7b marketplace bool, 0x7c bool, 0x7d id} |
| `0x280efffc` | libcmd05_importPreset | H | async: writes the preset file (0x7b: deletes the user file and writes the marketplace store), deletes the raw preset, reloads the live preset when it is that slot and no ... |
| `0x280f03d4` | libcmd04_exportPreset | H | sync {0x6b/0x7e, 0x6c/0x76, \[0x65\]}: marketplace preset without 0x65 -> -101; streams the preset file (marketplace store for marketplace presets) as one str |
| `0x280f07d4` | libval_modelList | H | 0x40 -> ctx+0x10 u16; 0x69 -> +0x12 (0x341 for 0x6e); 0x6a -> +0x136; 0x63 block record -> +0x14 (0x6e only, else -3) |
| `0x280f0924` | libval_irSlot | H | {0x70 slot<128 -> ctx+0x10, 0x65 -> ctx+0x12} |
| `0x280f0aac` | libval_presetFile | H | 0x6b -> +0x10, 0x6c (< 128) -> +0x11, 0x6d -> name offset +0x12, 0x6e str16 (last) -> len +0x14 / offset +0x16, 0x7b -> +0x18, 0x7c -> +0x19, 0x7d u32 -> +0x1c; then ... |
| `0x280f0d84` | libval_cmd11 | H | 0x52 -> ctx+0x10, required |
| `0x280f0e84` | libval_setlistQuery | H | (see the note) |
| `0x280f1004` | libval_setlistFile | H | fixmap 3 exactly: 0x6b (< setlist count) -> +0x10, 0x6e str16 -> len +0x12 / offset +0x14 (must be last), 0x65 -> +0x16 (default 2); 0x6b and 0x6e required |
| `0x280f1190` | libval_setlistRename | H | fixmap 2 exactly: 0x6b (< count) -> +0x10; 0x6d str -> name offset +0x12; name must be last (-3 otherwise) |
| `0x280f16d4` | libval_renameIR | H | {0x70,0x6d (cut at 64)} |
| `0x280f1898` | libval_listIR | H | {0x65 optional} |
| `0x280f1968` | libval_position | H | created; map <=5 keys: 0x6b (<setlists) or 0x7e -> ctx+0x10; 0x6c (<128) or 0x76 -> +0x14; 0x65 -> +0x18; both halves required (-3) |
| `0x280f1bf0` | libval_presetRename | H | fixmap 3 exactly, any order: 0x6b (< count) -> +0x10, 0x6c (< 128) -> +0x11, 0x6d str -> offset +0x12 (body skipped) |
| `0x280f1dc0` | libval_presetPair | H | fixmap 3 only: 0x6b -> ctx+0x10 and +0x18; first 0x6c -> +0x14, second 0x6c -> +0x1c; all three required |
| `0x280f1f84` | libval_setlist | H | validator of 0x67: {0x6b setlist < count} required |
| `0x280f2114` | libval_favorite | H | keys 0x76 or 0x4b -> ctx+0x10 index; 0x4c -> +0x14 second index; 0x22 -> favourite record (0x150 B) parsed into +0x18; 0x1f -> +0x16a insert flag; 0x6d fixstr name ... |
| `0x280f228c` | edCmds_registerAll | H | editor ids (0x280f4fe4..0x280f5dbc, 0x280f5914) |
| `0x280f23e0` | edcmd14_loadPreset | H | async: sends the completion first, then loads with 28104484 |
| `0x280f2464` | edcmd19_setGlobal | H | sync: setting_set(id, value, source 5); ids 0x0f Global BPM / 0x10 Preset BPM bracketed by 0x28148154(preset,1/0); reshows the view in one mode; nil |
| `0x280f24f8` | edcmd48_setGlobalEqOn | H | sync {0x3f bool}: setting 0xcb (Global EQ on/off); nil |
| `0x280f255c` | edcmd28_setBlock | H | sync {0x62 pos, 0x64 record}: sets the block (model + params); split models 0x100-0x102/0x233 at pos n*20+10 set the split type; rechecks the block's favourite link ... |
| `0x280f26b0` | edcmd29_setBlockEnabled | H | sync {0x62 pos (default selected), 0x3b bool (default toggle)}: HelixCore bypass set; reply nil or error |
| `0x280f27e4` | edcmd4e_setSelectedBlock | H | sync {0x62 pos, 0x1a half}: 0x281043ec(pos, half) sets the selected block and dual-block half (half > 1 -> 0), posts event 0x1303; nil |
| `0x280f2b50` | edcmd21_getSwitchData | H | sync {0x66 n 1..13}: reply {0x66 n-1 (0-based), 0x41 momentary, 0x6d label or nil, 0x42 colour or nil, 0x43 nodes or nil} |
| `0x280f2be0` | edcmd22_setSwitchData | H | sync: writes ctx+0x14 into switch n-1 with 0x280f9d30 (which expects the 0x21 switch layout, not the node layout the validator fills: the two do not match); refresh; nil |
| `0x280f2c3c` | edcmd23_clearFootswitch | H | sync {0x66 n}: footswitch n-1: removes its 8 stomp assignments, clears its label/customisation fields, clears Command Center slot n+5; reply nil |
| `0x280f2c78` | edcmd31_ccSetSlot | H | sync {0x18 slot, 0x4d type, 0x4e values / 0x51 value}: sets the slot's message type and values (0x2809faa8), refreshes; reply nil |
| `0x280f2cbc` | edcmd32_ccClearSlot | H | sync {0x18 slot}: clears the slot (type none), focuses the CC view on it; reply nil |
| `0x280f2d00` | edcmd44_ccSetValue | H | sync {0x18 slot, 0x4d type (must equal the slot's, else -30), 0x1c value index, 0x51 value}: 0x280a170c sets that value (clamped by type); nil |
| `0x280f2d9c` | edcmd5c_5f_ccClipboard | H | sync, by cmd id: 0x5c copy all CC slots to the clipboard; 0x5d paste all; 0x5e {0x18} copy one slot; 0x5f {0x18} paste into slot (no-op if the clipboard holds 'all') ... |
| `0x280f2e48` | edcmd38_assignBlockToSwitch | H | sync {0x66 fs 0-based, 0x62/0x18 pos}: fsStomp_assignBlockBypass(model, fs, pos, 1) (moves it from any other switch; -31 full / looper on FS12); refresh; nil |
| `0x280f2eac` | edcmd39_unassignBlockFromSwitch | H | sync {0x66 fs, 0x62/0x18 pos}: finds the switch holding the block (0x280bd8a8); removes the node only if it is that switch; nil always |
| `0x280f2f08` | edcmd3a_setSwitchMomentary | H | sync {0x66 fs, 0x41 0/1}: 0x280be1c8 sets slot+8, tells Command Center slot fs+6, marks preset changed; nil |
| `0x280f2f48` | edcmd3b_setSwitchLabel | H | sync {0x66 fs, 0x6d fixstr <=16 chars}: custom label text + label flag 1; nil |
| `0x280f2f88` | edcmd3c_clearSwitchLabel | H | sync {0x66 fs}: label flag 0 (auto label again); nil |
| `0x280f2fb8` | edcmd3d_setSwitchColour | H | sync {0x66 fs, 0x42 colour 0..11}: custom colour + colour flag 1; nil |
| `0x280f2ff8` | edcmd3e_clearSwitchColour | H | sync {0x66 fs}: colour flag 0 (auto colour); nil |
| `0x280f32fc` | edcmd53_54_blockClipboard | H | sync, by id: 0x53 copies the element at pos into core+0x50ec (0x28139548); 0x54 pastes it to pos (0x281395e0) and refreshes; nil |
| `0x280f337c` | edcmd56_setAllGlobals | H | async: collects the str16 pieces, applies the 0x55-format map (0x280fad4c, source 5); -116 while flag 0x2818f838 != 1; completion 0/nil or 0xff {0x6f} |
| `0x280f3480` | edcmd57_reset | H | 0x28114d88(value) |
| `0x280f348c` | edcmd79_bootRequest | H | sync {0x3f u16}: non-zero writes the persistent boot request (0x28110b60; used at the next restart, no restart now); 0 or no key deletes it (0x28110c1c); nil. Corrects ... |
| `0x280f34ec` | edcmd58_selectSnapshot | H | sync {0x5c}: snapshotModel select; reply nil or error |
| `0x280f3570` | edcmd59_renameSnapshot | H | sync {0x5c, 0x6d}: sets the snapshot name; reply nil |
| `0x280f35e8` | edcmd5a_5b_snapshotCopyPaste | H | sync, no params: 0x5a copies the current snapshot to the clipboard (+0x16dc); 0x5b pastes it into the current snapshot and re-selects it; reply nil |
| `0x280f364c` | edcmd15_setEditBuffer | H | async: collects the str16 pieces, runs 28104584, then sends the completion; HX Edit waits for the whole rebuild |
| `0x280f372c` | edcmd76_applyFavoriteToBlock | H | sync {0x76 idx, 0x62 pos}: loads favourite idx into the block at pos (model must be available else -19), links block->favourite, restores the favourite's footswitch and ... |
| `0x280f3780` | edcmd77_saveBlockAsFavorite | H | sync {0x76 idx, 0x62 pos, \[0x6d name\], \[0x1f insert\]}: captures the block (0x122-B record) plus its footswitch and up to 2 controller assignments into favourite idx ... |
| `0x280f3814` | edcmd_blockRecordGetSet | H | (was edcmd_paramCommon L) body of 0x1a/0x2d (get) and 0x1b/0x27 (set): set path writes the element record via 0x28147dc8, for kind 6/7 first substituting the stored user ... |
| `0x280f39c0` | edcmd1b_27_setBlockRecord | H | sync {0x62 pos, 0x63 record}: set element (see 0x280f3814); ids 0x1b and 0x27 are the same entry |
| `0x280f39d8` | edcmd1a_2d_getBlockRecord | H | sync {0x62 pos}: reply {0x0d pos, 0x18 block record} or nil if empty; ids 0x1a and 0x2d are the same entry |
| `0x280f39f0` | edcmd2b_moveBlock | H | also 0x33 |
| `0x280f3a98` | edcmd16_getEditBuffer | H | editor 0x16 (not in the Ghidra export): same container into the 0x5000 buffer 0x280fba30, writer 0x280fdb94 or 0x280fdc74 with the other DSP's records from the stored ... |
| `0x280f3cbc` | edcmd4a_setGlobalEqParam | H | sync {0x76 i, 0x77 v}: sets setting 0xbe+i (raw id when i >= 14); refresh; nil |
| `0x280f3d2c` | edcmd43_ccSetSlot | H | same code as 0x31: {0x18 slot, 0x4d type, 0x4e values / 0x51 value}: 0x2809faa8; nil |
| `0x280f3e04` | edcmd65_getVariaxModelName | H | sync, no params: reply {0x6d: text of setting 0x2d 'Preset Variax Model' (<=16 chars)} |
| `0x280f3ec4` | edcmd64_variaxInfo | H | sync, no params: reply {0x66: 0 no Variax, 1 Variax + setting 0x4e == 0, 2 Variax + setting 0x4e != 0} |
| `0x280f3f8c` | edcmd18_getGlobal | H | sync {0x76 id}: reply {0x76 id (u16), 0x77 value} |
| `0x280f4054` | edcmd4c_getGlobalEq | H | sync, no params: {0x3f on (0xcb), 0x37 array of 13 values = settings 0xbe..0xca} |
| `0x280f4150` | edcmd4d_resetGlobalEq | H | sync: resets settings 0xbe..0xcb to defaults, then replies as 0x4c |
| `0x280f41b0` | edcmd49_getGlobalEqParam | H | sync {0x76 i}: reply {0x76 i, 0x77 setting 0xbe+i (raw id when i >= 14), 0x3f Global EQ on} |
| `0x280f42f0` | edcmd55_getAllGlobals | H | sync, no params: reply result = one str holding {0: ids 0x96..0xa4, 1: 0xbe..0xcb, 2: 0..0x88, 3: 11 model-list records, 4: 0xfa..0x17d}, each an array of {id: value} ... |
| `0x280f4730` | edcmd4b_resetSetGlobalEqParam | H | function created: sync {0x76 i, 0x77 v}: resets 0xbe+i to default (0x28150930) then sets v; replies like 0x49 |
| `0x280f48bc` | edcmd30_ccGetSlot | H | sync {0x18 slot}: reply {0x18 slot, 0x4d type, 0x4e \[value bytes\]} |
| `0x280f4a34` | edcmd34_nudgeBlockLeft | H | sync {0x4b pos, 0x4c (only for the changed-mark)}: moves the block at pos to pos-1 (0x28139144, exchange with the neighbour); reply nil |
| `0x280f4acc` | edcmd35_nudgeBlockRight | H | as 0x34 but to pos+1 (0x28138f94) |
| `0x280f4b64` | edcmd1e_setParam | H | (was edcmd1e_paramQuery L) sync: helixCore_setParam(preset, pos, {model sel, index, model-param flag}, value); reply {0x62, 0x1d, 0x1a (1 unless sel -2), 0x1c (one ... |
| `0x280f4d54` | edcmd17_getCurrentPreset | H | sync: setlist, preset, name, ..., key 0x53 = \[cost total of DSP 0 (flow+0xA88, 1500 + blocks), literal 0\]; the cost is read under dsp_model_lock |
| `0x280f5914` | edCmds_registerGlobals48_4d | H | registers 0x48..0x4D with validator 0x280f71a8 |
| `0x280f5e34` | edval_loadPreset | H | {0x6b,0x6c} |
| `0x280f5f54` | edval_getGlobal | H | params must be exactly fixmap 1 {0x76 id}; id < 0x17e -> ctx+0x10 else -3; any other shape returns 0 leaving id 0 |
| `0x280f5fbc` | edval_setGlobal | H | fixmap 2 required: 0x76 id (< 0x17e) -> +0x10, 0x77 bool/int/float -> typed +0x14; both required (-3); the jump table on ids 0x0e..0x1e only reloads the same id |
| `0x280f6168` | edval_blockPos | H | (was edval_blockId {0x1a} L) 0x62 pos -> ctx+0x10; 0x1a 0/1 -> +0x14 (default 0; at pos 19 1 when the core's element state is 2); other keys -3. Used by 0x1a 0x1c 0x2d ... |
| `0x280f6278` | edval_blockRecord | H | (was edval_paramValue {0x62,0x63} L) 0x62 pos -> +0x10; 0x1a -> +0x14; 0x63 block record -> +0x18 (0x28101080: key 0x13 kind -> +0, key 0x1c u32 -> +1, key 0x14 body -> ... |
| `0x280f63a4` | edval_setBlock | H | validator of 0x28: 0x62 pos -> ctx+0x10; 0x64 block record -> +0x14 (type +0x14, model u32 +0x15) |
| `0x280f6478` | edval_blockEnable | H | validator of 0x29/0x66: 0x62 pos -> ctx+0x10 (default selected block); 0x3b true/false -> +0x14 (default = !current enabled) |
| `0x280f6598` | edval_pathEnd | H | validator of 0x2a: 0x62 pos -> ctx+0x10; 0x33 -> +0x14; 0x34 -> +0x15 (the other cleared) |
| `0x280f6694` | edval_setParam | H | (was edval_paramQuery L) 0x62 pos -> +0x10; 0x1a 0 -> +0x14=-2, 1 -> -3 (else -3 err); 0x1c u32 -> +0x18; 0x1d bool only -> +0x1c (true 0, false 1); 0x77 ... |
| `0x280f689c` | edval_footswitchNum | H | validator of 0x21/0x23: params {0x66: n} with n 1..13 -> ctx+0x10 (else -3); no map -> 0 |
| `0x280f6900` | edval_switchData | H | 0x66 n (1..13 else -3) -> +0x10; 0x46 -> parsed by 0x280c11b8 into ctx+0x14 (needs 0x66 first); other keys -3 |
| `0x280f69fc` | edval_blockMove | H | {0x4b from,0x4c to} |
| `0x280f6ad0` | edval_footswitchOps | H | (see the note) |
| `0x280f6cb0` | edval_commandCenter | H | 0x18 slot -> ctx+0x10 (<24); 0x4d message type -> +0x11 (<22); 0x4e array of byte values -> count +0x12, bytes +0x13..; 0x51 single value -> +0x13; 0x1c -> +0x18 ... |
| `0x280f6e54` | edval_controller | H | created function; defaults kind(+0x10)=2, target(+0x14)=-1. 0x18/0x62 target pos -> +0x14; 0x1a -> +0x24 and +0x18=-2/-3; 0x1c param -> +0x1c, kind 0; 0x5e u16 id -> ... |
| `0x280f71a8` | edval_globalEq | H | (was edval_globals48 L) validator of 0x48-0x4d: 0x76 -> +0x10 (one byte), 0x77 -> +0x14 typed value, 0x3f -> +0x1c; other keys -3 |
| `0x280f73f8` | edval_blockPosDefault1 | H | (was edval_cmd53 L) 0x62 or 0x18 pos -> +0x10, default 1; other keys -3; for 0x53/0x54 |
| `0x280f74c4` | edval_globalsBlob | H | fixmap 1 {0x6e str16} only: length -> +0x10, data offset -> +0x12; anything else -3 |
| `0x280f75dc` | edval_u16_3f | H | {0x3f: u16} |
| `0x280f76a0` | edval_snapshot | H | 0x5c snapshot -> ctx+0x10 (<8 else -3); 0x6d str -> copied to +0x14 (17 B); 0x42 -> +0x25 (0..11 else -3) |
| `0x280f77fc` | edval_noParams | H | movs r0,#0; bx lr (also 0x280f0e80, 0x280f20d0) |
| `0x280f7800` | edval_setEditBuffer | H | {0x6e str16} |
| `0x280f7918` | edval_favoriteBlock | H | 0x76 favourite idx -> ctx+0x10; 0x62 block position -> +0x14; 0x1f -> +0x1a insert flag; 0x6d fixstr name (offset +0x18, must be last) |
| `0x280f7a5c` | usbServiceTable_get | H | returns 0x280f7a64 |
| `0x280f7a64` | g_usbServiceTable | H | 7 x {handler,openHook,buf,bufsize,port}; svc 2 librarian, 4 notify, 6 editor |
| `0x280f8c50` | mp_writeCString | H | NUL-terminated str: fixstr if len+1<32 else str16 |
| `0x280f9260` | stompSerializer_switch | H | 0x21 reply builder: node {0x3b on, 0x44 type, 0x42 RGB int, 0x45 target}; target {0x6d} / {0x6d,0x62,0x1d,0x1a,0x1c,0x78{...}} / type 4 {0x6d,0x62,0x5e,0x78} |
| `0x280f9d30` | fsStomp_writeSwitchRecord | H | (model, fs, rec): momentary +0, label flag +1, label +2, colour flag +0x13, colour +0x14, count +0x15, nodes at +0x18 step 0x3c -> slot and node list |
| `0x280fad4c` | globalSerializer_applyAll | H | parses {set 0..4: \[{id: value}...\]} and sets each (set 0 reset first, 0x28150f48); same sets as 0x55 |
| `0x281043ec` | select_block | H | (pos, row): stores the selection and posts preset-manager message {3, 0x13, new pos, old pos, row, old row} |
| `0x28109f84` | msgRouter_rxTask | H | splits a transfer into messages (pad 4), routes by dst/mask |
| `0x2810a258` | msgRouter_lookup | H | {addr,mask,port}: narrowest mask wins |
| `0x2810a3e8` | msgHdr_unpack | H | w0=type<<28/ver<<26/len, w1=src/dst<<16 |
| `0x2810a404` | msgHdr_pack | H | inverse of msgHdr_unpack |
| `0x2810f3cc` | bulkUsb_onIpcRx | H | M4; no Ghidra function; reads payload, calls usbLink_rx |
| `0x2810f45c` | bulkUsb_send | H | M4; ipc_send(3,0,min(len,0x200),data) |
| `0x2810f4c8` | bulkUsb_init | H | M4; registers IPC channel 3, sizes 0x200 |
| `0x2810f68c` | ecomUsb_onIpcRx | H | M4; channel-2 handler |
| `0x2810f944` | ecomUsb_init | H | M4; IPC channel 2 (USB control/ecom events) |
| `0x2810f9c4` | ipc_rxTask | H | M4; reads IPC headers, dispatches channel 0..5 |
| `0x2810fa28` | ipc_registerChannel | H | M4; (chan<6, {fn,ctx}) |
| `0x2810fac4` | ipc_send | H | M4; (chan,type,len,data) |
| `0x28110994` | usbLink_rx | H | M4; queues one USB transfer to MsgRouter |
| `0x28139548` | helixCore_copyToClipboard | H | (preset, pos): reads the element record (0x2813f9ec) into the core's clipboard core+0x50ec (0x122 B) |
| `0x281395e0` | helixCore_pasteFromClipboard | H | (preset, pos): kind must fit (-303); empty clipboard (kind 8) goes to 0x2814477c instead (removes the element: inferred, M); else applies the record (0x28144f50) and ... |
| `0x2813e2e4` | helixCore_posToElement | H | position -> {kind, index}: 0/20 input (0), 9/29 output (1), 10/30 split (2), 19/39 merge (3), others block (6, index) |
| `0x2814bc04` | core_favLinksInsert | H | walks the 32 core blocks (0x54 B, link at +0x64): link==a -> b, links >= b +1 |
| `0x2814bc38` | core_favLinksAfterDelete | H | links > idx decremented |
| `0x2814bc60` | core_favLinksClear | H | links == idx set to -1 |
| `0x28150930` | setting_resetToDefault | H | (core,id,src) writes a setting's stored default (main, 0x96, 0xbe and 0xfa stores) |
| `0x281931c0` | g_irStore | H | user IR rJFS store |
| `0x281c927c` | g_usbCmdTable | H | (see the note) |
| `0x281d2644` | g_irImportState | H | +0 state,+8 slot,+0x60 total,+0x64 received,+0x68 header image,+0x268 seq |
