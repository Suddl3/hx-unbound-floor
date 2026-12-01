# Address index: Editor (USB) protocol

Every **high-confidence** address found for this part of firmware 3.80.0 ([editor_protocol.md](../editor_protocol.md) is the note). An index from one mapping pass of the main program, **not re-checked entry by entry**: use it to find things, and verify an entry before you build on it. Names are ours (see the [index](../README.md)).

| Address | Name | | What |
|---|---|---|---|
| `0x20002f98` | m0ipc_send | H | M0; {u16 chan,u16 type,u32 len}+data into the shared ring |
| `0x200037e0` | usbBulk_outTask | H | M0; reads bulk OUT bytes, forwards to the M4 with ipc_send(3,0,len,buf) |
| `0x20003844` | usbBulk_onIpcTx | H | M0; channel-3 callback: M4 data -> bulk IN 0x81 |
| `0x2000388c` | usbBulk_init | H | M0; struct 0x200081a0: IPC chan 3, IN 0x81, OUT 0x01, 512-B packets |
| `0x2809b738` | irStore_get | H | returns 0x281931c0 |
| `0x2809b740` | ir_slotCount | H | 0x80 |
| `0x2809b74c` | ir_dataOffset | H | 0x200 |
| `0x2809b790` | ir_metaSet | H | (slot, header) |
| `0x2809b824` | ir_clearAll | H | 0xF1 to all slots + store format |
| `0x2809b918` | ir_lengthClassSamples | H | {0x200,0x400,0x800}[class] |
| `0x2809b92c` | ir_metaPtr | H | pointer to the meta entry |
| `0x2809b958` | ir_getHeader | H | copies 0x6C B |
| `0x2809b98c` | ir_rename | H | header +8, rewrite at offset 0, event 0x801 |
| `0x2809ba84` | ir_metaByIndex1 | H | 1-based |
| `0x2809baa0` | ir_findByName | H | -> 1-based or -1 |
| `0x2809bb74` | ir_delete | H | both stores, DSP msg 0xF1 {2,slot} |
| `0x2809be54` | ir_sendToDsps | H | (known) msg 0xF0, slot<=127 |
| `0x2809bf18` | ir_storeWrite | H | (slot, header, data): checksum, data at 0x200, header at 0 |
| `0x280e9014` | appEditServer_selectService | H | svc=body[0] (<=6), calls the open hook or echoes svc |
| `0x280e9080` | appEditServer_start | H | stream port 0xED server (editor) |
| `0x280e927c` | msgPortMux_start | H | stream port 0xEF server (librarian/updater/identity) |
| `0x280e9480` | reqPool_allocJob | H | 0x48-B jobs: +8 stream,+0xC len,+0x18 cmd,+0x20 buf,+0x24 fn,+0x30 ctx |
| `0x280e971c` | reqPool_allocBuffer | H | 1..32 x 512-B blocks from a 16 KB pool |
| `0x280e973c` | reqPool_freeBuffer | H | frees the job buffer |
| `0x280e9888` | usbRequests_workerTask | H | job->fn(job, job->ctx) |
| `0x280e99d8` | bandstationMsgServer_sendReply | H | (stream,data,len): header {0,svc,len}+data under the stream lock |
| `0x280e9a78` | bandstationMsgServer_sendTyped | H | same with an explicit header type (echo/refuse) |
| `0x280e9b3c` | bandstationMsgServer_session | H | select service, then read {u16 type,u16 svc,u32 len}+body in bufsize pieces, call svc handler |
| `0x280e9e10` | bandstationMsgServer_task | H | accept loop, then session |
| `0x280eb450` | usbRequests_init | H | Requests worker |
| `0x280eb478` | usbNotify_queue | H | queue to the notify sender |
| `0x280eb49c` | usbRequests_allocJob | H | -> 0x280e9480(pool,stream,len,0,asyncFn,0) |
| `0x280eb4fc` | usbRequests_queueJob | H | queue to the worker |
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
| `0x280ee19c` | usbCmd_register | H | (id<0x7c, {validator,sync,async}) -> table+id*20+4 |
| `0x280ee1ec` | usbSvc_cmdBeginSession | H | pseudo-cmd 0xFF: exclusive mode (svc2->1, svc6->2) |
| `0x280ee2a8` | usbSvc_dispatch | H | hf_usbServiceMessageHandler.c; parse {0x66,0x64,0x65}, validator->sync/async; no Ghidra function |
| `0x280ee594` | libCmds_registerAll | H | inits 0x280f0528 + librarian ids; repo trampoline site |
| `0x280ee6f0` | mpBuf_append | H | bounded buffer writer used by the reply builders |
| `0x280ee718` | libcmd01_getPresetNames | H | hx_ctl CMD_LIB_PRESET_LIST |
| `0x280eea2c` | libcmd09_importIR | H | async; accumulates, then 0x2809bf18 |
| `0x280eebc0` | libcmd0a_renameIR | H | async; 0x2809b98c |
| `0x280eec0c` | libcmd0b_exportIRData | H | streams the file from 0x200 |
| `0x280eece4` | libcmd0f_deleteIR | H | 0x2809bb74 |
| `0x280efa7c` | libcmd0d_listIRs | H | array {0x70,0x6d,0x7b,0x7c,0x7d,0x68} |
| `0x280efd30` | libcmd0c_getIRInfo | H | {0x70,0x71,0x6d,0x72,0x73,0x7b,0x7c,0x7d} |
| `0x280f0924` | libval_irSlot | H | {0x70 slot<128 -> ctx+0x10, 0x65 -> ctx+0x12} |
| `0x280f0aac` | libval_presetFile | H | {0x6b,0x6c,0x6d fixstr,0x6e str16,0x7b,0x7c,0x7d} |
| `0x280f12fc` | libval_importIR | H | {0x70,0x6d,0x6e str16,0x71,0x72,0x73[,0x7b,0x7c,0x7d]} |
| `0x280f16d4` | libval_renameIR | H | {0x70,0x6d (cut at 64)} |
| `0x280f1898` | libval_listIR | H | {0x65 optional} |
| `0x280f228c` | edCmds_registerAll | H | editor ids (0x280f4fe4..0x280f5dbc, 0x280f5914) |
| `0x280f23e0` | edcmd14_loadPreset | H | async |
| `0x280f3480` | edcmd57_reset | H | 0x28114d88(value) |
| `0x280f364c` | edcmd15_setEditBuffer | H | async; accumulates str16 blob |
| `0x280f39f0` | edcmd2b_moveBlock | H | also 0x33 |
| `0x280f3a98` | edcmd16_getEditBuffer | H | no Ghidra function |
| `0x280f4d54` | edcmd17_getCurrentPreset | H | {0x6b,0x6c,0x6d,...} |
| `0x280f5914` | edCmds_registerGlobals48_4d | H | registers 0x48..0x4D with validator 0x280f71a8 |
| `0x280f5e34` | edval_loadPreset | H | {0x6b,0x6c} |
| `0x280f69fc` | edval_blockMove | H | {0x4b from,0x4c to} |
| `0x280f75dc` | edval_u16_3f | H | {0x3f: u16} |
| `0x280f77fc` | edval_noParams | H | movs r0,#0; bx lr (also 0x280f0e80, 0x280f20d0) |
| `0x280f7800` | edval_setEditBuffer | H | {0x6e str16} |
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
| `0x2818f8c0` | g_irMeta | H | 128 x 0x70: header 0x6C (+8 name[64], +0x49 hash[33]) + size |
| `0x281931c0` | g_irStore | H | user IR rJFS store |
| `0x281c927c` | g_usbCmdTable | H | 124 x 20 B {u8 id; validator@+4; sync@+8; async@+0xC} |
| `0x281d2644` | g_irImportState | H | +0 state,+8 slot,+0x60 total,+0x64 received,+0x68 header image,+0x268 seq |
