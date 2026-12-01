# Address index: DSP side (Entry 2)

Every **high-confidence** address found for this part of firmware 3.80.0 ([dsp_core.md](../dsp_core.md) explain it). An index from the mapping and verification passes of 2026-12-01, **not re-checked entry by entry**: use it to find things, and verify an entry before you build on it. Names are ours (see the [index](../README.md)).

| Address | Name | | What |
|---|---|---|---|
| `sw:0012632e` | graph_render | H | Saves the caller's whole register file (sw:1254EB/1255E1), walks the root member table's active render list (+7 base, +8 count) via sw:126373, restores |
| `sw:00126373` | render_list_run | H | DO loop over render-entry pointers (I7 circular, L7 = count): I15=E\[3\], I0=E\[4\], I8=E\[5\], I1=E\[6\], I2=E\[7\], I3=E; CALL (M15,I15) with M15=0 |
| `sw:001263a0` | render_composite (0x8CBE0) | H | Process routine of every composite: pushes loop state and its I1/I2 on the PM stack at DM 0xE387F, runs the child's active list, pops |
| `sw:00126418` | port_in_copy (0x8CC08) | H | In-port member (flag bit2): copies 16 x I8 words from the parent's input (stacked I1) to the member's output I2 |
| `sw:0012645d` | port_out_copy (0x8CC1F) | H | Out-port member (flag bit3): copies 16 x I0 words from the member's input I1 to the parent's output (stacked I2) |
| `sw:001264a2` | wire_copy (0x8CC36) | H | Wire member (flag bit0): copies 16 x I0 words I1 -> I2 |
| `sw:001264e1` | zero_outputs (0x8CC4B) | H | Silence member (flag bit1) and type-0x23 transition: zero-fills 16 x I8 words at I2 (I8 = n_out) |
| `sw:001265b0` | c_process_enter | H | ISA veneer prologue for C process routines: R4=I1 (in), R8=I2 (out), R12=DM(2,I3) (object); saves I7/B7/L7/M15 to DM 0xE3880..0xE3883; C stack DM 0xE3884..0xE3923 |
| `sw:001265dd` | c_process_leave | H | Restores L7/B7/I7/M15 saved by c_process_enter |
| `sw:001267ae` | fdiv | H | Float divide R0 / R1 (RECIPS + Newton steps) |
| `sw:00128a3a` | prim80_process | H | Mono ISA kernel of 0x80 (0x8D8BE): 16 x {DM(I1,1) -> DM(I2,1)}, state DM(0,I0), PM(0,I8) |
| `sw:0012a04e` | prim822_process | H | 0x822's ISA kernel (process 0x8E01A); uses DM 0xE3FC8 / 0xE3FD4 as scratch |
| `sw:0012c088` | prim9c51_process | H | Primitive 0x9C51 (stock stereo \[0,1>0,1\], registry 0x2005C8) process 0x8EAD8: veneer -> C sw:17BFB7 |
| `sw:0013b65c` | prim9c51_dsp | H | Channel loop c = 0..inst\[2\]-1 over in + c*inst\[0\] and out + c*inst\[0\] (channel k at +16k); init sets 16 and 2 (M) |
| `sw:0017461e` | dsp_main | H | Start-up calls (app init 60B846; last, sw:124405 clears FLAGS bit 6, a flag pin), then the background idle-measurement loop at sw:17470C |
| `sw:00177d05` | get_flag_c74a0 | H | Returns DM 0xC74A0 (type 0x21 sub 0x0F flag) |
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
| `sw:00178e9e` | graph_parse | H | (see the note) |
| `sw:001792c5` | obj_bind_primitive | H | Looks the type up in trie DM 0x9DA51; obj\[0x1F..0x22\] = record +1..+4 (0 -> no-op sw:1792BF), obj\[0x23\] = +5 (process); calls obj\[0x1F\](obj). Composite ids go to ... |
| `sw:00179393` | obj_refresh_entries | H | For every parent render entry holding this object: routine = obj\[0x23\], I0/I8 = obj DM/PM base (0 if empty); composites get 0x8CBE0 |
| `sw:001794d2` | composite_rebuild_list | H | Builds the next active render list from enabled members (sw:1790C7), swaps it in under mutex DM 0x9DA73; calls obj\[0x21\] (reset hook) for each disabled primitive member |
| `sw:00179615` | obj_instantiate_composite | H | Marks composite (obj\[0x1B\] bit0), resets each sub-heap cursor to its base, clears only the H5 record range, builds members (1796F2) and the render list (1794D2) ... |
| `sw:00179dd8` | obj_route_member | H | Corrected: if member b is an empty placeholder (type 0) with a's n_in/n_out, b's entry gets zero_outputs, then b's entry object = a's object and its entries are ... |
| `sw:0017a099` | mem_init | H | Registers 5 small pools 0x96754..0x96BA4 (table DM 0x96748: 5 bases, 5 sizes) at DM 0x9DA20, then 9 heaps {base,end,cur} at DM 0x9DA2F..0x9DA49, zero-fills each ... |
| `sw:0017a3e1` | id_trie_lookup | H | 16-way nibble trie lookup (table, id) -> record pointer; used for primitives (DM 0x9DA51) and ops (DM 0xC7FE9) |
| `sw:0017b300` | sdram_pools_init | H | Clears and registers 6 more SDRAM pools at DM 0xE39FB.. ({base,end,cur}): 0x12E7D2A..0x135DF30 (+0x2E words at 0x12E7CFC); highest statically used SDRAM address 0x135DF2F |
| `sw:0017bb1a` | api_apply_class_blob | H | First check: blob word 0 must be 3 (else error); then flag bits of word 1 select the relocation pass |
| `sw:0017bfb7` | prim9c51_process_c | H | (in, out, obj): instance DM\[3\] = in, DM\[4\] = out, calls sw:13B65C(instance) |
| `sw:0060b6c1` | prim_registry_init | H | Inits trie DM 0x9DA51 (nodes from 0x200910) and inserts the first 0xCA = 202 records at 0x200000 (count at sw:60B6CF: R2 = 0x650), then mem_init |
| `sw:0060b7b4` | id_trie_insert | H | Inserts (id, record) into a nibble trie, allocating 0x20-word nodes |
| `sw:00613387` | prim822_set_param | H | Stomp 0x611DDD role (registry +4, obj\[0x22\]): (pid, valueptr, obj): pid 5..0x90 -> DM\[pid\], DM\[3\]=1; pid 2..4 -> DM\[0..2\] (+PM\[0..2\] when DM 0xC74A0 set); pid ... |
| `sw:0061343a` | prim822_init | H | Stomp 0x611E90 role. Clears DM\[0..0x90\], PM\[0..0xC\] (fixed sizes), DM\[3\]=1, DM\[4\]=0, and global scratch DM 0xE3FC8 (12) and 0xE3FD4 (10) |
| `sw:0061349e` | prim822_reset | H | Stomp 0x611EF4 role (registry +3, obj\[0x21\]). Clears PM\[3..12\]; called while the member is disabled at each list rebuild |
