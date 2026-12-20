"""RAM trial: log the engine's change notifiers and the store object's API (m4/cb_log.s) on a Floor running 3.80.0 or an
image built from it (the version knob v6 image included), to find the stock routines behind a controller assignment
and a snapshot value. Nothing is installed: A RESTART UNDOES ALL OF IT (the callback words are RAM the firmware sets at
start, the store sites are the SDRAM copy of the program, rewritten at start). Dry run by default: without --go it
opens no connection and prints its reads and writes.

  cb_log_live.py plan  IMAGE.hxf [--set A|B] [--hooks notify,store] [--log SITE,...|set|all]
  cb_log_live.py state IMAGE.hxf --go     the reads only: the engine, its ten callback words, the store sites, the range
  cb_log_live.py on    IMAGE.hxf --go [--set A|B|C|D|E|F] [--hooks notify,store] [--log SITE,...|set|all]
                                          [--dump SITE:rN[+rM],...|set] [--ret SITE:rN+rM,...|set]
                                          [--lr SITE[+SITE]:LO-HI|set|none] (those sites logged only when called
                                          from LO..HI - 1; counted always)
                                          the reads, then the module (bulk) and the chosen groups' words, one at a time,
                                          each read back (default --hooks notify; --log: the store sites whose calls are
                                          logged, all of them are counted; set: the set's less HOT; default none)
  cb_log_live.py log   IMAGE.hxf --go --set X --log ... [--dump ...] [--ret ...] [--lr ...]
                                          while on: change which sites are logged / dumped (no new `on`)
  cb_log_live.py peek  IMAGE.hxf ADDR LEN --go   read only: LEN bytes at ADDR (SDRAM), as words
  cb_log_live.py scan  IMAGE.hxf V1,V2,... [FROM TO] --go   read only: the words holding those floats (all SDRAM)
  cb_log_live.py save  IMAGE.hxf ADDR LEN FILE --go         read only: LEN bytes at ADDR into FILE
  cb_log_live.py clear IMAGE.hxf --go     the ring's count and every call count to 0 (the next action's alone)
  cb_log_live.py trace IMAGE.hxf --go     read the counts and the ring and decode them
  cb_log_live.py off   IMAGE.hxf --go     every word this trial moved back, the other way round
--set A|B|C|D|E|F: which 32 store sites (SETS; default A). --dump: also log the 48 B a logged site's rN points at. state, clear, trace and off work whichever set is on.

IMAGE.hxf is the image on the unit (its .live.json beside it, or HX_LIVE_JSON). The notifiers' code
(0x2813b488..0x2813bf30) must be the stock's (NOTIFY_SHA256), and each store site's first word the image's.

notify: the notifiers load callback word k from engine + 0x42b0 + 4 k (engine: the word at 0x284e5758) and call it
with r0 = the message on their stack (NOTIFIERS). Thunk k counts the call, skips the level meters' codes 0x280c,
0x290c, 0x2b0e (counted apart, not logged), logs the rest, and goes on to the original callback with the registers as
they were. A word that is 0 is left. On the Floor every word holds one routine (0x2808f709 / 0x2808f6fd).

store: SETS[--set], functions called with r0 = engine + 0x505c (the parameter store: 0x28120ea4 stores a knob turn),
those whose first four bytes are whole instructions using neither pc nor a branch (checked here): their first word
becomes a b.w to thunk k, which counts the call, logs r0-r3, the caller's first four stack words and its return address
when --log names the site, then runs the four bytes and goes on at the function + 4. A site is moved by one aligned
word write (patch_atomic); a task stopped between two 16-bit instructions of those four bytes at that moment would
resume in the b.w's second half: the sites with a 32-bit first instruction cannot be caught so. No site carries an
image module's hook or comes within 8 bytes of the version knob's six (V6_HOOKS).

Where: the module at TBASE (0x28064000, 4 KB to 0x28065000, the version knob trial's range: FIRMWARE_MAP e2-copy,
nothing writes it at run time), its ring from TBASE + 0x800. The reads refuse a range holding anything but the image's
bytes or this module (another trial's module there may be hooked).

Reads first (floor_peek): the engine word (SDRAM, word aligned); the ten words (clean: 0 or an odd address outside the
range; on: thunk k); each store site's word (clean: the image's; on: the b.w to thunk k); the range. `on` refuses
unless all is clean; `off` puts back only the words that hold this trial's: the store sites the image's, the callback
words cb_orig as read from the module on the unit (each an odd address outside the range).
"""
import hashlib
import json
import os
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FLOOR = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, FLOOR)

SRC = os.path.join(FLOOR, "m4", "cb_log.s")
SYMBOLS = ("cb_thunks", "st_thunks", "cb_common", "st_common", "cb_orig", "cb_mask", "cb_calls", "cb_skipped", "cb_skip",
           "st_mask", "st_calls", "st_entry", "cb_offs", "st_offs", "dump_offs", "st_dump", "st_ret", "ret_offs", "res_offs", "st_rlr", "st_rptr", "ret_thunks",
           "st_lrf", "cb_end")
TBASE, TEND = 0x28064000, 0x28065000
RING, N, MAGIC = 0x800, 127, 0x474C4243
ENGINE_PTR = 0x284E5758
SLOT0, NSLOT, NSKIP, NSITE, ST_SIZE = 0x42B0, 10, 4, 32, 24
SKIP = (0x280C, 0x290C, 0x2B0E)                              # the level meters (0x2814bd60 / bf28): counted, not logged
NOTIFY = (0x2813B488, 0x2813BF30)
NOTIFY_SHA256 = "45a101997e82140f839a7c7856151435c05335c4af03d60f171d2cdd88977019"
OFFS = (4, 8, 12, 16, 20, 24, 28, 32, 36, 0xB0, 0xB4, 0xB8, 0xBC, 0xC0, 0)
ST_OFFS = (16, 20, 24, 28, 40, 44, 48, 52, 36)
DUMP_OFFS = tuple(range(0, 48, 4))
RET_OFFS = tuple(range(0, 96, 4))
RES_OFFS = (16, 20, 24)
NRET = 4                                                   # sites 0..3 of a set may be followed to their return
# (entry, callback word offset, message code (None: built otherwise), push count, sub sp, the functions calling it)
NOTIFIERS = (
    (0x2813B488, 0x42B0, 0x0704, 4, 0xA8, "0x281388c8 0x28138aa4 0x28138cd0 0x28138f94 0x28139144 0x281392f4"),
    (0x2813B4C0, 0x42B4, 0x0B05, 5, 0xAC, "0x28139f94"),
    (0x2813B500, 0x42B8, 0x1506, 6, 0xA8, "0x2813a034"),
    (0x2813B55C, 0x42B4, 0x1205, 5, 0xAC, "0x2813a134"),
    (0x2813B5A4, 0x42B4, 0x1205, 6, 0xA8, "0x2814849c"),
    (0x2813B638, 0x42B0, 0x0804, 4, 0xA8, "0x281388c8 0x28138aa4 0x28138cd0 0x28138f94 0x28139144 0x281392f4"),
    (0x2813B670, 0x42B8, 0x1606, 6, 0xA8, "0x2813a3bc"),
    (0x2813B6CC, 0x42B4, 0x2F05, 5, 0xAC, "0x281388c8 0x28138aa4"),
    (0x2813B980, 0x42B4, 0x0F05, 4, 0xA8, "0x28147e94 (the type change)"),
    (0x2813B9B8, 0x42B4, 0x1005, 3, 0xAC, "0x2813a63c"),
    (0x2813B9EC, 0x42B4, 0x1105, 5, 0xAC, "0x280c68bc 0x2813a894"),
    (0x2813BA30, 0x42B4, 0x1105, 6, 0xA8, "0x281483d0"),
    (0x2813BA7C, 0x42B8, 0x1406, 6, 0xA8, "0x2814b134 (knob turn) 0x2814a3dc (reset) 0x28137944 0x2813f74c 0x2814aca8"),
    (0x2813BAD4, 0x42BC, 0x1707, 5, 0xAC, "0x28139ac0"),
    (0x2813BB14, 0x42C0, 0x1808, 5, 0xAC, "0x28139c4c"),
    (0x2813BB54, 0x42C4, 0x1909, 5, 0xAC, "0x2813ae68 0x2813b360"),
    (0x2813BB9C, 0x42C8, 0x1A0A, 4, 0xA8, "0x2813afbc"),
    (0x2813BBD8, 0x42CC, 0x280C, 6, 0xA8, "0x2814bd60 (meters)"),
    (0x2813BC4C, 0x42CC, 0x290C, 6, 0xA8, "0x2814bd60 (meters)"),
    (0x2813BCC0, 0x42D0, None, 6, 0xA8, "0x2814bf60"),
    (0x2813BD20, 0x42D4, 0x2A0E, 6, 0xA8, "0x2814be90 (meters)"),
    (0x2813BD94, 0x42D4, 0x2B0E, 6, 0xA8, "0x2814bf28 (meters)"),
    (0x2813BE0C, 0x42C8, 0x1C0B, 4, 0xA8, "0x2813b250"),
    (0x2813BE48, 0x42C8, 0x1E0B, 4, 0xA8, "0x2813b2d8"),
    (0x2813BE84, 0x42C8, 0x200B, 4, 0xA8, "0x2813b0ac"),
    (0x2813BEBC, 0x42C8, 0x220B, 4, 0xA8, "0x2813b134"),
    (0x2813BEF8, 0x42C8, 0x230B, 5, 0xAC, "0x2813b1bc"),
)
# The store object's API: the functions the stock calls with r0 = engine + 0x505c (2026-12-19 scan of every
# `add rX, rY, #0x5000; adds rX, #0x5c` and the calls after it), less those that cannot take a b.w (a branch or pc in
# the first four bytes) and the generic ones (memcpy 0x281564a4, a compare, a veneer).
# The first recording's list (cb52793), all of it; `state` still wants these words to be the image's.
OLD_SITES = (0x28109CE8, 0x28118168, 0x2811A3F4, 0x2811AA04, 0x2811D024, 0x2811D06C, 0x2811D4EC, 0x2811D630,
             0x2811DC08, 0x2811DEAC, 0x2811ECDC, 0x2811EE40, 0x2811F078, 0x2811F20C, 0x2811FCCC, 0x281203D4,
             0x28120EA4, 0x28120F0C, 0x28120FBC, 0x281242A0, 0x281245C0, 0x281245C8, 0x28124E24, 0x281252AC,
             0x28125510, 0x281259D8, 0x28125AF4, 0x28125B88, 0x28125EA8, 0x28125F90, 0x2813A450, 0x2814C0F8)
# The second recording (2026-12-18), two sets run one after the other (--set A, then --set B), 32 sites each.
# CORE in both: the store sites the first recording saw called, and the routines it found around them: 0x2814b360 the
# Min/Max edit (and 0x2814b238 under it; called from 0x2807e0a4 / 0x2807e400, the assign screen's knob paths, hooked
# too), 0x2813ec30 the snapshot recall's store, 0x28137944 its 0x1406 sender, 0x28148154 / 0x280fe4e0 the snapshot
# change (0x28125af4's callers).
CORE = (0x28109CE8, 0x2811D4EC, 0x2811D630, 0x2811DC08, 0x2811ECDC, 0x2811EE40, 0x2811F20C, 0x2811FCCC, 0x28120EA4,
        0x281242A0, 0x281245C8, 0x28125AF4, 0x28125F90, 0x2814B360, 0x2814B238, 0x2807E0A4, 0x2807E400, 0x2813EC30,
        0x28148154, 0x280FE4E0, 0x28137944)
# A: the controller list's workers: 0x28141758 / 0x281418e0 (called by 0x28139ac0 / 0x28139c4c, which send 0x1707 /
# 0x1808, and by the type change's 0x28144f50, 0x28144bc0, 0x28142b0c, 0x281426a8), their siblings 0x281414ec /
# 0x28141368, 0x28144bc0, 0x28142b0c (a caller of both), the assign screen's own callees 0x28148088 0x280a80fc 0x28122a48 0x28139a24, and
# 0x281410f4 (under 0x281411f4, the type change's).
# B: the rest of the type change (0x28147dc8 -> 0x28144f50 0x281411f4 0x2813b778; 0x28144f50 -> 0x28143c40 0x2813d720
# 0x2813f3f4 0x2813eff0 0x2814e8b4) 0x281426a8 (another caller of both workers) and the assign screen's 0x280a5b28 0x280a8184.
# (0x28139ac0, 0x28139c4c, 0x28147dc8, 0x28148ccc and 0x28150be8 carry an image module's hook: not hookable here.)
SETS = {
    "A": CORE + (0x28141758, 0x281418E0, 0x281414EC, 0x28141368, 0x28144BC0, 0x28142B0C, 0x28148088, 0x280A80FC,
                 0x28122A48, 0x28139A24, 0x281410F4),
    "B": CORE + (0x28143C40, 0x2813D720, 0x28144F50, 0x281411F4, 0x2813B778, 0x280A5B28, 0x281426A8, 0x280A8184,
                 0x2813F3F4, 0x2813EFF0, 0x2814E8B4),
    # C (third recording): the records. 0x2807da4c the Controller knob (creates an entry: 0x28148088 then 0x2813ad64
    # with the record it built), 0x2807e0a4 / 0x2807e400 Min / Max (0x2814b360 -> 0x2814b238 -> 0x28122a48), the
    # Version step's drop (0x2813ec30, 0x28143c40, 0x2813b778) and the callees of 0x2813ad64 / 0x28143c40 / 0x28148088 /
    # 0x2814b360 not seen yet.
    "C": (0x28148088, 0x2813AD64, 0x2814B360, 0x2814B238, 0x28122A48, 0x28143C40, 0x2813EC30, 0x2813B778, 0x2807DA4C,
          0x2807E0A4, 0x2807E400, 0x28120EA4, 0x281242A0, 0x2811F20C, 0x2811ECDC, 0x2813CEE0, 0x2813E7C4, 0x2813DC5C,
          0x2813EBB4, 0x2813E990, 0x28140654, 0x28143B30, 0x2813C5E0, 0x28140D94, 0x2813EFF0, 0x2814714C, 0x2813EE40,
          0x28143A48, 0x28137944, 0x28125AF4, 0x28141758, 0x281418E0),
    # D (fourth recording): pass C showed 0x28148088 / 0x2813ad64 only look a parameter up (their record is the
    # parameter's reference {-2 or -3, its slot, 0}, built by 0x280926dc) and that the Controller knob assigns through
    # 0x280a8d68 (r0 = 0x280928ac(), r1 the controller, the reference and the block on the stack), which also serves
    # press-and-turn (0x280ab060) and calls the engine's 0x2814a834. D: 0x280a8d68, its callees, its other callers,
    # 0x2814a834 / 0x2814a770, Min / Max (0x2814b360, 0x28122a48), the step's drop and the knob turn (0x2814b134).
    "D": (0x280A8D68, 0x2814A834, 0x2814A770, 0x280A7314, 0x28107B70, 0x280BE96C, 0x280D9C34, 0x280A73C0, 0x280931B8,
          0x280BD490, 0x280CD194, 0x2807DA4C, 0x2814B360, 0x28122A48, 0x28143C40, 0x2813EC30, 0x2813B778, 0x28120EA4,
          0x28140654, 0x28143B30, 0x2813C5E0, 0x28143A48, 0x2807DEC0, 0x280A9114, 0x280A91D4, 0x280A9AA8, 0x280F5560,
          0x2814B134, 0x2814AD70, 0x2814A3DC, 0x280AEDA0),
    # E (fifth recording): the Controller Assign screen's query 0x2814a834(0, block, &info, &aux, ...) and its worker
    # 0x2814a664 (r2 / r3 the same two structures), followed to their return: what the query writes into info.
    # 0x2813ec30, the snapshot recall's store (record 0x282c0810 seen in the first recording), r1 / r2 dumped and followed.
    "E": (0x2814A834, 0x2814A664, 0x2813EC30),
    # F (sixth recording): a footswitch's Type (Latching / Momentary). 0x280a8c10(model, row) sends a row (its first
    # four bytes branch: hooked after its null check, at 0x280a8c14, r1 the row, followed to its return for the 72 B
    # row); 0x28138578 the engine call it makes for a block parameter's row (r3 -> slot, +0x38, +0x3c, +0x40 copied
    # from the row); 0x2807e770 the assign screen's knob routine for controllers 4..0x12 (it flips row +0x40 and calls
    # 0x280a8c10); 0x280ea058 the UI queue's post (its first word loads pc-relative: hooked at 0x280ea068, r0 the
    # code, r1 the 64 B message; logged only from LRF's callers); 0x280d2204 the UI's case that writes a footswitch's
    # type byte (fs + msg[8] + 0x2b = msg[0x10]; reached by a branch: r0-r3 only, its count and place in the ring);
    # 0x280be96c / 0x280bc85c the footswitch slot's registration.
    "F": (0x280A8C14, 0x28138578, 0x2807E770, 0x280EA068, 0x280D2204, 0x280BE96C, 0x280BC85C),
}
# `--dump set`: per set, the sites whose argument register points at a record (site: register 0..3); 48 B logged.
DUMPS = {"A": {}, "B": {},
         "C": {0x28148088: 2, 0x2813AD64: 2, 0x2814B360: 2, 0x2814B238: 2, 0x28122A48: 2, 0x28143C40: 2,
               0x2813EC30: 2},
         "D": {0x2814B360: 2, 0x28122A48: 2},
         "E": {0x2814A834: (2, 3), 0x2814A664: (2, 3), 0x2813EC30: (1, 2)},
         "F": {0x280A8C14: 1, 0x28138578: 3, 0x2807E770: 0, 0x280EA068: 1}}
# `--ret set`: per set, the sites followed to their return (site: (register of the 96 B dump, of the 48 B dump)).
RETS = {"E": {0x2814A834: (2, 3), 0x2814A664: (2, 3), 0x2813EC30: (1, 2)},
        "F": {0x280A8C14: (1,), 0x28138578: (3,)}}
# `--lr set`: per set, the sites logged only when the caller's lr is in lo..hi - 1 (one range for all): the UI queue's
# post is called all the time; F keeps the assign screen (0x2807c000..), 0x280a8c10's post and the footswitch code
# (..0x280c0000). `log --lr SITE[+SITE]:LO-HI` changes it while on; `--lr none` logs every call.
LRS = {"F": ((0x280EA068,), 0x2807C000, 0x280C0000)}
# `--log set`: the set's sites less those called hundreds of times an action (counted only).
HOT = (0x28109CE8, 0x2811D4EC, 0x2811D630, 0x2811DC08, 0x2811EE40, 0x2811FCCC, 0x281245C8)
# The installed version knob v6's hooks (each word and the ldr.w pc,[pc] before it): no site within 8 bytes of one.
V6_HOOKS = (0x28105698, 0x280AD36C, 0x280AD4C8, 0x280AD3B8, 0x280B0170, 0x280AB064)
LDR_PC = bytes.fromhex("dff800f0")                         # ldr.w pc, [pc, #0]: an image module's hook
TRACE_DOC = """cb_log trace. Counts since `on` or `clear`: per callback word, the skipped meter codes, per store site.
notify (T40..T44 a call): the word, the message code (0x1406 a value, ...), message words +8..+36, `ret` the routine
that called the notifier, `from` the notifiers that send that code on that word.
store (T50..T52 a call, only the sites `on --log` named): the site, r0 r1 r2 r3, the caller's stack words 0..3, `ret`.
dump (T58..T5B, after its call's T50, only the sites `on --dump` named): the 48 B at the named register, as words;
dump2 (T5C..T5F): the same at the second register. At the call's return (`on --ret`): ret (T60..T67) the 96 B at
the first register's entry value, ret2 (T68..T6B) 48 B at the second's, res (T6C) r0 r1 r2 as returned."""


def assemble():
    """-> (code, syms): cb_log.s assembled (zig, as version_knob.assemble), nothing written in the repository."""
    import zig_env
    with tempfile.TemporaryDirectory() as d:
        obj, binary = os.path.join(d, "m.o"), os.path.join(d, "m.bin")
        zig = [sys.executable, "-m", "ziglang"]
        env = zig_env.zig_env(os.path.join(d, "local-cache"))
        subprocess.run(zig + ["cc", "-target", "thumb-freestanding-eabi", "-mcpu=cortex_m4", "-c", SRC, "-o", obj],
                       check=True, timeout=300, env=env)
        subprocess.run(zig + ["objcopy", "-O", "binary", "-j", ".text", obj, binary], check=True, timeout=300, env=env)
        b, code = open(obj, "rb").read(), open(binary, "rb").read()
    shoff, = struct.unpack_from("<I", b, 0x20)
    ent, num, _ = struct.unpack_from("<HHH", b, 0x2E)
    secs = [struct.unpack_from("<10I", b, shoff + i * ent) for i in range(num)]
    syms = {}
    for s in secs:
        if s[1] == 2:
            st = secs[s[6]]
            for i in range(s[5] // 16):
                nm, val, _, info = struct.unpack_from("<IIIB", b, s[4] + 16 * i)
                name = b[st[4] + nm:].split(b"\0")[0].decode()
                if name in SYMBOLS:
                    syms[name] = val & ~1 if info & 0xF == 2 else val      # a function: its Thumb bit off
    check_layout(code, syms)
    return code, syms


def check_layout(code, syms):
    s = syms
    assert set(s) == set(SYMBOLS), sorted(set(SYMBOLS) ^ set(s))
    assert s["cb_thunks"] == 0 and s["st_thunks"] == 8 * NSLOT and s["cb_common"] == s["st_thunks"] + ST_SIZE * NSITE
    assert s["cb_orig"] % 4 == 0 and s["cb_mask"] == s["cb_orig"] + 4 * NSLOT and s["cb_calls"] == s["cb_mask"] + 4
    assert s["cb_skipped"] == s["cb_calls"] + 4 * NSLOT and s["cb_skip"] == s["cb_skipped"] + 4 * NSKIP
    assert s["st_mask"] == s["cb_skip"] + 2 * NSKIP and s["st_calls"] == s["st_mask"] + 4
    assert s["st_entry"] == s["st_calls"] + 4 * NSITE and s["cb_offs"] == s["st_entry"] + 4 * NSITE
    assert tuple(code[s["cb_offs"]:s["cb_offs"] + len(OFFS)]) == OFFS
    assert tuple(code[s["st_offs"]:s["st_offs"] + len(ST_OFFS)]) == ST_OFFS
    assert s["dump_offs"] == s["st_offs"] + len(ST_OFFS) and s["st_dump"] == s["dump_offs"] + len(DUMP_OFFS)
    assert tuple(code[s["dump_offs"]:s["dump_offs"] + len(DUMP_OFFS)]) == DUMP_OFFS
    assert code[s["st_dump"]:s["st_dump"] + NSITE] == bytes(NSITE) and s["st_dump"] % 4 == 0 and s["st_mask"] % 4 == 0
    assert s["st_ret"] == s["st_dump"] + NSITE and s["ret_offs"] == s["st_ret"] + NRET
    assert s["res_offs"] == s["ret_offs"] + len(RET_OFFS) and s["st_rlr"] % 4 == 0 and s["st_rptr"] == s["st_rlr"] + 4 * NRET
    assert tuple(code[s["ret_offs"]:s["ret_offs"] + len(RET_OFFS)]) == RET_OFFS
    assert tuple(code[s["res_offs"]:s["res_offs"] + len(RES_OFFS)]) == RES_OFFS
    assert code[s["st_ret"]:s["st_ret"] + NRET] == bytes(NRET) and code[s["st_rlr"]:s["st_rlr"] + 12 * NRET] == bytes(12 * NRET)
    assert s["ret_thunks"] < s["cb_orig"]
    assert s["st_lrf"] == s["st_rptr"] + 8 * NRET and code[s["st_lrf"]:s["st_lrf"] + 12] == bytes(12)
    assert s["cb_end"] == s["st_lrf"] + 12
    assert struct.unpack_from(f"<{NSKIP}H", code, s["cb_skip"]) == SKIP + (0xFFFF,) * (NSKIP - len(SKIP))
    assert len(code) == s["cb_end"] <= RING and RING + 16 + 16 * N <= TEND - TBASE
    for k in range(NSLOT):                      # push {r0-r4, lr}; movs r4, #k; b.n cb_common; nop
        t = code[8 * k:8 * k + 8]
        assert t[:2] == b"\x1f\xb5" and t[2:4] == bytes([k, 0x24]) and t[6:] == b"\x00\xbf", (k, t.hex())
    for k in range(NSITE):                      # push; movs r4, #k; bl st_common; pop.w; (4 B); ldr.w pc, [pc]; (word)
        t = code[s["st_thunks"] + ST_SIZE * k:s["st_thunks"] + ST_SIZE * (k + 1)]
        assert t[:2] == b"\x1f\xb5" and t[2:4] == bytes([k, 0x24]) and t[8:12] == bytes.fromhex("bde81f40"), k
        assert t[12:16] == bytes.fromhex("00bf00bf") and t[16:20] == bytes.fromhex("dff800f0") and t[20:] == bytes(4), k


def bw(at, to):
    """The Thumb-2 b.w at `at` to `to`, as the word in memory."""
    off = to - (at + 4)
    assert off % 2 == 0 and -(1 << 24) <= off < (1 << 24)
    s, i1, i2 = (off >> 24) & 1, (off >> 23) & 1, (off >> 22) & 1
    j1, j2 = 1 - (i1 ^ s), 1 - (i2 ^ s)
    return struct.pack("<HH", 0xF000 | (s << 10) | ((off >> 12) & 0x3FF),
                       0x9000 | (j1 << 13) | (j2 << 11) | ((off >> 1) & 0x7FF))


def replayable(at, b):
    """b, the first four bytes at `at`: whole instructions that use neither pc nor a branch (they run in the thunk)."""
    import capstone
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB | capstone.CS_MODE_MCLASS)
    ins = list(md.disasm(b, at))
    if sum(i.size for i in ins) != 4:
        return False
    for i in ins:
        m = i.mnemonic.split(".")[0]
        if m in ("b", "bl", "blx", "bx", "cbz", "cbnz", "tbb", "tbh", "adr", "svc", "bkpt") or m.startswith("it") or \
                m.startswith("b") and len(m) <= 3 and m not in ("bic", "bfi", "bfc") or "pc" in i.op_str:
            return False
    return True


def thunk(syms, k):
    return (TBASE + syms["cb_thunks"] + 8 * k) | 1


def rn(b):
    return "+".join(f"r{r}" for r in ((b,) if isinstance(b, int) else b))


def regs(b):
    """register or (register, register), each 0..3 -> the byte n | m << 4 (n, m the register + 1; 0 none)."""
    b = (b,) if isinstance(b, int) else tuple(b)
    assert 1 <= len(b) <= 2 and all(0 <= r <= 3 for r in b), b
    return (b[0] + 1) | ((b[1] + 1) << 4 if len(b) == 2 else 0)


class Plan:
    """What the trial reads and writes for an image, worked out offline."""
    def __init__(self, hxf, set_="A"):
        import stage_main as sm
        data, _ = sm.pa.load_l6ia_from_any(hxf)
        self.hxf_md5 = hashlib.md5(open(hxf, "rb").read()).hexdigest()
        self.im = im = sm.Image(sm.pa.get_entry_swapped(data, 0))
        got = hashlib.sha256(im.rd(NOTIFY[0], NOTIFY[1] - NOTIFY[0])).hexdigest()
        assert got == NOTIFY_SHA256, "the notifiers' code is not the stock's in this image"
        code, self.syms = assemble()
        self.fixed = self.syms["cb_orig"]                    # the code and the thunks; from cb_orig on: words and counts
        self.set = set_
        self.codes, self.trials, self.drops = {}, {}, {}
        st = self.syms["st_thunks"]
        for name, want in SETS.items():                      # every set's module: the reads and `off` know them all
            sites = [a for a in want if self.hookable(a)]
            assert len(sites) <= NSITE and len(set(sites)) == len(sites), name
            self.drops[name] = [a for a in want if a not in sites]
            c = bytearray(code)
            for k, a in enumerate(sites):
                c[st + ST_SIZE * k + 12:st + ST_SIZE * k + 16] = im.rd(a, 4)
                struct.pack_into("<I", c, st + ST_SIZE * k + 20, (a + 4) | 1)
                struct.pack_into("<I", c, self.syms["st_entry"] + 4 * k, a)
            self.codes[name] = (sites, bytes(c))
            self.trials[name] = {a: bw(a, TBASE + st + ST_SIZE * k) for k, a in enumerate(sites)}
        self.sites, self.code = self.codes[set_]
        self.dropped = self.drops[set_]
        self.range = im.rd(TBASE, TEND - TBASE)
        # the words the reads check: every set's sites and the first recording's; clean = the image's bytes
        self.watch = sorted(set(OLD_SITES) | {a for s, _ in self.codes.values() for a in s})
        self.site_image = {a: im.rd(a, 4) for a in self.watch}
        self.site_trial = self.trials[set_]

    def hookable(self, a):
        """a's first word may become a b.w: aligned, whole instructions without pc or a branch, no image module's hook
        (an ldr.w pc,[pc] there or just before) and no closer than 8 bytes to one of the version knob's six."""
        im = self.im
        if a % 4 or not replayable(a, im.rd(a, 4)) or LDR_PC in (im.rd(a - 4, 4), im.rd(a, 4)):
            return False
        return all(a + 4 <= h - 4 - 8 or a >= h + 4 + 8 for h in V6_HOOKS)

    def module(self, origs, log=(), dump=None, ret=None, lr=None):
        """dump: {site: register or (register, register)} (logged sites only): the 48 B each points at, at entry.
        ret: {site: (register, register)} (logged sites 0..NRET-1): at return, 96 B at the first's entry value, 48 B at
        the second's, and r0-r2. lr: (sites, lo, hi): those logged only when called from lo..hi - 1."""
        c = bytearray(self.code)
        if lr:
            sites, lo, hi = lr
            assert lo < hi and all(a in self.sites for a in sites), lr
            struct.pack_into("<3I", c, self.syms["st_lrf"], sum(1 << self.sites.index(a) for a in sites), lo, hi)
        struct.pack_into(f"<{NSLOT}I", c, self.syms["cb_orig"], *origs)
        struct.pack_into("<I", c, self.syms["st_mask"], sum(1 << self.sites.index(a) for a in log))
        for a, b in (dump or {}).items():
            assert a in log, hex(a)
            c[self.syms["st_dump"] + self.sites.index(a)] = regs(b)
        for a, b in (ret or {}).items():
            assert a in log and self.sites.index(a) < NRET, hex(a)
            c[self.syms["st_ret"] + self.sites.index(a)] = regs(b)
        return bytes(c)

    def print(self, hooks=("notify",), log=(), dump=None, ret=None, lr=None):
        print(f"image md5 {self.hxf_md5}; the notifiers' code is the stock's; module {len(self.code)} B at {TBASE:#x}, "
              f"ring {TBASE + RING:#x} ({N} records); set {self.set}: {len(self.sites)} store sites"
              + (f" (left out: {' '.join(hex(a) for a in self.dropped)})" if self.dropped else ""))
        print("READS (floor_peek):")
        print(f"  {ENGINE_PTR:#010x}  the engine (SDRAM, word aligned)")
        print(f"  engine + {SLOT0:#x} .. + {SLOT0 + 4 * NSLOT - 4:#x}  the ten callback words: 0 or an odd address "
              f"outside {TBASE:#x}..{TEND:#x} (clean), thunk k (on)")
        print(f"  the {len(self.sites)} store sites' first words: the image's (clean), the b.w to thunk k (on)")
        print(f"  {TBASE:#010x} {TEND - TBASE} B  the image's bytes, or this module left")
        print(f"WRITES (floor_poke), each read back; hooks {','.join(hooks)}; store sites logged: "
              f"{' '.join(hex(a) for a in log) or 'none (counted only)'}" +
              (f"; dumps (48 B at): {' '.join(f'{a:#x}:{rn(r)}' for a, r in dump.items())}" if dump else "") +
              (f"; followed to return: {' '.join(f'{a:#x}:{rn(r)}' for a, r in ret.items())}" if ret else "") +
              (f"; logged only from {lr[1]:#x}..{lr[2]:#x}: {' '.join(hex(a) for a in lr[0])}" if lr else ""))
        print(f"  {TBASE:#010x} module {len(self.code)} B (bulk; cb_orig = the callback words as read), the ring's header 0")
        if "notify" in hooks:
            for k in range(NSLOT):
                print(f"  engine + {SLOT0 + 4 * k:#x}: {thunk(self.syms, k):#010x} (thunk {k}; a word of 0 stays 0)")
        if "store" in hooks:
            for a in self.sites:
                print(f"  {a:#010x}: {self.site_image[a].hex()} -> {self.site_trial[a].hex()} (b.w to its thunk)")
        print("OFF: the store sites the other way round, then the callback words (cb_orig[k]), k 9 .. 0")


def engine(rd):
    e = struct.unpack("<I", rd(ENGINE_PTR, 4))[0]
    return e if e % 4 == 0 and 0x28000000 <= e and e + SLOT0 + 4 * NSLOT <= 0x29F04000 else None   # SDRAM, under the top


def slots(plan, rd, e):
    """-> [(k, address, word, kind)]: kind "image" (0 or an odd address outside the range), "trial" (thunk k), "other"."""
    out = []
    for k in range(NSLOT):
        a = e + SLOT0 + 4 * k
        w = struct.unpack("<I", rd(a, 4))[0]
        kind = "trial" if w == thunk(plan.syms, k) else \
            "image" if w == 0 or (w & 1 and not TBASE <= w - 1 < TEND) else "other"
        out.append((k, a, w, kind))
    return out


def sites(plan, rd):
    """-> [(address, kind)] for every set's sites and the first recording's: "image", "trial" (the b.w to its thunk in
    any set's module) or "other"."""
    out = []
    for a in plan.watch:
        g = rd(a, 4)
        out.append((a, "image" if g == plan.site_image[a] else
                    "trial" if any(t.get(a) == g for t in plan.trials.values()) else "other"))
    return out


def set_on_unit(plan, got):
    """-> the set whose module `got` (the range's bytes, the fixed part at least) holds, or None."""
    for name, (_, code) in plan.codes.items():
        if got[:plan.fixed] == code[:plan.fixed]:
            return name
    return None


def state(plan, rd):
    e = engine(rd)
    if e is None:
        return "other", None, [f"BAD engine word at {ENGINE_PTR:#x}: not an SDRAM address"]
    ss = slots(plan, rd, e)
    st_ = sites(plan, rd)
    kinds = [s[3] for s in ss] + [k for _, k in st_]
    st = "other" if "other" in kinds else "clean" if set(kinds) == {"image"} else "on"
    on_n = [k for k, _, w, kind in ss if kind == "trial"]
    on_s = [a for a, kind in st_ if kind == "trial"]
    lines = [f"engine {e:#x}; callback words " + " ".join(f"{w:#x}" for _, _, w, _ in ss),
             f"notify hooks on: {len(on_n)} of {sum(1 for s in ss if s[2])}; store sites on: {len(on_s)} of "
             f"{len(st_)}" + ("; other words: " + " ".join(f"{a:#x}" for a, k in st_ if k == "other")
                              if any(k == "other" for _, k in st_) else ""),
             f"state: {st}"]
    return st, ss, lines


def reads(plan, rd):
    st, ss, lines = state(plan, rd)
    ok = st == "clean"
    if st == "on":
        lines.append("the trial is on (or half): `off` first (or a restart)")
    got = rd(TBASE, TEND - TBASE)
    left = left_by(plan, got)
    good = got == plan.range or left is not None
    ok &= good
    lines.append(f"{'ok ' if good else 'BAD'} trial range {TBASE:#x}..{TEND:#x}" +
                 (f" ({left}, left)" if left else "" if good else " (another module: a restart)"))
    if left and vk_left(got):
        good, line = vk_hooks_image(plan, rd)
        ok &= good
        lines.append(line)
    return ok, ss, lines


# An earlier cb_log module `off` left at TBASE (no word points into it once the state is clean, so `on` may write over
# it, its old ring included): (what, its code's length (to cb_orig), sha256 of that code)
LEFT = (("cb_log 025876f", 0xE8, "725820440098b9f6937ca50e1fcef7b193ed9fb4c60b2ee1868c7fa1c3380cb5"),
        ("cb_log cb52793 (as built for the v6 image)", 0x450,
         "724fcec9798d489ee1b89e527014f8641c9b6a65c8bb90244f5b24d7b03e6583"),
        ("cb_log b195304 set A (v6 image)", 0x450, "88cdcb47f2a948a831bcf86372fb2ff2fadcaaab134d880074dc85831a9a9cdc"),
        ("cb_log b195304 set B (v6 image)", 0x450, "58a998cfc5b7533a6d76519c319d96ccee1f26c2482196cc605eb15f6ef49cd7"),
        ("cb_log dd37c41 set A (v6 image)", 0x484, "83d7705f2a4fc87071ef72404eab1edcae29ce44899a9fc8438893373fe4636d"),
        ("cb_log dd37c41 set B (v6 image)", 0x484, "8cf6495fb6096cf7f02af7ec825dabb240b47fbaed752b91e3e6263f6553c675"),
        ("cb_log dd37c41 set C (v6 image)", 0x484, "914fcffac409be6417324debf2593ec35d5b58cf49d4d08e454a85a6f3a6d816"),
        ("cb_log dd37c41 set D (v6 image)", 0x484, "41ad34af41b2a1bf9201de471562a555e962410eeacad061df37133c842ee2a5"))
# A version knob trial module left at TBASE (version_knob_live `off` leaves it): accepted only while the version knob's
# six hook words (V6_HOOKS) are the image's, so nothing runs it. (what, its fixed part's length (to vk_bound), sha256 of
# that part as version_knob_live built it for the v6 image, md5 a73c417e...)
LEFT_VK = (("version knob v7 trial (02facda, vk_emask 0x6)", 3648,
            "9b3ddfeae9079c7bd59a754b5459669f0b0cf0703d6e8de057dd28cbe36c926a"),
           ("version knob v7.1 trial (514e400, vk_emask 0x6)", 3660,
            "e430a7de9a36a64f73cf3f360fc78f50c8bcc608807c2870d2eb43d6e8f64bdf"),
           ("version knob v7.2 trial (footswitch type, vk_emask 0x6)", 3728,
            "fcd678a0c2027ae35801519c7073e03fbaf6393d1ce66c26b2b29881a3d1a274"))


def vk_left(got):
    """-> the LEFT_VK entry whose module `got` (the range's bytes) holds, or None."""
    for what, fixed, sha in LEFT_VK:
        if hashlib.sha256(got[:fixed]).hexdigest() == sha:
            return what
    return None


def vk_hooks_image(plan, rd):
    """-> (ok, line): the version knob's six hook words read as the image's (no hook points at a module left)."""
    bad = [h for h in V6_HOOKS if rd(h, 4) != plan.im.rd(h, 4)]
    return not bad, (f"{'ok ' if not bad else 'BAD'} version knob hook words: " +
                     ("the image's" if not bad else "not the image's at " + " ".join(f"{h:#x}" for h in bad) +
                      " (`version_knob_live.py off` first)"))


def left_by(plan, got):
    """-> which module `got` (the range's bytes) holds: this one (whatever its words and ring hold), an earlier cb_log
    one (LEFT), or None."""
    name = set_on_unit(plan, got)
    if name:
        return "this module" if name == plan.set else f"this tool's set {name} module"
    for what, fixed, sha in LEFT:
        if hashlib.sha256(got[:fixed]).hexdigest() == sha:
            return f"the {what} module"
    vk = vk_left(got)
    return f"the {vk} module" if vk else None


def on(plan, rd, poke, ss, hooks=("notify",), log=(), dump=None, ret=None, lr=None):
    """ss: the callback words as `reads` found them (clean). The module, then the chosen groups' words."""
    mod = plan.module([w for _, _, w, _ in ss], log, dump, ret, lr)
    poke.write_bulk(TBASE, mod)
    poke.write_bulk(TBASE + RING, bytes(16))
    if rd(TBASE, len(mod)) != mod or rd(TBASE + RING, 16) != bytes(16):
        return [f"STOP: the module at {TBASE:#x} does not read back; no word moved"]
    out = [f"module at {TBASE:#x} ({len(mod)} B), read back"]
    if "notify" in hooks:
        for k, a, w, _ in ss:
            if w == 0:
                out.append(f"word {k} at {a:#x} is 0 (no listener): left")
                continue
            b = struct.pack("<I", thunk(plan.syms, k))
            if rd(a, 4) != struct.pack("<I", w):
                return out + [f"STOP: word {k} at {a:#x} changed since the reads; the words above are the trial's: `off`"]
            poke.patch_atomic(a, b)
            if rd(a, 4) != b:
                return out + [f"STOP: word {k} at {a:#x} reads {rd(a, 4).hex()}; the words above are the trial's: `off`"]
            out.append(f"word {k} at {a:#x}: {w:#x} -> {thunk(plan.syms, k):#x}, read back")
    if "store" in hooks:
        for a in plan.sites:
            b = plan.site_trial[a]
            if rd(a, 4) != plan.site_image[a]:
                return out + [f"STOP: store site {a:#x} is not the image's; the words above are the trial's: `off`"]
            poke.patch_atomic(a, b)
            if rd(a, 4) != b:
                return out + [f"STOP: store site {a:#x} reads {rd(a, 4).hex()}; the words above are the trial's: `off`"]
        out.append(f"{len(plan.sites)} store sites -> their thunks, read back")
    return out


def off(plan, rd, poke):
    st, ss, lines = state(plan, rd)
    if ss is None:
        return lines
    if st == "clean":
        return lines + ["the unit's own words already: nothing written"]
    out = lines
    for a, kind in reversed(sites(plan, rd)):
        if kind == "trial":
            poke.patch_atomic(a, plan.site_image[a])
            if rd(a, 4) != plan.site_image[a]:
                return out + [f"STOP: store site {a:#x} reads {rd(a, 4).hex()}: restart the unit"]
            out.append(f"back: store site {a:#x}")
    if any(kind == "trial" for *_, kind in ss):
        mod = rd(TBASE, len(plan.code))
        if set_on_unit(plan, mod) is None:
            return out + [f"STOP: no cb_log module at {TBASE:#x} to take the originals from: restart the unit"]
        origs = struct.unpack_from(f"<{NSLOT}I", mod, plan.syms["cb_orig"])
        for k, a, w, kind in reversed(ss):
            if kind != "trial":
                continue
            o = origs[k]
            if not (o & 1 and not TBASE <= o - 1 < TEND):
                return out + [f"STOP: cb_orig[{k}] = {o:#x} is not a callback: restart the unit"]
            poke.patch_atomic(a, struct.pack("<I", o))
            if struct.unpack("<I", rd(a, 4))[0] != o:
                return out + [f"STOP: word {k} at {a:#x} reads {rd(a, 4).hex()}: restart the unit"]
            out.append(f"back: word {k} at {a:#x} = {o:#x}")
    return out


def relog(plan, rd, poke, log=(), dump=None, ret=None, lr=None):
    """Which sites are logged (st_mask), dumped (st_dump) and filtered by caller (st_lrf), changed on the unit while
    the trial is on: the filter first, then one aligned word, then the 32 dump bytes 16 at a time, each read back. Only
    this set's module."""
    got = rd(TBASE, len(plan.code))
    if set_on_unit(plan, got) != plan.set:
        return [f"no set {plan.set} module at the trial's range (--set as for `on`): nothing written"]
    mod = plan.module(struct.unpack_from(f"<{NSLOT}I", got, plan.syms["cb_orig"]), log, dump, ret, lr)
    out = []
    for o, n in ((plan.syms["st_lrf"], 12), (plan.syms["st_mask"], 4), (plan.syms["st_dump"], 16),
                 (plan.syms["st_dump"] + 16, 16), (plan.syms["st_ret"], NRET)):
        poke.patch_atomic(TBASE + o, mod[o:o + n])
        if rd(TBASE + o, n) != mod[o:o + n]:
            return out + [f"STOP: {TBASE + o:#x} reads {rd(TBASE + o, n).hex()}"]
    return out + [f"logged now: {' '.join(hex(a) for a in log) or 'none'}; dumps: "
                  f"{' '.join(f'{a:#x}:{rn(r)}' for a, r in (dump or {}).items()) or 'none'}; caller filter: " +
                  (f"{' '.join(hex(a) for a in lr[0])} from {lr[1]:#x}..{lr[2]:#x}" if lr else "none")]


def peek(rd, at, n):
    """Read-only: n bytes from `at` (SDRAM below 0x29F04000), as words, 32 B a line."""
    assert 0x28000000 <= at and at + n <= 0x29F04000 and at % 4 == 0 and 0 < n <= 0x4000, (hex(at), n)
    b = rd(at, n)
    return [f"{at + o:#010x}  " + " ".join(f"{w:08x}" for w in struct.unpack_from(f"<{min(32, n - o) // 4}I", b, o))
            for o in range(0, n, 32)]


SCAN_LO, SCAN_HI, SCAN_STEP = 0x28000000, 0x29F04000, 0xA0000


def scan(rd, values, lo=SCAN_LO, hi=SCAN_HI, tol=2e-6):
    """Read-only: every aligned word in lo..hi that is a float within tol of one of `values` -> lines
    "address value  the 64 B around it". Reads 640 KB at a time."""
    assert SCAN_LO <= lo < hi <= SCAN_HI and lo % 4 == 0 and hi % 4 == 0
    out = []
    a = lo
    while a < hi:
        n = min(SCAN_STEP, hi - a)
        b = rd(a, n)
        fl = struct.unpack(f"<{n // 4}f", b)
        for i, f in enumerate(fl):
            if f == f and any(abs(f - v) <= tol for v in values):
                o = max(0, 4 * i - 32)
                ctx = b[o:o + 64]
                out.append(f"{a + 4 * i:#010x} {f:.6f}  @{a + o:#010x} " +
                           " ".join(f"{w:08x}" for w in struct.unpack_from(f"<{len(ctx) // 4}I", ctx)))
        a += n
    return out


def save(rd, at, n, path):
    """Read-only: n bytes from `at` into the file `path` (raw), 640 KB at a time."""
    assert SCAN_LO <= at and at + n <= SCAN_HI and at % 4 == 0 and 0 < n <= 0x2000000
    with open(path, "wb") as f:
        for o in range(0, n, SCAN_STEP):
            f.write(rd(at + o, min(SCAN_STEP, n - o)))
    return [f"saved {n:#x} B from {at:#x} to {path}"]


def clear(plan, rd, poke):
    """The ring's count and every count to 0, 16 B (or less) at a time."""
    if set_on_unit(plan, rd(TBASE, plan.fixed)) is None:
        return ["no cb_log module at the trial's range: nothing written"]
    s = plan.syms
    for lo, n in ((s["cb_calls"], 4 * (NSLOT + NSKIP)), (s["st_calls"], 4 * NSITE), (RING + 4, 4)):
        for o in range(0, n, 16):
            poke.patch_atomic(TBASE + lo + o, bytes(min(16, n - o)))
    calls, skipped, scalls, _ = counts(plan, rd)
    return [f"ring and counts 0 (read back: ring {struct.unpack('<I', rd(TBASE + RING + 4, 4))[0]}, "
            f"counts {sum(calls) + sum(skipped) + sum(scalls)})"]


def counts(plan, rd):
    s = plan.syms
    calls = struct.unpack(f"<{NSLOT}I", rd(TBASE + s["cb_calls"], 4 * NSLOT))
    skipped = struct.unpack(f"<{NSKIP}I", rd(TBASE + s["cb_skipped"], 4 * NSKIP))
    scalls = struct.unpack(f"<{NSITE}I", rd(TBASE + s["st_calls"], 4 * NSITE))
    entries = struct.unpack(f"<{NSITE}I", rd(TBASE + s["st_entry"], 4 * NSITE))
    return calls, skipped, scalls, entries


def decode(plan, rd):
    """-> (counts, [("notify", i, k, code, words +8..+36, return addresses, notifiers) |
    ("store", i, site, r0-r3 and the caller's stack words 0..3, return address)])."""
    cs = counts(plan, rd)
    ring = rd(TBASE + RING, 16 + 16 * N)
    magic, count = struct.unpack_from("<II", ring, 0)
    if magic != MAGIC:
        return cs, []
    recs = {}
    for i in range(max(0, count - N), count):
        w = struct.unpack_from("<4I", ring, 16 + 16 * (i % N))
        if w[0] >> 16 == i & 0xFFFF:
            recs[i] = w
    out = []
    for i in sorted(recs):
        w = recs[i]
        kind, k = w[0] & 0xFF, (w[0] >> 8) & 0xFF
        n = {0x40: 5, 0x50: 3, 0x58: 4, 0x5C: 4, 0x60: 8, 0x68: 4, 0x6C: 1}.get(kind, 0)
        if not n or any(i + j not in recs or recs[i + j][0] & 0xFFFF != (w[0] & 0xFFFF) + j for j in range(n)):
            continue
        words = [x for j in range(n) for x in recs[i + j][1:]]
        if kind == 0x40:
            vals = dict(zip(OFFS, words))
            code = vals[4] & 0xFFFF
            senders = [x for x in NOTIFIERS if x[1] == SLOT0 + 4 * k and (x[2] == code or x[2] is None)]
            lrs = sorted({vals[x[4] + 4 * x[3] - 4] for x in senders})
            out.append(("notify", i, k, code, [vals[o] for o in OFFS[1:9]], lrs, senders))
        elif kind == 0x50:
            out.append(("store", i, cs[3][k], words[:8], words[8]))
        else:
            out.append(({0x58: "dump", 0x5C: "dump2", 0x60: "ret", 0x68: "ret2", 0x6C: "res"}[kind], i, cs[3][k], words))
    return cs, out


def trace(plan, rd):
    (calls, skipped, scalls, entries), out = decode(plan, rd)
    lines = [TRACE_DOC, "notify calls per word: " + " ".join(f"{SLOT0 + 4 * k:#x}:{c}" for k, c in enumerate(calls)),
             "skipped (meters): " + " ".join(f"{c:#06x}:{n}" for c, n in zip(SKIP, skipped)),
             "store calls: " + (" ".join(f"{a:#x}:{n}" for a, n in zip(entries, scalls) if a and n) or "none")]
    for r in out:
        if r[0] == "notify":
            _, i, k, code, words, lrs, senders = r
            lines.append(f"{i:5d} T40 word {SLOT0 + 4 * k:#x} code {code:#06x}  " + " ".join(f"{x:08x}" for x in words) +
                         "  ret " + " ".join(f"{x:#x}" for x in lrs) +
                         "  from " + "; ".join(f"{x[0]:#x} <- {x[5]}" for x in senders))
        elif r[0] in ("dump", "dump2", "ret", "ret2", "res"):
            what, i, site, words = r
            tag = {"dump": "T58 dump ", "dump2": "T5C dump2", "ret": "T60 ret  ", "ret2": "T68 ret2 ", "res": "T6C res  "}
            lines.append(f"{i:5d} {tag[what]} {site:#x}  " + " ".join(f"{x:08x}" for x in words))
        else:
            _, i, site, words, lr = r
            lines.append(f"{i:5d} T50 store {site:#x}  r0-r3 " + " ".join(f"{x:08x}" for x in words[:4]) +
                         "  stack " + " ".join(f"{x:08x}" for x in words[4:]) + f"  ret {lr:#x}")
    return lines


def options(a):
    hooks, log, set_ = ("notify",), (), "A"
    if "--hooks" in a:
        hooks = tuple(a[a.index("--hooks") + 1].split(","))
        assert set(hooks) <= {"notify", "store"}, hooks
    if "--log" in a:
        log = a[a.index("--log") + 1]
    if "--set" in a:
        set_ = a[a.index("--set") + 1]
        assert set_ in SETS, f"--set: one of {' '.join(SETS)}"
    dump = a[a.index("--dump") + 1] if "--dump" in a else ""
    ret = a[a.index("--ret") + 1] if "--ret" in a else ""
    lr = a[a.index("--lr") + 1] if "--lr" in a else ""
    return hooks, log, set_, dump, ret, lr


def parse_lr(v, set_):
    """--lr set | none | SITE[+SITE]:LO-HI -> (sites, lo, hi) or None."""
    if not v or v == "none":
        return None
    if v == "set":
        return LRS.get(set_)
    s, r = v.split(":")
    lo, hi = (int(x, 16) for x in r.split("-"))
    return tuple(int(x, 16) for x in s.split("+")), lo, hi


def main():
    a = sys.argv[1:]
    go = "--go" in a
    hooks, log, set_, dump, ret, lr = options(a)
    pos = []
    skip = False
    for x in a:
        if skip:
            skip = False
        elif x in ("--hooks", "--log", "--set", "--dump", "--ret", "--lr"):
            skip = True
        elif x != "--go":
            pos.append(x)
    if len(pos) == 1:
        pos = ["plan"] + pos
    if pos and (pos[0] == "peek" and len(pos) == 4 or pos[0] == "scan" and len(pos) in (3, 5)
                or pos[0] == "save" and len(pos) == 5):
        cmd, hxf = pos[:2]
    elif len(pos) != 2 or pos[0] not in ("plan", "state", "on", "off", "clear", "trace", "log"):
        sys.exit(__doc__)
    else:
        cmd, hxf = pos
    plan = Plan(hxf, set_)
    log = tuple(plan.sites) if log == "all" else tuple(a for a in plan.sites if a not in HOT) if log == "set" else \
        tuple(int(x, 16) for x in log.split(",")) if log and log != "none" else ()
    assert set(log) <= set(plan.sites), f"--log: not store sites: {set(log) - set(plan.sites)}"
    if log and "store" not in hooks and cmd != "log":
        sys.exit("--log needs --hooks ...,store")
    def parse(v, table):
        if v == "set":
            return dict(table.get(set_, {}))
        return {int(x.split(":")[0], 16): tuple(int(r.lstrip("r")) for r in x.split(":")[1].split("+"))
                for x in v.split(",")} if v else {}
    dump, ret = parse(dump, DUMPS), parse(ret, RETS)
    for name, d in (("--dump", dump), ("--ret", ret)):
        if not set(d) <= set(log):
            sys.exit(f"{name}: not logged: {' '.join(hex(a) for a in set(d) - set(log))}")
    lr = parse_lr(lr, set_)
    if lr and not set(lr[0]) <= set(plan.sites):
        sys.exit(f"--lr: not store sites: {' '.join(hex(a) for a in set(lr[0]) - set(plan.sites))}")
    plan.print(hooks, log, dump, ret, lr)
    if cmd == "plan" or not go:
        print(f"\ndry run: nothing connected, nothing written (`{cmd}` needs --go)")
        return
    os.environ.setdefault("HX_LIVE_JSON", hxf + ".live.json")
    import floor_poke
    import floor_peek
    live = json.load(open(os.environ.get("HX_LIVE_JSON") or hxf + ".live.json"))
    assert live.get("hxf_md5") == plan.hxf_md5, "the live.json is not this image's"
    with floor_poke.Poke() as poke:
        pk = floor_peek.Peek(poke.ctl)
        try:
            if cmd == "trace":
                print("\n".join(trace(plan, pk.read)))
            elif cmd == "clear":
                print("\n".join(clear(plan, pk.read, poke)))
            elif cmd == "off":
                print("\n".join(off(plan, pk.read, poke)))
            elif cmd == "scan":
                lo, hi = (int(pos[3], 16), int(pos[4], 16)) if len(pos) == 5 else (SCAN_LO, SCAN_HI)
                print("\n".join(scan(pk.read, [float(x) for x in pos[2].split(",")], lo, hi)) or "no match")
            elif cmd == "save":
                print("\n".join(save(pk.read, int(pos[2], 16), int(pos[3], 0), pos[4])))
            elif cmd == "peek":
                print("\n".join(peek(pk.read, int(pos[2], 16), int(pos[3], 0))))
            elif cmd == "log":
                print("\n".join(relog(plan, pk.read, poke, log, dump, ret, lr)))
            else:
                ok, ss, lines = reads(plan, pk.read)
                print("\n".join(lines))
                if cmd == "on":
                    if not ok:
                        sys.exit("the unit is not clean: nothing written")
                    poke.enable_bulk()
                    print("\n".join(on(plan, pk.read, poke, ss, hooks, log, dump, ret, lr)))
        finally:
            pk.close()


if __name__ == "__main__":
    main()
