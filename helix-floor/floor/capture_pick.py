"""The Floor picks a NAM capture's picture by itself (env NAM_CAPTURE_PICK=1; needs NAM_EMMC_ART=1). Design:
docs/CAPTURE_PICK.md.

m4/capture_pick.s (position independent) goes at VA, the bottom of the 4 KB of local SRAM bank 2 that every build so far
kept free (0x10091000..0x10092000: Look A's screens end by 0x10091000, the tail after segment 1 well before). The build
patches two places in m4/focus_emmc.s, where a NAM block's capture slot is looked up in a slot table:
- fe_img (Focus View): `ldr r1, =HDR + 1792; ldrh.w r1, [r1, r0, lsl #1]; movw r2, #0xffff; cmp r1, r2; it ne; movne r9, r1`
  (16 bytes) becomes `bl cp_img` and six nops;
- fe_hook's fh_nam (the chain icons): `add.w r1, r6, #1920; ldrh.w r10, [r1, r0, lsl #1]` (8 bytes, then `b fh_pic`) becomes
  `bl cp_icon; nop; nop`.
cp_img / cp_icon keep a link the editor made for the capture in the slot, and otherwise pick from the slot's name with the
rules area that floor_look.py send writes (auto/capture_rules.py). No rules area on the Floor: the links only, as before.
Off (the default), the build and m4/focus_emmc.bin are unchanged.
Emulator test: test_capture_pick.py.
"""
import os
import struct

ENABLED = os.environ.get("NAM_CAPTURE_PICK") == "1"
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "m4", "capture_pick.s")
BIN = os.path.join(HERE, "m4", "capture_pick.bin")
VA, END = 0x10091000, 0x10092000
IMG, ICON = 0x00, 0x20                       # cp_img, cp_icon (m4/capture_pick.s .org)
# the two slot table lookups in m4/focus_emmc.bin (after a 2-byte `ldr r1, [pc, #x]` for the first)
SITE_IMG = bytes.fromhex("31f810104ff6ff72914218bf8946")     # ldrh.w r1, [r1, r0, lsl #1]; movw r2, #0xffff; cmp; it ne; movne r9, r1
SITE_ICON = bytes.fromhex("06f5f06131f810a0")                # add.w r1, r6, #1920; ldrh.w r10, [r1, r0, lsl #1]
NOP = b"\x00\xbf"


def load():
    code = open(BIN, "rb").read()
    assert len(code) <= END - VA
    return code + bytes(-len(code) % 4)


def _one(code, pattern):
    k = code.find(pattern)
    assert k >= 0 and code.find(pattern, k + 1) < 0, f"{pattern.hex()} not found once in the Focus View module"
    return k


def sites(fe_code):
    """(offset of the fe_img lookup, offset of the fe_hook lookup) in the Focus View module."""
    img = _one(fe_code, SITE_IMG) - 2
    assert fe_code[img + 1] == 0x49, "the fe_img lookup does not start with ldr r1, [pc, #x]"
    return img, _one(fe_code, SITE_ICON)


def patches(fe_code, fe_va, va=VA):
    """{offset in the Focus View module: bytes}: the two lookups become calls into the module at va."""
    import focus_emmc
    img, icon = sites(fe_code)
    return {img: focus_emmc.encode_bl(fe_va + img, va + IMG) + NOP * 6,
            icon: focus_emmc.encode_bl(fe_va + icon, va + ICON) + NOP * 2}


def patched(fe_code, fe_va, va=VA):
    out = bytearray(fe_code)
    for off, b in patches(fe_code, fe_va, va).items():
        out[off:off + len(b)] = b
    return bytes(out)


def assemble(check=False):
    """Assemble m4/capture_pick.s with zig's clang (pip install ziglang), as focus_emmc.py does; check=True only compares
    with the committed m4/capture_pick.bin."""
    import subprocess
    import sys
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        obj, binary = os.path.join(d, "m.o"), os.path.join(d, "m.bin")
        env = dict(os.environ, ZIG_LOCAL_CACHE_DIR=os.path.join(d, "lc"), ZIG_GLOBAL_CACHE_DIR=os.path.join(d, "gc"))
        zig = [sys.executable, "-m", "ziglang"]
        subprocess.run(zig + ["cc", "-target", "thumb-freestanding-eabi", "-mcpu=cortex_m4", "-c", SRC, "-o", obj],
                       check=True, timeout=60, env=env)
        subprocess.run(zig + ["objcopy", "-O", "binary", "-j", ".text", obj, binary], check=True, timeout=60, env=env)
        code = open(binary, "rb").read()
    if check:
        if open(BIN, "rb").read() != code:
            raise ValueError("Assembled capture_pick bytes differ from the committed binary.")
    else:
        open(BIN, "wb").write(code)
    return code


if __name__ == "__main__":
    import sys
    if "--assemble" in sys.argv or "--check" in sys.argv:
        print(len(assemble(check="--check" in sys.argv)), "bytes")
