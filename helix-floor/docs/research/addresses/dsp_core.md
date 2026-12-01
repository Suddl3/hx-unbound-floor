# Address index: DSP side (Entry 2)

Every **high-confidence** address found for this part of firmware 3.80.0 ([dsp_core.md](../dsp_core.md) explain it). An index from the mapping and verification passes of 2026-12-01, **not re-checked entry by entry**: use it to find things, and verify an entry before you build on it. Names are ours (see the [index](../README.md)).

| Address | Name | | What |
|---|---|---|---|
| `sw:00177f42` | msg_read_payload | H | (stream, len, hdrbuf, nhdr, tailbuf, maxtail): reads nhdr words into hdrbuf and the remaining len-nhdr words into tailbuf; error -42 if len > nhdr+maxtail (rest ... |
| `sw:001780a8` | host_msg_loop | H | Task loop: opens the host link (6093A8), reads a 2-word header {type<<24/len, token}, dispatches type 1..40 through DM 0xC7EB6 (index type-1), and answers EVERY message ... |
| `sw:001781f3` | msg01_load_graph_into_slot | H | {slot} + stream into buffer 0x21CD06 (max 0x7A612 words) -> api_load_graph(stream,n,sel=0): mem_init (ALL heaps reset), parse description into DM 0x96753, clear DM ... |
| `sw:001782de` | msg03_apply_class_blob | H | {slot} + blob into 0xED9000 (max 0xD4FB words); needs an existing slot object (made by 0x18/0x01/0x04); ready=0; api_apply_class_blob(blob,obj,n): blob word0 must be 3 ... |
| `sw:0017835c` | msg04_bind_member_slot | H | {parentSlot, memberIdx (1-based), newSlot}: slot_obj\[newSlot\] = member memberIdx of the parent object (obj+0x1D member table, 8-word entries, entry+2 = object) ... |
| `sw:001783ed` | msg05_set_param | H | {slot, param} + value (<=0x40 words on the stack, else buffer 0x12E6CFC up to 0x1000): slot must be ready; obj_set_param(obj,param,value): class setter (17A762) if the ... |
| `sw:00178544` | msg08_get_param | H | {slot, param}: slot must be ready; api_get_param -> class getter 17A8F6 writes <=0x40 words; reply {token, n, words} |
| `sw:0017878b` | msg0e_subscribe | H | {slot, outputId, key}: slot must be ready; listener_add({1, obj, outputId}, cb=notify_output_cb 0x177FDB, key); reply {token,1,handle}. The callback writes {DM 0xC7EB2 ... |
| `sw:00178807` | msg0f_unsubscribe_all | H | {slot}: slot must be ready; listener_remove_cb(obj, 0x177FDB) removes every host subscription of that object |
| `sw:00178867` | msg10_cache_info | H | No payload; replies {token, 2, -1 (M15), 0x400000} = the resource cache size in words. Nothing is freed on the DSP |
| `sw:00178875` | msg11_cache_upload | H | {id, offset, count} + count words -> DM 0xEE64FC+offset; needs offset+count <= 0x400000 and count == payload length (else payload discarded, -46); id is not used by the ... |
| `sw:001788ef` | msg12_ack3 | H | Reads 3 words and replies status 0; no DSP-side action |
| `sw:00178912` | msg13_apply_class_from_cache | H | {slot, x, offset, count}: count <= 0xD4FB, offset+count <= 0x400000; ready=0; memcpy cache+offset -> 0xED9000, then the same api_apply_class_blob as 0x03; ready=1 |
| `sw:001789bd` | msg18_load_root_graph | H | {sel, slot} + stream into 0x21CD06 -> api_load_graph(stream,n,sel): heaps reset, description parsed, root object built from root entry sel-1 (0 = default) ... |
| `sw:00178adb` | msg21_subcmd | H | {sub} + value (0xF0 uses a 0x1000-word buffer): subs 0x0F..0x12 via DM 0xC7EEB (index sub-0x0F), 0x80..0x84 via DM 0xC7EEF, 0xF0 IR load, 0xF1 IR clear, others -3 |
| `sw:00178ba3` | msg22_ping | H | {x}: reply {token, 3, DM 0xC7EA1, (word not written), x}. DM 0xC7EA1 is the audio block counter incremented by the frame loop (carry into 0xC7EA2) |
| `sw:00178bd2` | msg23_route_member | H | {parentSlot, a, b}: parent must be ready; obj_route_member(parent,a,b): if members a and b match in object fields +7 and +9 and b's entry+6 is 0, b's 8-word render entry ... |
| `sw:00178c48` | msg27_cache_move | H | {?, srcOff, srcLen, ?, dstOff, dstLen}: memmove of min(srcLen,dstLen) words inside the cache (0xEE64FC), both ranges must end <= 0x400000; overlap-safe |
| `sw:00178cc7` | msg28_set_param_batch | H | {n} then n x {slot, param, value}: under api_lock, each entry with a valid ready slot goes to api_set_param (same path as 0x05, 1-word value); invalid slots are skipped ... |
| `sw:00178e2e` | sub84_set_tempo | H | DM 0xC7FFF = value; posts deferred event {4,0,1} on the queue at 0xE3CA4 |
| `sw:0017a099` | mem_init | H | Registers 5 small pools 0x96754..0x96BA4 (table DM 0x96748: 5 bases, 5 sizes) at DM 0x9DA20, then 9 heaps {base,end,cur} at DM 0x9DA2F..0x9DA49, zero-fills each ... |
| `sw:0017b300` | sdram_pools_init | H | Clears and registers 6 more SDRAM pools at DM 0xE39FB.. ({base,end,cur}): 0x12E7D2A..0x135DF30 (+0x2E words at 0x12E7CFC); highest statically used SDRAM address 0x135DF2F |
