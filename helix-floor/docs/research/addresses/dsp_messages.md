# Address index: ARM -> DSP messages and the flow layer

Every **high-confidence** address found for this part of firmware 3.80.0 ([dsp_messages.md](../dsp_messages.md) explain it). An index from the mapping and verification passes of 2026-12-01, **not re-checked entry by entry**: use it to find things, and verify an entry before you build on it. Names are ours (see the [index](../README.md)).

| Address | Name | | What |
|---|---|---|---|
| `0x100059e0` | dsp_bootBoth | H | boots both SHARCs from two LDR streams; veneer 28156718 |
| `0x1000ca1c` | dspSlot_createMembers | H | Walks the model's group records; skips a one-option group whose default model has flag m\[4\] != 0; collects (group index, member index, default model) and binds them 12 ... |
| `0x1000caf8` | dspSlot_instantiate | H | Refuses a model with m\[4\] != 0 (-2); blob = m\[13\]; cache hit -> 0x13, miss with room -> upload + 0x13, else 0x03; slot model = m\[3\]; then createMembers |
| `0x1000cc74` | dspMgr_rxThread | H | per-DSP receive loop: kind 0 notification, -2 error, else reply token + listeners at ctx+0x24c |
| `0x1000ce28` | dspMgr_setParamDirect | H | type 0x05 via slot client vtable +0x18 |
| `0x1000ceec` | dspMgr_setCork | H | dspCtx_setCork on both contexts (0x28156d28, 0x281611d0); veneer 28156c88; used by appDsp_bulkUpdate 28125fa4 |
| `0x1000cf10` | dspMgr_isBatching | H | batch depth 0x28171f84 > 0 |
| `0x1000cf24` | dspMgr_batchBegin | H | ++batch depth |
| `0x1000cf34` | dspMgr_batchEnd | H | depth-1; at 0 takes the DSP-manager mutex 0x28156D20 and sends the queued 0x28 batch per DSP (counts at 0x28171F78 DSP0 / 0x28171F7C DSP1), then flushes |
| `0x1000cfe8` | dspSlot_findChild | H | child slot by symbol; not a Ghidra function; wrapper 28116718 |
| `0x1000d070` | dspSlot_getGroupRecord | H | returns the slot's Entry 4 group record (node+0xc index) |
| `0x1000d0a0` | dspSlot_getParamCount | H | model(node+0x10).m\[7\] |
| `0x1000d0f4` | dspSlot_getParamInfo | H | Entry 4 param record by index; wrapper 28116734 |
| `0x1000d14c` | dspSlot_getOutputCount | H | model(node+0x10).m\[8\] |
| `0x1000d1a0` | dspSlot_getOutputInfo | H | dspMeta_getOutputRecord(model(node+0x10), i) |
| `0x1000d1f8` | dspSlot_findClassOption | H | index of the group option whose model word 2 == symbol; -0x15 if absent |
| `0x1000d31c` | dspSlot_getClassSymbol | H | model(node+0x10) word 2 |
| `0x1000d494` | dspSlot_findParam | H | param handle by name symbol; wrapper 28116768 |
| `0x1000d5a0` | dspMeta_findStringMeta | H | meta list {count<=0x24, off}: first entry with key==sym and type 7 -> {tag 7, value} |
| `0x1000d618` | dspMeta_findStringMeta2 | H | byte-for-byte same logic as 1000d5a0 (different assert line) |
| `0x1000d6c8` | dspMetaSym_getString | H | String by symbol: record at sym*12+8 {offset, CRC, length}; refuses a too-small buffer (-42) |
| `0x1000d6e4` | dspSlot_subscribe | H | find output record then 1000fc08 (type 0x0e); wrapper 281167e8; not a Ghidra function |
| `0x1000d788` | dspSlot_unsubscribeOne | H | tail-jump (b.w) to 1000fc7c: unlink one subscription node from its slot list under the ctx lock; sends NOTHING to the DSP |
| `0x1000d78c` | dspSlot_loadClass | H | group(node+0xc) option i -> model -> instantiate |
| `0x1000d81c` | dspMgr_preloadClass | H | cache a model class on one DSP without a slot: lookup, on miss upload (0x100114e4); wrapper 0x281167a4 |
| `0x1000d904` | dspSlot_bindPosition | H | (dst position slot, src slot) must share a parent; sends 0x23 {parentId, src group w4, dst group w4} w1=-2; DSP binds the position member to the src object |
| `0x1000d9c8` | dspMgr_loadRootClass | H | Boot calls (0,0) and (1,1) (0x281158d8 / 0x281158e6): model 0 / 1 (HD2_AppDSP0 / 1) instantiated into the root slot |
| `0x1000da38` | dspMgr_setParam | H | queue {slot,param,value} when batching (0x360/DSP) else direct; tag 6 forces flush+direct; wrapper 281167bc |
| `0x1000defc` | dspMgr_getParamSync | H | token=allocToken; prepareWait(value*); client vt+0x20 = type 0x08 {slot,param} w1=token; tail-calls waitReply |
| `0x1000e034` | dspMgr_handshake | H | token, prepareWait(null), type 0x22 {0} w1=token, waitReply; DSP answers 3 words which the ARM discards |
| `0x1000e0c0` | dspMgr_loadRootGraph | H | Blob 0 (directory entry 0) sent whole as type 0x18 with sel = dsp + 1 into a new root slot; boot calls it for DSP 0 and 1 (0x281158be / 0x281158ca) |
| `0x1000e1ac` | dspMgr_getRootSlot | H | ctx+0x250; wrapper 28116710 |
| `0x1000e1c8` | dspMgr_connectDsp | H | dsp 0 -> link 0x110, dsp 1 -> 0x210, ctx client = 0x28156D38 + dsp*0xA4A8; flags 0, so the DSP links have no timeouts |
| `0x1000e200` | dspMgr_init | H | dspRes_init (Entry 5), both contexts, rx tasks prio 0x41; veneer 28156a48 |
| `0x1000e298` | dspMgr_startRx | H | bring-up after link attach (0x28115890): task_start(rx task DSP0) + dspResCache_reset(DSP0 cache), same for DSP1; task handles at 0x1000e31c\[2\] (init -1) |
| `0x1000e324` | dspCtl_setCork | H | client vt+0x54: if client+8 callback set, tail-call it (cb 1000f238 -> port tx enable = !arg) |
| `0x1000e394` | dspCtl_receive | H | vtable +0x38: read {w0, nwords} + payload |
| `0x1000e480` | dspCtl_sendStream | H | generic header + stream payload in 0x200 chunks |
| `0x1000e5a4` | dspCtl_msg11 | H | vtable +0x5c type 0x11 {3 words}+stream (resource upload) |
| `0x1000e5cc` | dspCtl_msg03 | H | vtable +0x08 type 0x03 {slot}+stream (load class blob) |
| `0x1000e5ec` | dspCtl_msg18 | H | vtable +0x04 type 0x18 {dsp+1, rootSlot}+stream (root graph) |
| `0x1000e610` | dspCtl_msg01 | H | vtable +0x00 type 0x01 {a}+stream (unused) |
| `0x1000e630` | dspCtl_msg10 | H | vtable +0x58 type 0x10 no payload, word1=arg (resource free); not a Ghidra function |
| `0x1000e674` | dspCtl_msg20 | H | vtable +0x50 type 0x20 (unused) |
| `0x1000e6e8` | dspCtl_msg22 | H | vtable +0x3c type 0x22 {0}, word1=token |
| `0x1000e75c` | dspCtl_msg0F | H | vtable +0x34 type 0x0f {slot} (clear subscriptions) |
| `0x1000e7d4` | dspCtl_msg0D | H | vtable +0x48 type 0x0d (unused) |
| `0x1000e848` | dspCtl_msg02 | H | vtable +0x0c type 0x02 (unused) |
| `0x1000e8c0` | dspCtl_msg0B | H | vtable +0x40 type 0x0b, word1=token (unused) |
| `0x1000e934` | dspCtl_msg08 | H | vtable +0x20 type 0x08 {slot,param}, word1=token (get param) |
| `0x1000e9a8` | dspCtl_msg0A | H | vtable +0x2c type 0x0a, word1=token (unused) |
| `0x1000ea1c` | dspCtl_msg0E | H | vtable +0x30 type 0x0e {slot,output,key} (subscribe) |
| `0x1000ea94` | dspCtl_msg04 | H | vtable +0x14 type 0x04 {a,b,c}, word1=n |
| `0x1000eb0c` | dspCtl_msg07 | H | vtable +0x24 type 0x07 (unused) |
| `0x1000eb84` | dspCtl_msg23 | H | vtable +0x10 type 0x23 {parent,childB,childA} (route) |
| `0x1000ebfc` | dspCtl_msg12 | H | vtable +0x60 type 0x12 (resource cache) |
| `0x1000ec78` | dspCtl_msg13 | H | vtable +0x68 type 0x13 {slot,3 words} (instantiate from cache) |
| `0x1000ecf4` | dspCtl_msg27 | H | vtable +0x64 type 0x27 {6 words} (resource cache) |
| `0x1000ed78` | dspCtl_msg28 | H | vtable +0x6c type 0x28 {n, n x 12-byte param entries} |
| `0x1000ee20` | dspCtl_msg21 | H | vtable +0x4c type 0x21 {sub}+data |
| `0x1000eec4` | dspCtl_msg09 | H | vtable +0x28 type 0x09 (unused) |
| `0x1000ef68` | dspCtl_msg06 | H | vtable +0x1c type 0x06 (unused) |
| `0x1000f00c` | dspCtl_msg0C | H | vtable +0x44 type 0x0c (unused) |
| `0x1000f0b0` | dspCtl_msg05 | H | vtable +0x18 type 0x05 {slot,param}+value (set param) |
| `0x1000f154` | dspCtl_init | H | client {vtable 0x1000f1c8, port 0, callback}; set by dspCtlPort_init 1000f280 with cb 0x1000f239 |
| `0x1000f1c8` | dspCtl_vtable | H | data: 28-entry vtable |
| `0x1000f238` | dspCtl_corkCallback | H | r1=(arg==0); MsgStreamPort_2810bca0(client+0xc, r1) |
| `0x1000f280` | dsp_link_ctx_claim | H | DSP control client port = client+0xC (= ctx+0x1C): msgStreamPort_init with a 0x100-byte rx ring and a 0x400-byte tx ring, bind, send-enable on |
| `0x1000f318` | dspCtl_connect | H | (client, link, flags, ...): flags bit 0 set -> heartbeat timeouts 4000/1000 ms, clear -> none (-1); then 10011820 and attach 1000f168 |
| `0x1000fc08` | dspSlot_addSubscription | H | link into slot+0x18 list, send type 0x0e |
| `0x1000fc7c` | dspSlot_removeSubscription | H | body of 1000d788: walks slot+0x18 list, unlinks node; head case clears the list |
| `0x1000fcb8` | dspSlot_clearSubscriptions | H | if slot+0x18 list non-empty send 0x0F {slotId}; list=0 |
| `0x1000fcd4` | dspSlot_dispatchNotify | H | runs every matching subscription callback inline in the receive task (copies the value by tag first) |
| `0x1000fd5c` | dspSlot_findByKey | H | recursive search key = id / gen<<16 |
| `0x100102fc` | dspSlot_loadBlob | H | free all child nodes (0x0F for subscribed ones), 0x0F on the slot if subscribed, cork, type 0x03 {slot}+blob (w1=-2), uncork |
| `0x100103a4` | dspSlot_loadFromCache | H | same child teardown, then type 0x13 {slot,key,offset,size} w1=-2 |
| `0x10010430` | dspSlot_createChildren | H | per member: take a node from the 0x200 pool, node{ctx,id,parent,group,model,...}; type 0x04 {parentId, memberIdx(group w4), newId} w1=-2 |
| `0x100105a4` | dspCtx_init | H | sets node ids 0..0x1ff, free list at ctx+0x5480, cork 0, cache init at ctx+0x5484 |
| `0x1001068c` | dspCtx_setCork | H | port 'cork': client vt+0x54(on) -> cb 1000f238 -> MsgStreamPort 2810bca0(port, !on) clears/sets the tx-enable bit (+0x1c6 bit1); stores on at ctx+0xa4a0; on==0 also ... |
| `0x100106b8` | dspCtx_isCorked | H | returns u8 ctx+0xa4a0 |
| `0x100106c4` | dspCtx_flush | H | port(ctx+0x1c) vt\[3\](port,0) = non-blocking flush (schedules tx task if data queued); called after every un-batched send unless corked |
| `0x100106d0` | dspCtx_allocToken | H | ctx+0x47c counter; skips 0,-1,-2 and tokens in use (listeners ctx+0x24c, waiters ctx+0x478) |
| `0x1001071c` | dspCtx_deliverReply | H | finds waiter by token; negative status logged; copies data by tag or into buffer; signals sem |
| `0x10010800` | dspCtx_prepareWait | H | waiter {result, token, tagged value*, buf, max, sem, ?, next} appended to ctx+0x478 |
| `0x10010884` | dspCtx_prepareWaitBuf | H | as 10010800 but raw output buffer+max (used by resource cache 0x10 query) |
| `0x10010910` | dspCtx_waitReply | H | uncorks+flushes the port, waits on the waiter sem, unlinks, returns status |
| `0x10010994` | dspCtx_cancelWait | H | unlink+free waiter (head-with-successor case leaves head linked: quirk) |
| `0x10010a04` | dspMeta_init | H | Reads Entry 4's 40-byte header from its stream; checks only the magic 0x4023245e; keeps model table/count, group table/count, str_off, CRC, length in 0x28172990. Called ... |
| `0x10010ab0` | dspMeta_getStringTableOffset | H | str_off (must be 512-aligned, see 28114cac) |
| `0x10010abc` | dspMeta_getModel | H | 56-byte model record by index (index < model count); seek+read in the 1 MiB window |
| `0x10010b38` | dspMeta_findModelBySymbol | H | Linear search of all model records for word 2 == symbol; -0x15 if none |
| `0x10010c0c` | dspMeta_getGroupOfModel | H | Model's i-th group record: m\[9\] + i*32, i < m\[5\] (arm_export: dspMeta_getChildRecord) |
| `0x10010c9c` | dspMeta_getGroupRecord | H | Group record by group index: group table + i*32, i < 183 |
| `0x10010d18` | dspMeta_getGroupOption | H | Option i of a group record (count +0x14, list +0x18): a model index (arm_export: dspMeta_getChildModelIndex) |
| `0x10010da8` | dspMeta_getParamRecord | H | Parameter record m\[11\] + i*32, i < m\[7\] |
| `0x10010e38` | dspMeta_getOutputRecord | H | Output record m\[12\] + i*28, i < m\[8\]: {0, meta off, name sym, type, output id, min, max} |
| `0x10010ecc` | dspMeta_readMetaList | H | Reads min(count, max) 12-byte {key, type, value} records of any {count, offset} record (model, parameter, group) |
| `0x10011070` | dspMetaSym_init | H | String stream: reads {count, length}; data base = count*12 + 8 |
| `0x10011118` | dspRes_init | H | Reads Entry 5's 6-word header; checks magic 0x28267e5e (else -14); keeps nblobs, directory offset, Blob 0 offset in 0x281729b4. First call of 0x1000e200. (arm_export ... |
| `0x100111b4` | dspRes_getBlob | H | Blob i < nblobs: reads {length, offset} words from the directory, seeks the Entry 5 stream to offset*4, returns stream and length |
| `0x100112d8` | dspResCache_init | H | cache{+0 ctx, +4 capacity words, +8 max entries, +0xc.. 16-B entries {key,key,offset,sizeWords}, +0x400c sorted index, +0x500c count, +0x5010 valid, +0x5014 mutex} |
| `0x1001130c` | dspResCache_reset | H | under cache lock: if valid, type 0x12 for every entry; count=0; sync type 0x10 (token) -> reply {maxEntries, capacityWords}; cache+8=min(maxEntries,0x400) ... |
| `0x10011428` | dspResCache_lookupLocked | H | takes the cache mutex (left held) and bsearches key; status 0 invalid, 1 miss, 2 hit {key,offset,size} |
| `0x100114d8` | dspResCache_unlock | H | unlocks cache mutex (pairs with 10011428) |
| `0x100114e4` | dspResCache_upload | H | free old entry (0x12), compact later entries with 0x27 moves, append if room (count<max, words free), send 0x11 {key,off,size}+blob with port corked |
| `0x10086280` | os_tcbTable | H | 40 TCBs of 0x30 B: +0 saved SP, +4 stack top, +8 stack base, +0xC object waited on, +0x14 flags (bit 0 used, bit 1 woken), +0x18 prio, +0x1C base prio, +0x20 entry ... |
| `0x10088cb4` | os_taskCreate | H | takes the first free TCB of 40; none free -> cpsid i; bkpt |
| `0x100891e8` | os_mutexLock | H | recursive mutex {owner TCB, count}, no timeout; spins forever if the wake-up check fails |
| `0x1008929c` | os_mutexUnlock | H | count-1; at 0 hands the mutex to the first waiting task or clears the owner |
| `0x10089334` | os_semWait | H | counting semaphore wait, no timeout; a failed wake-up check halts (cpsid i; bkpt) |
| `0x10089390` | os_semPost | H | wakes the first task waiting on the semaphore, else count+1 (capped) |
| `0x10089404` | os_condWait | H | (cond, mutex): releases the mutex, waits with no timeout, retakes the mutex; halts on a failed check |
| `0x280e01d4` | modelInfo_get | H | Table 2 lookup (44-byte rows) |
| `0x28104584` | hd_setEditBuffer | H | editor 0x15 body: notifications 0x1003 / 0x1103 / 0x1203 around 28106acc; does not turn meters off (preset load 28104484 does, via 2814e028) |
| `0x28106acc` | hdi_applyEditBufferLocked | H | takes dsp_model_lock around the whole edit-buffer rebuild 28106a24 (-> 280fdeb4 bulk begin, rebuild, bulk end) |
| `0x2810a928` | msgStreamPort_write | H | port vt\[1\]: copies into the tx ring (port+0x50); when the ring is full it sets the push length, schedules the tx job and waits on port+0x10 with no timeout; port state ... |
| `0x2810aa54` | msgStreamPort_read | H | port vt\[0\]: copies out of the rx ring (port+0x30); waits on port+0xC with no timeout while the stream is open and the ring is empty |
| `0x2810b058` | msgStreamPort_flush | H | port vt\[3\]: arg 0 = schedule the tx job if data is queued (non-blocking); arg != 0 = also wait on port+0x10 until the tx ring is empty |
| `0x2810bca0` | msgStreamPort_setSendEnable | H | (port, on): on=0 clears +0x1C6 bit 1 (cork); on=1 sets it and schedules the tx job if data is queued |
| `0x2810be38` | msgStreamPort_vtable | H | {read 2810aa55, write 2810a929, 2810ab8d, flush 2810b059} |
| `0x28114cac` | dspMetaSym_open | H | str_off must be a multiple of 512 (else -4, boot failure); opens the string stream at sector 0x890d + str_off/512 with a 32-sector window at 0x2981e5d4. (arm_export ... |
| `0x28116710` | appDspIf_getRootSlot | H | -> 1000e1ac |
| `0x28116718` | appDspIf_findChild | H | -> 1000cfe8 |
| `0x28116734` | appDspIf_getParamInfo | H | -> 1000d0f4 |
| `0x28116768` | appDspIf_findParam | H | -> 1000d494 |
| `0x281167ac` | appDspIf_loadClass | H | -> 1000d78c |
| `0x281167b4` | appDspIf_bindPosition | H | veneer -> 1000d904 |
| `0x281167bc` | appDspIf_setParam | H | -> 1000da38 |
| `0x281167dc` | appDspIf_sendCommand | H | -> 1000dfa0 (type 0x21) |
| `0x281167e8` | appDspIf_subscribe | H | -> 1000d6e4 |
| `0x281167f4` | appDspIf_unsubscribeOne | H | veneer to 1000d788 (callers: HelixCoreMetering 2814c1a8..2814dcaa) |
| `0x28116804` | appDspIf_getSymbolString | H | -> 1000d6c8 |
| `0x2811681c` | appDspIf_stubZero | H | writes 0 |
| `0x2811689c` | appDspFlow_bindRow | H | binds 8 routing children + disable params of one row |
| `0x28116af8` | appDspFlow_releaseBlock | H | flush port if not corked; unregister element (2811d4c4); for IR/cab-unit btypes 0x13-15,0x1f-21 load HD2_AppNullModelMono/Stereo into each model sub-slot (2811fe78) ... |
| `0x28116ddc` | appDspFlow_deleteBlock | H | disable its position, reset tempo-sync fields, detach, releaseBlock |
| `0x28116eb8` | appDspFlow_attachToPosition | H | (flow,rec,row,pos): disable old position (disable*.n=1), bind new position via 0x23, enable it (disable*.n=0), rec+0x9f0=entry |
| `0x28119378` | appDspFlow_removeFromPath | H | finds the record's row; deletes it (28116ddc); if it was the last block on the lower row also 28118f2c; looper type 0x16 special-cased (uncork/recork or batch end/begin) |
| `0x2811964c` | appDspFlow_firstBlockImpedance | H | scans positions in path order, returns rec+0x48 of the first block (setting 0x7f selects which), default 8 |
| `0x28119af8` | appDspFlow_rootMute | H | nesting counter +0xA8C clamped at 0 on unmute; incremented before the send, so a failed send leaves it +1 |
| `0x28119bbc` | appDspFlow_rootMuteWait | H | same as 28119af8 plus 11 ms wait on first mute |
| `0x28119ca4` | appDspFlow_initDsp | H | builds the DspFlow struct (0xb424) for one DSP; n fx = param 5 |
| `0x2811c808` | appDspFlow_countBlockTypes | H | +0xa90 cab units (0x13/0x1f/0x21 +1, 0x14/0x15/0x20 +2), +0xa94 legacy cabs (0xf +1, 0x10 +2, 0x12 +1), +0xa98 amps (0x11/0x12/0x21), +0xa9c loopers, +0xaa0 poly-pitch ... |
| `0x2811ce6c` | appDspFlow_sumCost | H | unchanged |
| `0x2811d024` | appDsp_muteRoot | H | one DSP's root mute (28119af8) plus 11 ms wait on a first mute; no-op when 28093018 is set |
| `0x2811d06c` | appDsp_muteAllRoots | H | (see the note) |
| `0x2811d4c4` | appDsp_unregisterElement | H | element table slot \[*rec\] = 0 if it points at rec |
| `0x2811d4ec` | appDsp_getElement | H | element table (76) |
| `0x2811d630` | appDsp_getFxElement | H | kind 1 only |
| `0x2811d67c` | appDsp_lock | H | non-recursive busy flag (*(appDsp+4)+0x1C, also checks +0x20) with an untimed condition wait; all 12 callers unlock on every path |
| `0x2811d7dc` | appDspFlow_recount | H |  |
| `0x2811d8d4` | appDsp_checkTypeLimits | H | replace-aware: amps<=2, legacy cab units<=2, cab units<=2 per DSP; looper <=1 over both DSPs; returns/FX loops exclusive I/O masks |
| `0x2811de44` | appDsp_checkCostFits | H | also reached on preset load (static path via 28144f50 -> 28143c40 -> 28143b30 -> 28120fbc -> 28125c80) |
| `0x2811ee40` | appDsp_getParam | H | cached values |
| `0x2811f078` | appDsp_setBlockBypass | H |  |
| `0x2811f2cc` | appDsp_loadBlock | H | harness/model load per btype, cost |
| `0x2811fe78` | appDsp_nullCabIrModels | H | btypes 0x13..0x15/0x1f..0x21: load null model (sym 0xea mono / 0x9ac stereo) into 1 or 2 model sub-slots (mask 0x30005) |
| `0x28120464` | appDsp_removeBlockElement | H | element -> fx record; 281187bc, 28119378 (remove from path), dsp_state_refresh, 281250d4, Auto impedance 28124e24 |
| `0x28120564` | appDsp_removeBlockLocked | H | appDsp_lock, root mute of that DSP, 28120464, unmute, unlock, then the amp-list update 28125920 |
| `0x28120b24` | appDsp_setParam | H | batch begin, set, batch end |
| `0x28120ea4` | appDsp_setParamLocked | H |  |
| `0x281252ac` | appDsp_init | H | 13 fx slots per DSP (mov.w sb,#0xd at 28125342) |
| `0x281259d8` | appDsp_getCostTotal | H | flow + dsp*0xB424 + 0xA88; dsp >= count -> -3 |
| `0x28125be4` | appDsp_sendMute | H | sub 0x0F refcount per DSP (flow+0x1687A); sends under appDsp_lock; always returns 0 |
| `0x28125f88` | appDsp_batchBegin | H |  |
| `0x28125f90` | appDsp_batchEnd | H |  |
| `0x28125fa4` | appDsp_bulkUpdate | H | begin's early returns after setHold(1) leave both ports corked, roots muted and sub 0x0F raised; the caller 280fdeb4 ignores begin's result and always runs end, which ... |
| `0x28134e30` | modelTab_getCost | H | binary search |
| `0x28134ed0` | modelTab_getPresetId | H |  |
| `0x28134f88` | modelTab_symFromPresetId | H | 833 entries |
| `0x28134fb4` | modelTab_getBlockCost | H | 1 or 2 models |
| `0x28135070` | modelTab_costFits | H | <= 9000 |
| `0x28135080` | modelTab_getAutoImpedance | H | (see the note) |
| `0x2813a960` | helixCore_getDspCost | H | (preset, dsp, &err): dsp_model_lock, 2813ceb0 -> 281259d8, unlock |
| `0x2813c554` | helixCore_getCore | H | *0x284e5758 |
| `0x2813cee0` | helixCoreInt_getElementDesc | H | 0x50-byte descriptor of an element |
| `0x2813dfb8` | helixCore_decodePosition | H | position 0..0x27 -> {kind, index} |
| `0x2813e38c` | helixCore_encodePosition | H |  |
| `0x2813ebb4` | helixCoreInt_getElementIndex | H |  |
| `0x2813f3f4` | helixCoreInt_setBlockParam | H | main block param setter (IR-in-use tracking for category 15) |
| `0x2814bf28` | meter_onValue2 | H | second meter callback (registered by 2814d634); takes dsp_model_lock around 2813bd94 |
| `0x2814f3b0` | appGlobal_setInputImpedance | H | 0 Auto (recompute), 1..8 -> ui_setOutput(0x39, 8-v); names Auto/10k/22k/32k/70k/90k/136k/230k/1M at 0x28099c.. |
| `0x28171f84` | g_dspBatchDepth | H | batch depth word (dspMgr_batchBegin 1000cf24 increments it) |
| `0x284e5758` | helixCore_ptr | H | holds the HelixCore core pointer; 0x284e03c0 on this image |
