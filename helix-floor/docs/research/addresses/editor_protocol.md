# Address index: Editor (USB) protocol

Every **high-confidence** address found for this part of firmware 3.80.0 ([editor_protocol.md](../editor_protocol.md) explain it). An index from the mapping and verification passes of 2026-12-01, **not re-checked entry by entry**: use it to find things, and verify an entry before you build on it. Names are ours (see the [index](../README.md)).

| Address | Name | | What |
|---|---|---|---|
| `0x20002f98` | m0ipc_send | H | M0; {u16 chan,u16 type,u32 len}+data into the shared ring |
| `0x200037e0` | usbBulk_outTask | H | M0; reads bulk OUT bytes, forwards to the M4 with ipc_send(3,0,len,buf) |
| `0x20003844` | usbBulk_onIpcTx | H | M0; channel-3 callback: M4 data -> bulk IN 0x81 |
| `0x2000388c` | usbBulk_init | H | M0; struct 0x200081a0: IPC chan 3, IN 0x81, OUT 0x01, 512-B packets |
| `0x280a34c0` | ccModel_typeAllowed | H | slot 0-5: types 0,8,0x12-0x14 + table; 6-18 (footswitches 1-13): 0,1,2,4,5 + table; 19-23: 0,3,10 |
| `0x280a80fc` | ctrl_findParam | H | (model, block, half, -, param, flag, &idx) -> entry ptr of a kind-0 assignment or 0; 0x280a8184 same for setting id, 0x280a81e8 / 0x280a8254 for bypass (non-MIDI / MIDI) |
| `0x280a8184` | ctlModel_findById | H | kind 1, u16 id at +0x30 |
| `0x280a81e8` | ctlModel_findBypass | H | kind 2, controller type != 0x12, pos |
| `0x280a8254` | ctlModel_findBypass12 | H | kind 2, controller type == 0x12, pos |
| `0x280b1d30` | favoritesModel_fromBlock | H | (model, pos, name, idx, overwrite): block + footswitch + controller assignments -> favourite |
| `0x280b1ed8` | favoritesModel_delete | H | (model, idx): delete + shift + save; -46 out of range |
| `0x280b1f94` | favoritesModel_rename | H | (model, idx, name): 17-B name copy + save |
| `0x280b200c` | favoritesModel_swap | H | (model, a, b): exchange + save; -46 out of range |
| `0x280b2af4` | favoritesModel_store | H | (model, record, name, idx, overwrite): store/insert/append a 0x150-B favourite and save the 0xa808-B file |
| `0x280b2c54` | favoritesModel_applyToBlock | H | (model, idx, pos): set the block from the favourite, link, restore assignments |
| `0x280e9014` | appEditServer_selectService | H | svc=body\[0\] (<=6), calls the open hook or echoes svc |
| `0x280e9080` | appEditServer_start | H | stream port 0xED server (editor) |
| `0x280e916c` | svc5_handler | H | returns the length: later service-5 data is consumed and ignored |
| `0x280e9174` | svc5_identityOpen | H | service 5 open hook: only svc 5; reply 24 B {u8 5, 'P21\0', 0..., u32 *(0x282c5808) @+0xc, u32 0x03800020 @+0x10, u32 0x07d01f5e @+0x14} |
| `0x280e927c` | msgPortMux_start | H | stream port 0xEF server (librarian/updater/identity) |
| `0x280e9374` | svc3_openHook | H | service 3 (updater) open hook: only svc 3, else -3 |
| `0x280e9480` | reqPool_allocJob | H | 0x48-B jobs: +8 stream,+0xC len,+0x18 cmd,+0x20 buf,+0x24 fn,+0x30 ctx |
| `0x280e971c` | reqPool_allocBuffer | H | 1..32 x 512-B blocks from a 16 KB pool |
| `0x280e973c` | reqPool_freeBuffer | H | frees the job buffer |
| `0x280e9888` | usbRequests_workerTask | H | job->fn(job, job->ctx) |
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
| `0x280ee1ec` | usbSvc_cmdBeginSession | H | pseudo-cmd 0xFF: exclusive mode (svc2->1, svc6->2) |
| `0x280ee2a8` | usbSvc_dispatch | H | hf_usbServiceMessageHandler.c; parse {0x66,0x64,0x65}, validator->sync/async; no Ghidra function |
| `0x280ee594` | libCmds_registerAll | H | inits 0x280f0528 + librarian ids; repo trampoline site |
| `0x280ee62c` | libcmd11_ping | H | created; requires {0x52: x} (validator 0x280f0d84, else -3); reply ok nil |
| `0x280ee6f0` | mpBuf_append | H | bounded buffer writer used by the reply builders |
| `0x280ee718` | libcmd01_getPresetNames | H | hx_ctl CMD_LIB_PRESET_LIST |
| `0x280ee914` | libcmd0e_getSetlistFileTags | H | sync {0x6b/0x7e setlist}: reads the setlist file (<=0x1e03 B else -42) and replies array16(128) of {file index: change tag u32 (rjfs_fileTag) or nil when the file is ... |
| `0x280eed28` | libcmd10_clearPreset | H | sync {0x6b,0x6c}: deletes the slot's file in the preset, raw and marketplace stores, names the slot 'New Preset', rewrites the setlist; -21 if the slot has no file ... |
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
| `0x280f07d4` | libval_modelList | H | 0x40 -> ctx+0x10 u16; 0x69 -> +0x12 (0x341 for 0x6e); 0x6a -> +0x136; 0x63 block record -> +0x14 (0x6e only, else -3) |
| `0x280f0924` | libval_irSlot | H | {0x70 slot<128 -> ctx+0x10, 0x65 -> ctx+0x12} |
| `0x280f0aac` | libval_presetFile | H | {0x6b,0x6c,0x6d fixstr,0x6e str16,0x7b,0x7c,0x7d} |
| `0x280f0d84` | libval_cmd11 | H | 0x52 -> ctx+0x10, required |
| `0x280f0e84` | libval_setlistQuery | H | (see the note) |
| `0x280f16d4` | libval_renameIR | H | {0x70,0x6d (cut at 64)} |
| `0x280f1898` | libval_listIR | H | {0x65 optional} |
| `0x280f1968` | libval_position | H | created; map <=5 keys: 0x6b (<setlists) or 0x7e -> ctx+0x10; 0x6c (<128) or 0x76 -> +0x14; 0x65 -> +0x18; both halves required (-3) |
| `0x280f1dc0` | libval_presetPair | H | fixmap 3 only: 0x6b -> ctx+0x10 and +0x18; first 0x6c -> +0x14, second 0x6c -> +0x1c; all three required |
| `0x280f1f84` | libval_setlist | H | validator of 0x67: {0x6b setlist < count} required |
| `0x280f2114` | libval_favorite | H | keys 0x76 or 0x4b -> ctx+0x10 index; 0x4c -> +0x14 second index; 0x22 -> favourite record (0x150 B) parsed into +0x18; 0x1f -> +0x16a insert flag; 0x6d fixstr name ... |
| `0x280f228c` | edCmds_registerAll | H | editor ids (0x280f4fe4..0x280f5dbc, 0x280f5914) |
| `0x280f23e0` | edcmd14_loadPreset | H | async |
| `0x280f255c` | edcmd28_setBlock | H | sync {0x62 pos, 0x64 record}: sets the block (model + params); split models 0x100-0x102/0x233 at pos n*20+10 set the split type; rechecks the block's favourite link ... |
| `0x280f26b0` | edcmd29_setBlockEnabled | H | sync {0x62 pos (default selected), 0x3b bool (default toggle)}: HelixCore bypass set; reply nil or error |
| `0x280f2c3c` | edcmd23_clearFootswitch | H | sync {0x66 n}: footswitch n-1: removes its 8 stomp assignments, clears its label/customisation fields, clears Command Center slot n+5; reply nil |
| `0x280f2c78` | edcmd31_ccSetSlot | H | sync {0x18 slot, 0x4d type, 0x4e values / 0x51 value}: sets the slot's message type and values (0x2809faa8), refreshes; reply nil |
| `0x280f2cbc` | edcmd32_ccClearSlot | H | sync {0x18 slot}: clears the slot (type none), focuses the CC view on it; reply nil |
| `0x280f2d9c` | edcmd5c_5f_ccClipboard | H | sync, by cmd id: 0x5c copy all CC slots to the clipboard; 0x5d paste all; 0x5e {0x18} copy one slot; 0x5f {0x18} paste into slot (no-op if the clipboard holds 'all') ... |
| `0x280f3480` | edcmd57_reset | H | 0x28114d88(value) |
| `0x280f34ec` | edcmd58_selectSnapshot | H | sync {0x5c}: snapshotModel select; reply nil or error |
| `0x280f3570` | edcmd59_renameSnapshot | H | sync {0x5c, 0x6d}: sets the snapshot name; reply nil |
| `0x280f35e8` | edcmd5a_5b_snapshotCopyPaste | H | sync, no params: 0x5a copies the current snapshot to the clipboard (+0x16dc); 0x5b pastes it into the current snapshot and re-selects it; reply nil |
| `0x280f364c` | edcmd15_setEditBuffer | H | async; accumulates str16 blob |
| `0x280f372c` | edcmd76_applyFavoriteToBlock | H | sync {0x76 idx, 0x62 pos}: loads favourite idx into the block at pos (model must be available else -19), links block->favourite, restores the favourite's footswitch and ... |
| `0x280f3780` | edcmd77_saveBlockAsFavorite | H | sync {0x76 idx, 0x62 pos, \[0x6d name\], \[0x1f insert\]}: captures the block (0x122-B record) plus its footswitch and up to 2 controller assignments into favourite idx ... |
| `0x280f39f0` | edcmd2b_moveBlock | H | also 0x33 |
| `0x280f3a98` | edcmd16_getEditBuffer | H | no Ghidra function |
| `0x280f3e04` | edcmd65_getVariaxModelName | H | sync, no params: reply {0x6d: text of setting 0x2d 'Preset Variax Model' (<=16 chars)} |
| `0x280f3ec4` | edcmd64_variaxInfo | H | sync, no params: reply {0x66: 0 no Variax, 1 Variax + setting 0x4e == 0, 2 Variax + setting 0x4e != 0} |
| `0x280f48bc` | edcmd30_ccGetSlot | H | sync {0x18 slot}: reply {0x18 slot, 0x4d type, 0x4e \[value bytes\]} |
| `0x280f4a34` | edcmd34_nudgeBlockLeft | H | sync {0x4b pos, 0x4c (only for the changed-mark)}: moves the block at pos to pos-1 (0x28139144, exchange with the neighbour); reply nil |
| `0x280f4acc` | edcmd35_nudgeBlockRight | H | as 0x34 but to pos+1 (0x28138f94) |
| `0x280f4d54` | edcmd17_getCurrentPreset | H | {0x6b,0x6c,0x6d,...} |
| `0x280f5914` | edCmds_registerGlobals48_4d | H | registers 0x48..0x4D with validator 0x280f71a8 |
| `0x280f5e34` | edval_loadPreset | H | {0x6b,0x6c} |
| `0x280f6168` | edval_blockPos | H | 0x62 pos -> ctx+0x10; 0x1a -> +0x14 (default 0; 1 for pos 19 when the DSP path state is 2) |
| `0x280f63a4` | edval_setBlock | H | validator of 0x28: 0x62 pos -> ctx+0x10; 0x64 block record -> +0x14 (type +0x14, model u32 +0x15) |
| `0x280f6478` | edval_blockEnable | H | validator of 0x29/0x66: 0x62 pos -> ctx+0x10 (default selected block); 0x3b true/false -> +0x14 (default = !current enabled) |
| `0x280f6598` | edval_pathEnd | H | validator of 0x2a: 0x62 pos -> ctx+0x10; 0x33 -> +0x14; 0x34 -> +0x15 (the other cleared) |
| `0x280f689c` | edval_footswitchNum | H | validator of 0x21/0x23: params {0x66: n} with n 1..13 -> ctx+0x10 (else -3); no map -> 0 |
| `0x280f69fc` | edval_blockMove | H | {0x4b from,0x4c to} |
| `0x280f6cb0` | edval_commandCenter | H | 0x18 slot -> ctx+0x10 (<24); 0x4d message type -> +0x11 (<22); 0x4e array of byte values -> count +0x12, bytes +0x13..; 0x51 single value -> +0x13; 0x1c -> +0x18 ... |
| `0x280f6e54` | edval_controller | H | created function; defaults kind(+0x10)=2, target(+0x14)=-1. 0x18/0x62 target pos -> +0x14; 0x1a -> +0x24 and +0x18=-2/-3; 0x1c param -> +0x1c, kind 0; 0x5e u16 id -> ... |
| `0x280f75dc` | edval_u16_3f | H | {0x3f: u16} |
| `0x280f76a0` | edval_snapshot | H | 0x5c snapshot -> ctx+0x10 (<8 else -3); 0x6d str -> copied to +0x14 (17 B); 0x42 -> +0x25 (0..11 else -3) |
| `0x280f77fc` | edval_noParams | H | movs r0,#0; bx lr (also 0x280f0e80, 0x280f20d0) |
| `0x280f7800` | edval_setEditBuffer | H | {0x6e str16} |
| `0x280f7918` | edval_favoriteBlock | H | 0x76 favourite idx -> ctx+0x10; 0x62 block position -> +0x14; 0x1f -> +0x1a insert flag; 0x6d fixstr name (offset +0x18, must be last) |
| `0x280f7a5c` | usbServiceTable_get | H | returns 0x280f7a64 |
| `0x280f7a64` | g_usbServiceTable | H | 7 x {handler,openHook,buf,bufsize,port}; svc 2 librarian, 4 notify, 6 editor |
| `0x280f8c50` | mp_writeCString | H | NUL-terminated str: fixstr if len+1<32 else str16 |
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
| `0x2814bc04` | core_favLinksInsert | H | walks the 32 core blocks (0x54 B, link at +0x64): link==a -> b, links >= b +1 |
| `0x2814bc38` | core_favLinksAfterDelete | H | links > idx decremented |
| `0x2814bc60` | core_favLinksClear | H | links == idx set to -1 |
| `0x281931c0` | g_irStore | H | user IR rJFS store |
| `0x281c927c` | g_usbCmdTable | H | (see the note) |
| `0x281d2644` | g_irImportState | H | +0 state,+8 slot,+0x60 total,+0x64 received,+0x68 header image,+0x268 seq |
