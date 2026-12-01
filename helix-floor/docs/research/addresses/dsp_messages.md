# Address index: ARM -> DSP messages

Every **high-confidence** address found for this part of firmware 3.80.0 ([dsp_messages.md](../dsp_messages.md) is the note). An index from one mapping pass of the main program, **not re-checked entry by entry**: use it to find things, and verify an entry before you build on it. Names are ours (see the [index](../README.md)).

| Address | Name | | What |
|---|---|---|---|
| `0x100059e0` | dsp_bootBoth | H | boots both SHARCs from two LDR streams; veneer 28156718 |
| `0x1000caf8` | dspSlot_instantiate | H | resource cache lookup/upload, load class blob into slot (type 0x03/0x13), then createMembers |
| `0x1000cc74` | dspMgr_rxThread | H | per-DSP receive loop: kind 0 notification, -2 error, else reply token + listeners at ctx+0x24c |
| `0x1000ce28` | dspMgr_setParamDirect | H | type 0x05 via slot client vtable +0x18 |
| `0x1000cf10` | dspMgr_isBatching | H | batch depth 0x28171f84 > 0 |
| `0x1000cf24` | dspMgr_batchBegin | H | ++batch depth |
| `0x1000cf34` | dspMgr_batchEnd | H | --depth; at 0 flush queued params per DSP as type 0x28 |
| `0x1000cfe8` | dspSlot_findChild | H | child slot by symbol; not a Ghidra function; wrapper 28116718 |
| `0x1000d0f4` | dspSlot_getParamInfo | H | Entry 4 param record by index; wrapper 28116734 |
| `0x1000d494` | dspSlot_findParam | H | param handle by name symbol; wrapper 28116768 |
| `0x1000d6c8` | dspMetaSym_getString | H | Entry 4 string by symbol index (module dspMetaSymbols.c); wrapper 28116804 |
| `0x1000d6e4` | dspSlot_subscribe | H | find output record then 1000fc08 (type 0x0e); wrapper 281167e8; not a Ghidra function |
| `0x1000d78c` | dspSlot_loadClass | H | load class index into slot; wrapper 281167ac |
| `0x1000da38` | dspMgr_setParam | H | queue {slot,param,value} when batching (0x360/DSP) else direct; tag 6 forces flush+direct; wrapper 281167bc |
| `0x1000dfa0` | dspMgr_sendCommand | H | type 0x21 sub-command; veneer 281567b0, wrapper 281167dc |
| `0x1000e0c0` | dspMgr_loadRootGraph | H | type 0x18 + Entry 5 blob 0 into new root slot; veneer 281569c8 |
| `0x1000e1ac` | dspMgr_getRootSlot | H | ctx+0x250; wrapper 28116710 |
| `0x1000e1c8` | dspMgr_openLink | H | link channel 0x110 (DSP0) / 0x210 (DSP1), attach client; veneer 281569e8 |
| `0x1000e200` | dspMgr_init | H | dspRes_init (Entry 5), both contexts, rx tasks prio 0x41; veneer 28156a48 |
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
| `0x1000f1c8` | dspCtl_vtable | H | data: 28-entry vtable |
| `0x1000f280` | dspCtlPort_init | H | msg stream port, buffers 0x100/0x400 (dspControlClient_MsgPort.c) |
| `0x1000fc08` | dspSlot_addSubscription | H | link into slot+0x18 list, send type 0x0e |
| `0x1000fcd4` | dspSlot_dispatchNotify | H | update matching subscriptions (tag-aware) and call callbacks |
| `0x1000fd5c` | dspSlot_findByKey | H | recursive search key = id / gen<<16 |
| `0x10010a04` | dspMeta_init | H | Entry 4 header (magic 0x4023245e); veneer 28156b30 |
| `0x10010ab0` | dspMeta_getStringTableOffset | H | str_off (must be 512-aligned, see 28114cac) |
| `0x10010abc` | dspMeta_getModel | H | 56-byte model record by index |
| `0x10010b38` | dspMeta_findModelBySymbol | H | linear search on record word 2 |
| `0x10010da8` | dspMeta_getParamRecord | H | m[11] + i*0x20, count m[7] |
| `0x10010ecc` | dspMeta_readMetaList | H | 12-byte {key,type,value} records |
| `0x10011070` | dspMetaSym_init | H | string table header |
| `0x10011118` | dspRes_init | H | Entry 5 header (magic 0x28267e5e) |
| `0x100111b4` | dspRes_getBlob | H | {len,off} table at word 6 |
| `0x2809b824` | appIR_clearAllOnDsp | H | sub 0xF1 for slots 0..127 on both DSPs |
| `0x2809ba84` | appIR_getName | H | 1-based; table 0x2818f8c0 (0x70 stride, name +0x49) |
| `0x2809baa0` | appIR_findByName | H | returns 1..128 or -1 |
| `0x2809bb74` | appIR_deleteSlot | H | sub 0xF1, slot < 0x80 |
| `0x2809be54` | appIR_sendToDsp | H | sub 0xF0 to both DSPs, slot <= 0x7f |
| `0x280e01d4` | modelInfo_get | H | Table 2 lookup (44-byte rows) |
| `0x28116710` | appDspIf_getRootSlot | H | -> 1000e1ac |
| `0x28116718` | appDspIf_findChild | H | -> 1000cfe8 |
| `0x28116734` | appDspIf_getParamInfo | H | -> 1000d0f4 |
| `0x28116768` | appDspIf_findParam | H | -> 1000d494 |
| `0x281167ac` | appDspIf_loadClass | H | -> 1000d78c |
| `0x281167bc` | appDspIf_setParam | H | -> 1000da38 |
| `0x281167dc` | appDspIf_sendCommand | H | -> 1000dfa0 (type 0x21) |
| `0x281167e8` | appDspIf_subscribe | H | -> 1000d6e4 |
| `0x28116804` | appDspIf_getSymbolString | H | -> 1000d6c8 |
| `0x2811681c` | appDspIf_stubZero | H | writes 0 |
| `0x2811689c` | appDspFlow_bindRow | H | binds 8 routing children + disable params of one row |
| `0x28119ca4` | appDspFlow_initDsp | H | builds the DspFlow struct (0xb424) for one DSP; n fx = param 5 |
| `0x2811c808` | appDspFlow_countBlockTypes | H | per-DSP counters at +0xa90.. (repo calls the entry 2811c804) |
| `0x2811ce6c` | appDspFlow_sumCost | H | 1500 + in-use block costs -> +0xa88 |
| `0x2811d4ec` | appDsp_getElement | H | element table (76) |
| `0x2811d630` | appDsp_getFxElement | H | kind 1 only |
| `0x2811d7dc` | appDspFlow_recount | H |  |
| `0x2811de44` | appDsp_checkCostFits | H | move/paste budget check |
| `0x2811ee40` | appDsp_getParam | H | cached values |
| `0x2811f078` | appDsp_setBlockBypass | H |  |
| `0x2811f2cc` | appDsp_loadBlock | H | harness/model load per btype, cost |
| `0x28120b24` | appDsp_setParam | H | batch begin, set, batch end |
| `0x28120ea4` | appDsp_setParamLocked | H |  |
| `0x281252ac` | appDsp_init | H | 13 fx slots per DSP (mov.w sb,#0xd at 28125342) |
| `0x28125f88` | appDsp_batchBegin | H |  |
| `0x28125f90` | appDsp_batchEnd | H |  |
| `0x28126bdc` | modelList_getCategoryName | H | 19 x 26 at 0x28134030 |
| `0x28126c20` | modelList_getSubcategoryName | H |  |
| `0x28126c70` | modelList_getItem | H | 48-byte browser item |
| `0x28134e30` | modelTab_getCost | H | binary search |
| `0x28134ed0` | modelTab_getPresetId | H |  |
| `0x28134f88` | modelTab_symFromPresetId | H | 833 entries |
| `0x28134fb4` | modelTab_getBlockCost | H | 1 or 2 models |
| `0x28135070` | modelTab_costFits | H | <= 9000 |
| `0x2813c554` | helixCore_getCore | H | *0x284e5758 |
| `0x2813cee0` | helixCoreInt_getElementDesc | H | 0x50-byte descriptor of an element |
| `0x2813dfb8` | helixCore_decodePosition | H | position 0..0x27 -> {kind, index} |
| `0x2813e38c` | helixCore_encodePosition | H |  |
| `0x2813ebb4` | helixCoreInt_getElementIndex | H |  |
| `0x2813f3f4` | helixCoreInt_setBlockParam | H | main block param setter (IR-in-use tracking for category 15) |
