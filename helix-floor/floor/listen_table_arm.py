"""The Listen-model table: one shared lookup for every Key Listen guard (docs/KEY_LISTEN_CLEAR.md "All dynamics
blocks", test build 25 `--listen-table`).

Key / sidechain is planned for every dynamics block, mono and stereo (not the Legacy blocks). Each model keeps its
own stock parameters and gets Key, Key Low Cut, Key High Cut and Key Listen after them, so Listen's value index
differs per model. Builds up to 24 hard-coded one model (save_guard_arm: preset id 122, index 8). With the table,
every hook asks one routine in the cave, and a new model is one more row in MODELS.

Row (4 bytes): preset id low byte, preset id high byte, Listen's value index, Listen's value bytes from the body
start (0x0d + 5 * index + 1). A body matches a row when its preset id (u32 at body + 1) equals the row's (ids are
below 0x10000) and it has more values than the index (an old preset saved before the model had Listen has fewer:
left alone).

Two entry points (Thumb, called with blx; both keep r0, r1, r4..r12 and sp):
  FIND(r2 = body) -> r3 = the matching row's address, or 0. r2 kept. (Hook H reads the index at row + 2.)
  ZERO(r2 = body): Key Listen's 4 value bytes = 0 (Off for every type) when the body matches a row. r2, r3 lost.
Callers: hooks A, B, C, D, E, F zero through ZERO; hook H and Clear Listen look up through FIND.
"""
import os
import struct

import excl_guard_arm as eg
import more_ids
import save_guard_arm as sg

# (model, preset id, Key Listen's value index). The index is the model's stock value count + 3 (Key, Key Low Cut,
# Key High Cut before Listen). hx-unbound-floor (NAM_KEY_LISTEN, docs/SIDECHAIN.md): the Sidechain/Key models,
# not the stock Hard Gate (nam-lite's GK25..GK30 table was [("HD2_GateHardGateMono", 122, 8)]). Hard Gate Key:
# 5 stock values + Key, Key Low Cut, Key High Cut -> Listen = value 8 (slot 9); stage_sidechain.py adds the slot,
# tests/test_floor_key_listen.py checks the two agree.
# NAM_KEY_STEREO=1 (docs/HGK_STEREO_PLAN.md): Hard Gate Key Stereo, the same 5 stock values -> Listen = value 8.
MODELS = [("HD2_GateHardGateKeyMono", 382, 8)] + \
    ([("HD2_GateHardGateKeyStereo", 518, 8)] if os.environ.get("NAM_KEY_STEREO") == "1" else [])
# NAM_KEY_NOISE=1: Noise Gate Key (and Stereo), 3 stock values -> Listen = value 6.
if os.environ.get("NAM_KEY_NOISE") == "1":
    MODELS += [("HD2_GateNoiseGateKeyMono", 381, 6)] + \
        ([("HD2_GateNoiseGateKeyStereo", 605, 6)] if os.environ.get("NAM_KEY_STEREO") == "1" else [])
# NAM_KEY_COMP=1: Deluxe Comp Key (and Stereo), 7 stock values -> Listen = value 10.
if os.environ.get("NAM_KEY_COMP") == "1":
    MODELS += [("HD2_CompressorDeluxeCompKeyMono", 435, 10)] + \
        ([("HD2_CompressorDeluxeCompKeyStereo", 436, 10)] if os.environ.get("NAM_KEY_STEREO") == "1" else [])
# NAM_KEY_ENVF=1: Mutant and Mystery Filter Key, 7 stock values -> Listen = value 10; Autofilter Key, 11 -> 14.
if os.environ.get("NAM_KEY_ENVF") == "1":
    MODELS += [(f"HD2_Filter{n}Key{w}", pid, idx) for n, idx, pids in
               (("MutantFilter", 10, (449, 450)), ("MysterFilter", 10, (442, 443)), ("AutoFilter", 14, (451, 452)))
               for w, pid in zip(("Mono", "Stereo"), pids) if w == "Mono" or os.environ.get("NAM_KEY_STEREO") == "1"]
# NAM_KEY_SWELL=1: Autoswell Key, 6 stock values -> Listen = value 9. NAM_KEY_HORIZON=1: Horizon Gate Key, 4 -> 7.
# NAM_KEY_ROCHESTER=1: Rochester Comp Key, 8 -> 11. NAM_KEY_KINKY=1: Kinky Comp Key, 5 -> 8.
# NAM_KEY_STUDIO=1: LA Studio Comp Key, 6 -> 9. NAM_KEY_SQUEEZE=1: Red Squeeze Key, 3 -> 6.
# NAM_KEY_3BAND=1: 3-Band Comp Key, 12 -> 15; the stereo one has a Detector knob more, 13 -> 16.
# NAM_KEY_OPTO=1: Ampeg Opto Comp Key, 4 -> 7. NAM_KEY_TRANSIENT=1: Transient Shaper Key, 6 -> 9.
# NAM_KEY_DELAY=1: Ducked Delay Key, 11 -> 14, Stereo 12 -> 15 (two hidden stock values, tempo sync, come after Listen).
# NAM_KEY_FLANGER=1: Dynamix Flanger Key, 13 -> 16 (the same two after it).
# NAM_KEY_SWELL_DELAY=1: Adriatic Swell Key, 11 -> 14, Stereo 13 -> 16; Vintage Swell Key, 11 -> 14, Stereo 12 -> 15 (the same two after it).
for _flag, _name, _idx, _pids in (("NAM_KEY_SWELL", "HD2_CompressorAutoSwellKey", 9, (415, 416)),
                                  ("NAM_KEY_HORIZON", "HD2_GateHorizonGateKey", 7, (430, 433)),
                                  ("NAM_KEY_ROCHESTER", "HD2_CompressorRochesterCompKey", 11, (420, 421)),
                                  ("NAM_KEY_KINKY", "HD2_CompressorKinkyCompKey", 8, (418, 419)),
                                  ("NAM_KEY_STUDIO", "HD2_CompressorLAStudioCompKey", 9, (422, 423)),
                                  ("NAM_KEY_SQUEEZE", "HD2_CompressorRedSqueezeKey", 6, (424, 425)),
                                  ("NAM_KEY_3BAND", "HD2_Compressor3BandCompKey", (15, 16), (426, 427)),
                                  ("NAM_KEY_OPTO", "HD2_CompressorOptoCompKey", 7, (428, 429)),
                                  ("NAM_KEY_TRANSIENT", "HD2_CompressorTransientShaperKey", 9, (586, 587)),
                                  ("NAM_KEY_DELAY", "HD2_DelayDuckedDelayKey", (14, 15), (431, 434)),
                                  ("NAM_KEY_FLANGER", "HD2_FlangerDynamixFlangerKey", 16, (453, 454)),
                                  ("NAM_KEY_SWELL_DELAY", "HD2_DelaySwellAdriaticKey", (14, 16), (455, 456)),
                                  ("NAM_KEY_SWELL_DELAY", "HD2_DelaySwellVintageDigitalKey", (14, 15), (457, 458))):
    if os.environ.get(_flag) == "1":
        _i = _idx if isinstance(_idx, tuple) else (_idx, _idx)
        MODELS += [(_name + "Mono", _pids[0], _i[0])] + \
            ([(_name + "Stereo", _pids[1], _i[1])] if os.environ.get("NAM_KEY_STEREO") == "1" else [])
MODELS = [(_n, more_ids.pid(_n, _p), _i) for _n, _p, _i in MODELS]                     # NAM_KEY_NEW_IDS=1: 834 ..


def body_off(idx):
    return 0x0D + 5 * idx + 1


def rows_of(models=None):
    """[(preset id, index)] of the table, checked."""
    rows = [(pid, idx) for _, pid, idx in (MODELS if models is None else models)]
    assert rows and len(rows) < 256 and len({p for p, _ in rows}) == len(rows), rows
    assert all(0 <= p < 0x10000 and 0 <= idx and body_off(idx) + 3 < 256 for p, idx in rows), rows
    return rows


class Asm(eg.Asm):
    """excl_guard_arm's assembler plus `adr rd, label` (forward, word-aligned target)."""
    def adr(self, rd, n): self.items.append(("adr", rd, n))

    def _size(self, it, pc):
        return 2 if it[0] == "adr" else super()._size(it, pc)

    def assemble(self, base=0):
        labels, pc = {}, base
        for it in self.items:
            if it[0] == "label": labels[it[1]] = pc
            if it[0] == "word": labels[it[1]] = pc + (-pc) % 4
            pc += self._size(it, pc)
        items, pc = [], base
        for it in self.items:
            if it[0] == "adr":
                off = labels[it[2]] - ((pc + 4) & ~3)
                assert 0 <= off <= 1020 and off % 4 == 0 and it[1] < 8, off
                it = ("raw", sg._t16(0xA000 | it[1] << 8 | off >> 2))
            items.append(it)
            pc += self._size(it, pc)
        a = eg.Asm()
        a.items = items
        return a.assemble(base)


def add_reg(rdn, rm): return sg._t16(0x4400 | (rdn >> 3) << 7 | rm << 3 | (rdn & 7))   # add rdn, rm
def subsi(rd, imm): assert imm < 256; return sg._t16(0x3800 | rd << 8 | imm)        # subs rd, #imm
def push_r0_r1_r4_lr(): return sg._t16(0xB513)
def pop_r0_r1_r4_pc(): return sg._t16(0xBD13)
def push_r0_lr(): return sg._t16(0xB501)
def pop_r0_pc(): return sg._t16(0xBD01)


LS, NE, EQ = 0x9, sg.Asm.NE, 0x0


def _program(models=None):
    rows = rows_of(models)
    a = Asm()
    # FIND: r2 = body -> r3 = row or 0
    a.label("FIND")
    a.raw(push_r0_r1_r4_lr())
    a.adr(3, "table")
    a.raw(sg.movs(4, len(rows)))
    a.label("loop")
    a.raw(sg.ldrb(0, 2, 1)); a.raw(sg.ldrb(1, 3, 0)); a.raw(eg.cmp_reg(0, 1)); a.bcc(NE, "next")
    a.raw(sg.ldrb(0, 2, 2)); a.raw(sg.ldrb(1, 3, 1)); a.raw(eg.cmp_reg(0, 1)); a.bcc(NE, "next")
    a.raw(sg.ldrb(0, 2, 3)); a.raw(sg.ldrb(1, 2, 4)); a.raw(sg.orrs(0, 1)); a.bcc(NE, "none")   # id < 0x10000
    a.raw(sg.ldrb(0, 2, 0x0B)); a.raw(sg.ldrb(1, 3, 2)); a.raw(eg.cmp_reg(0, 1)); a.bcc(LS, "none")  # n > index
    a.raw(pop_r0_r1_r4_pc())
    a.label("next")
    a.raw(sg.addsi(3, 4)); a.raw(subsi(4, 1)); a.bcc(NE, "loop")
    a.label("none")
    a.raw(sg.movs(3, 0))
    a.raw(pop_r0_r1_r4_pc())
    # ZERO: r2 = body
    a.label("ZERO")
    a.raw(push_r0_lr())
    a.bl("FIND")
    a.raw(sg.cmpi(3, 0)); a.bcc(EQ, "out")
    a.raw(sg.ldrb(3, 3, 3)); a.raw(add_reg(3, 2))                     # r3 = body + Listen's value bytes
    a.raw(sg.movs(0, 0))
    for k in range(4):
        a.raw(eg.strb(0, 3, k))
    a.label("out")
    a.raw(pop_r0_pc())
    a.word("table", struct.unpack("<I", _row(*rows[0]))[0])
    for r in rows[1:]:
        a.raw(_row(*r))
    return a


def _row(pid, idx):
    return bytes([pid & 0xFF, pid >> 8, idx, body_off(idx)])


def _label(a, name, base=0):
    pc = base
    for it in a.items:
        if it[0] == "label" and it[1] == name:
            return pc - base
        if it[0] == "word" and it[1] == name:
            return pc + (-pc) % 4 - base
        pc += a._size(it, pc)
    raise KeyError(name)


def build(models=None):
    """-> (code, offset of FIND, offset of ZERO, offset of the table) for a word-aligned base."""
    a = _program(models)
    return a.assemble(0), _label(a, "FIND"), _label(a, "ZERO"), _label(a, "table")


def apply(im, put, log, models=None):
    code, of, oz, ot = build(models)
    va = put(code)
    assert va % 4 == 0 and _program(models).assemble(va) == code       # position independent
    names = ", ".join(f"{n} ({p}, Listen = value {i})" for n, p, i in (MODELS if models is None else models))
    log.append(f"Key Listen model table: {len(code)} B at {va:#x} (FIND {va + of:#x}, ZERO {va + oz:#x}); {names}")
    return va + of, va + oz, va, len(code)


def verify(im, find, zero, va, n, models=None):
    code, of, oz, _ = build(models)
    assert len(code) == n and im.rd(va, n) == code and (va + of, va + oz) == (find, zero)
