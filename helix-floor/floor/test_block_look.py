"""Emulator test of m4/block_look.bin (per-block looks) with m4/focus_emmc.bin pointed at it, as stage_main builds them."""
import os
import struct

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_LR, UC_ARM_REG_SP

import block_look
import focus_emmc
import nam_shown_emu

HERE = os.path.dirname(os.path.abspath(__file__))
FOCUS = open(os.path.join(HERE, "m4", "focus_emmc.bin"), "rb").read()
BASE, FB, STORE = focus_emmc.VA, 0x285a3f50, 0x400000
CAVE_AT = 0x1001fc00                      # the module in the seg0 cave (stage_main puts it wherever there is room)
STUBS = {0x281043e8: "sel", 0x28155f34: "memset", 0x28114a1c: "obj", 0x28148ccc: "desc", 0x1000504c: "read", 0x2813aab8: "param"}
S, N = 20, 800                            # N past the NAM preset ids (768 the highest)
SPP = (S * S * 2 + 511) // 512
FIRST = STORE + 12
BGFIRST, Y0, ROWS, BGN = 0x460000, 52, 8, 4
BGSPB = (ROWS * 1600 + 511) // 512
STORED_SEC, STORED_WORD = 0x45fffe, 0x281ee64c
NAM_IDS = (380, 383, 516, 517, 572, 768)  # A2 Lite, A2 Full, Light 16, the Full's engine, Lighter 14, Pedal
NAM_PID = 380                             # the NAM marker the store's header names (FNAM_PID)


def bg_section():
    slots = {5: 1, 9: 0, 7: 0xFF, **{pid: 0 for pid in NAM_IDS}}
    sec = b"HXBG" + struct.pack("<HHIHHHH", BGN, BGSPB, BGFIRST, Y0, ROWS, 0, 0) + bytes(4)
    return sec + bytes(slots.get(i, 0xFF) for i in range(N))


def stored_table(entries, n=640):
    t = b"HXSB" + struct.pack("<HH", n, 0) + bytes(0xFF if i not in entries else entries[i] for i in range(n))
    return t + bytes(1024 - len(t))


def machine(patched=True, blocks=None, stored=None, nam=True, image=None):
    """blocks: the card's 6 sectors at BL_SEC (bytes), or None (zeros: no table). image: [(va, bytes)], a whole built
    main program's segments (tests/test_floor_block_look.py) in place of the modules alone."""
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    for b, s in ((0x10000000, 0x100000), (0x28000000, 0x2000000), (0x20000000, 0x10000)):
        mu.mem_map(b, s)
    if image is not None:
        for va, data in image:
            mu.mem_write(va, data)
    else:
        focus = block_look.patched_focus(FOCUS, CAVE_AT) if patched else FOCUS
        mu.mem_write(BASE, focus)
        nam_shown_emu.module(mu)
        if patched:
            mu.mem_write(CAVE_AT, block_look.build(CAVE_AT))
    for a in STUBS:
        mu.mem_write(a, b"\x70\x47")
    mu.mem_write(0x20000100, b"\x70\x47")
    emmc = {}
    mp = [0xffff] * N
    mp[5], mp[9], mp[7] = 2, 0, 1
    for pid in NAM_IDS:
        mp[pid] = 0
    # (+4 u16 1, +6 u16 the picture count, as auto/floor_emmc_art.py build writes them: fe_pick takes no index past it)
    hdr = b"HXPC" + struct.pack("<HH", 1, 4) + bytes(8) + struct.pack("<HHI", S, N, FIRST) + struct.pack(f"<{N}H", *mp)
    hdr += bytes(12 * 512 - len(hdr))
    hdr = hdr[:2048] + bg_section() + hdr[2048 + len(bg_section()):]
    if nam:                                       # the NAM marker set: Model 3 -> picture 1
        tab = [0xFFFF] * 128
        tab[2] = 1
        hdr = hdr[:1784] + struct.pack("<H", NAM_PID + 1) + bytes(6) + struct.pack("<128H", *tab) + hdr[1784 + 8 + 256:]
    for j in range(12):
        emmc[STORE + j] = hdr[512 * j:512 * (j + 1)]
    for k in range(BGN):                          # background k: row r is bytes [0xA0 + k, r] x 800
        data = b"".join(bytes([0xA0 + k, r]) * 800 for r in range(ROWS))
        data += bytes(BGSPB * 512 - len(data))
        for j in range(BGSPB):
            emmc[BGFIRST + k * BGSPB + j] = data[512 * j:512 * (j + 1)]
    for k in range(4):
        pic = b"".join(bytes([k + 1, 0x40 + r]) * S for r in range(S)) + bytes(SPP * 512 - S * S * 2)
        for j in range(SPP):
            emmc[FIRST + k * SPP + j] = pic[512 * j:512 * (j + 1)]
    if stored is not None:
        for j in range(2):
            emmc[STORED_SEC + j] = stored[512 * j:512 * (j + 1)]
    if blocks is not None:
        for j in range(6):
            emmc[block_look.BL_SEC + j] = blocks[512 * j:512 * (j + 1)]
    st = {"pid": 0, "reads": [], "blreads": [], "fail_bl": False, "slot": 0, "asked": 0, "preset": 0, "mu": mu}

    def hook(mu, addr, size, _):
        name = STUBS.get(addr)
        if not name:
            return
        assert mu.reg_read(UC_ARM_REG_SP) % 8 == 0, name
        if name == "sel":
            mu.reg_write(UC_ARM_REG_R0, 7)
        elif name == "obj":
            mu.reg_write(UC_ARM_REG_R0, 0x20004000)
        elif name == "desc":
            d = mu.reg_read(UC_ARM_REG_R2)
            pid = st["pid"] & 0xffffffff
            mu.mem_write(d, struct.pack("<I", (pid << 8) & 0xffffffff) + bytes([pid >> 24]))
            mu.reg_write(UC_ARM_REG_R0, 0)
        elif name == "param":
            st["asked"] += 1
            assert mu.reg_read(UC_ARM_REG_R1) == 7                       # asked for the selected block
            mu.mem_write(mu.reg_read(UC_ARM_REG_R3), struct.pack("<I", st["slot"] << 8) + bytes(8))
        elif name == "read":
            buf, sec, cnt = (mu.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
            if sec == block_look.BL_SEC:
                st["blreads"].append((sec, cnt, buf))
                if st["fail_bl"]:
                    mu.mem_write(buf, b"HXBL" + struct.pack("<HH", 1, 1) + struct.pack("<II", 3 << 16 | 5, 3))  # junk left behind
                    mu.reg_write(UC_ARM_REG_R0, 0xfffffffd)
                    return
            else:
                st["reads"].append((sec, cnt))
            mu.mem_write(buf, b"".join(emmc.get(sec + j, bytes(512)) for j in range(cnt)))
            mu.reg_write(UC_ARM_REG_R0, 512 * cnt)

    mu.hook_add(UC_HOOK_CODE, hook)

    def run(pid, slot=0, preset=None):
        st.update(pid=pid, slot=slot)
        if preset is not None:
            st["preset"] = preset
        mu.mem_write(STORED_WORD, struct.pack("<I", st["preset"]))
        st["reads"].clear()
        mu.mem_write(FB, bytes(800 * 480 * 2))
        mu.reg_write(UC_ARM_REG_R4, FB)
        mu.reg_write(UC_ARM_REG_SP, 0x20008000)
        mu.reg_write(UC_ARM_REG_LR, 0x20000101)
        mu.emu_start((BASE + 0x540) | 1, 0x20000100)
        assert mu.reg_read(UC_ARM_REG_R4) == FB
        assert mu.reg_read(UC_ARM_REG_SP) == 0x20008000
        return bytes(mu.mem_read(FB, 800 * 480 * 2))
    return run, st


def bg_of(fb):
    """The background drawn (its index), or None."""
    row = fb[Y0 * 1600:Y0 * 1600 + 2]
    if row == bytes(2):
        return None
    k = row[0] - 0xA0
    assert all(fb[(Y0 + r) * 1600:][:1600] == bytes([0xA0 + k, r]) * 800 for r in range(ROWS))
    return k


def pic_of(fb):
    """The picture drawn (its index), or None."""
    top = 196 - S // 2
    px = fb[(top * 800 + 400 - S // 2) * 2:][:2]
    if px[1] != 0x40:
        return None
    k = px[0] - 1
    assert all(fb[((top + r) * 800 + 400 - S // 2) * 2:][:2 * S] == bytes([k + 1, 0x40 + r]) * S for r in range(S))
    return k


key, value = block_look.key, block_look.value


def main():

    # the build changes the Focus module in exactly its two instructions: its layout (.org's) and fe_bg's size stay
    patched = block_look.patched_focus(FOCUS, CAVE_AT)
    assert len(patched) == len(FOCUS)
    diff = [i for i in range(len(FOCUS)) if patched[i] != FOCUS[i]]
    assert diff and all(block_look.FE_STORED_CALL[0] <= i < block_look.FE_STORED_CALL[0] + 4 or
                        block_look.FE_PICK_SITE[0] <= i < block_look.FE_PICK_SITE[0] + 4 for i in diff), [hex(i) for i in diff]
    assert focus_emmc.decode_bl(BASE + block_look.FE_STORED_CALL[0], patched[block_look.FE_STORED_CALL[0]:block_look.FE_STORED_CALL[0] + 4]) == CAVE_AT + block_look.load()[1]["fe_choose"]
    assert focus_emmc.decode_bl(BASE + block_look.FE_PICK_SITE[0], patched[block_look.FE_PICK_SITE[0]:block_look.FE_PICK_SITE[0] + 4]) == CAVE_AT + block_look.load()[1]["fe_pick"]
    print("block_look: the Focus module changes in its two call sites only: OK")

    # no table on the card: every paint is exactly as the unchanged module's (frames and reads), the table read once
    SCENES = [(5, 0, 3), (5, 0, 4), (NAM_PID, 3, 3), (NAM_PID, 4, 0), (7, 0, 3), (3, 0, 0), (10, 0, 0), (-1, 0, 0), (5, 0, 129), (NAM_PID, 3, 640)]
    for stored in (None, stored_table({3: 2, 129: 3, 4: 0xFF})):
        for blocks in (None, bytes(3072), b"HXSX" + bytes(3068), b"\xff" * 3072):
            old, sto = machine(patched=False, stored=stored)
            new, stn = machine(blocks=blocks, stored=stored)
            for pid, slot, preset in SCENES:
                assert old(pid, slot, preset) == new(pid, slot, preset), (pid, slot, preset, blocks and blocks[:4])
                assert sto["reads"] == stn["reads"], (sto["reads"], stn["reads"])
            assert sto["asked"] == stn["asked"]                     # (no table: the NAM block's slot is not asked once more)
            assert [r[:2] for r in stn["blreads"]] == [(block_look.BL_SEC, 6)]
            mu = stn["mu"]
            assert bytes(mu.mem_read(block_look.BLT, 8)) == b"HXBL" + struct.pack("<HH", 0, 1)   # an empty table left in RAM
    print("block_look: no table on the card (zeros, a wrong magic, erased): Focus View exactly as before, read once: OK")

    # block > preset > model; 0xfe the model's own over the preset's; another preset's or another model's entry: no say
    stored = stored_table({3: 2, 4: 0xFF})
    blocks = block_look.table({key(3, 5): value(3), key(4, 5): value(0), key(3, 7): value(0xFE), key(3, 9): value(1),
                               key(5, 5): value(0xFE, 3), key(6, 5): value(0xFF, 3), key(7, 5): value(0xFF, 4),
                               key(8, 5): value(0xFF, 0xFFFE)})
    run, st = machine(blocks=blocks, stored=stored)
    assert bg_of(run(5, preset=3)) == 3 and pic_of(run(5, preset=3)) == 2       # block (3) over the preset's (2) and the model's (1)
    assert bg_of(run(5, preset=4)) == 0                                          # block over the model (the preset has none)
    assert bg_of(run(5, preset=0)) == 1                                          # no entry, no preset scene: the model's
    assert bg_of(run(7, preset=3)) is None and pic_of(run(7, preset=3)) == 1     # 0xfe: the model's own slot (none) over the preset's 2
    assert bg_of(run(5, preset=5)) == 1 and pic_of(run(5, preset=5)) == 3       # 0xfe and a picture of its own
    assert bg_of(run(5, preset=6)) == 1 and pic_of(run(5, preset=6)) == 3       # no say on the background, a picture
    assert bg_of(run(N, preset=3)) is None and pic_of(run(N, preset=3)) is None   # past the store's preset ids
    assert pic_of(run(5, preset=7)) == 2 and pic_of(run(5, preset=8)) == 2     # past the store's 4 pictures: the model's own
    assert len(st["blreads"]) == 1
    print("block_look: block over preset over model, 0xfe, another preset's / model's entry ignored, pictures (only the store's): OK")

    # every NAM block (each NAM id; the store's NAM marker set): its Model number's entry first, then its model's; a Model
    # out of range: the model's
    for pid in NAM_IDS:
        blocks = block_look.table({key(3, 0x8000 | 3): value(2, 3), key(3, pid): value(1), key(4, 0x8000 | 4): value(3)})
        run, st = machine(blocks=blocks, stored=stored)
        assert bg_of(run(pid, slot=3, preset=3)) == 2 and pic_of(run(pid, slot=3, preset=3)) == 3, pid   # Model 3's own
        assert bg_of(run(pid, slot=4, preset=3)) == 1 and pic_of(run(pid, slot=4, preset=3)) == 0, pid   # no Model 4 entry: the model's
        assert bg_of(run(pid, slot=4, preset=4)) == 3, pid                                               # Model 4 in preset 4
        assert bg_of(run(pid, slot=0, preset=3)) == 1 and bg_of(run(pid, slot=129, preset=3)) == 1, pid
        assert bg_of(run(pid, slot=3, preset=0)) == 0, pid                                               # no entry: the model's slot (0)
        run, st = machine(blocks=blocks, stored=stored, nam=False)                                       # no NAM marker:
        assert bg_of(run(pid, slot=3, preset=3)) == 1 and st["asked"] == 0, pid                          # by model only, no query
    blocks = block_look.table({key(3, 0x8000 | 3): value(2, 3), key(3, 9): value(1)})
    run, st = machine(blocks=blocks, stored=stored)
    assert bg_of(run(9, slot=3, preset=3)) == 1 and st["asked"] == 0                                     # not a NAM block: no query
    print("block_look: every NAM block by its Model number, then the model's; no query without the NAM marker or for other models: OK")

    # bounds: count 384, another format, a stored preset past 1016: no entries; a failed read: an empty table, never re-read
    over = bytearray(block_look.table({key(3, 5): value(3)}))
    for bad in (struct.pack("<HH", 384, 1), struct.pack("<HH", 1, 2)):
        t = bytearray(over)
        t[4:8] = bad
        run, st = machine(blocks=bytes(t), stored=stored)
        assert bg_of(run(5, preset=3)) == 2, bad                                 # the preset's, as without a table
    run, st = machine(blocks=bytes(over), stored=stored)
    assert bg_of(run(5, preset=1016)) == 1 and bg_of(run(5, preset=3)) == 3
    run, st = machine(blocks=bytes(over), stored=stored)
    st["fail_bl"] = True
    assert bg_of(run(5, preset=3)) == 2
    assert bytes(st["mu"].mem_read(block_look.BLT, 8)) == b"HXBL" + struct.pack("<HH", 0, 1)
    assert bg_of(run(5, preset=3)) == 2 and len(st["blreads"]) == 1
    # RAM nobody wrote since power-on (read on Nick's Floor 2026-12-11: 0xaa with stray bits, not 00/ff) and a blank card:
    # the first paint reads the card and leaves an empty table, the garbage is never taken for one
    run, st = machine(blocks=None, stored=stored)
    st["mu"].mem_write(block_look.BLT, bytes([0xaa, 0xab, 0xba, 0xa2, 0x2a, 0xaa, 0xaa, 0xaa]) * 384)
    assert bg_of(run(5, preset=3)) == 2
    assert bytes(st["mu"].mem_read(block_look.BLT, 8)) == b"HXBL" + struct.pack("<HH", 0, 1)
    print("block_look: count 384, format 2, stored 1016, failed read, power-on RAM: no entries; read once: OK")

    # the tools change the RAM copy (floor_look.py live): the next paint shows it, nothing read again
    run, st = machine(blocks=None, stored=stored)
    assert bg_of(run(5, preset=3)) == 2
    t = block_look.table({key(3, 5): value(0, 1)})
    st["mu"].mem_write(block_look.BLT + 8, t[8:16])
    st["mu"].mem_write(block_look.BLT + 4, t[4:8])                               # (count raised last)
    assert bg_of(run(5, preset=3)) == 0 and pic_of(run(5, preset=3)) == 1 and len(st["blreads"]) == 1
    st["mu"].mem_write(block_look.BLT + 4, struct.pack("<H", 0))                 # (count lowered first: gone)
    assert bg_of(run(5, preset=3)) == 2 and pic_of(run(5, preset=3)) == 2
    print("block_look: a RAM change by the tools shows at the next paint: OK")

    # the table's bytes
    t = block_look.table({key(3, 5): value(3), key(1, 0x8000 | 2): value(0xFE, 7)})
    assert t[:8] == b"HXBL" + struct.pack("<HH", 2, 1) and len(t) == 3072 and t[24:] == b"\xff" * (3072 - 24)
    assert block_look.parse(t) == {key(3, 5): value(3), key(1, 0x8000 | 2): value(0xFE, 7)}
    assert block_look.parse(bytes(3072)) is None and block_look.parse(b"\xff" * 3072) is None
    try:
        block_look.table({key(i // 100, i % 100): value(1) for i in range(384)})
        raise AssertionError("384 entries taken")
    except ValueError as e:
        assert "block-table-full" in str(e)
    assert len(block_look.table({key(i // 100, i % 100): value(1) for i in range(383)})) == 3072
    print("block_look: table bytes, parse, 383 entries at most: OK")


if __name__ == "__main__":
    main()
