"""The built references (builder_references' output folder, HX_FLOOR_REFS): every image with the version knob carries
vk_sb = the Lite store's state block exactly when its build had NAM_STORE_LITE (its .build.log names it), so the
Version knob's rule (only versions every snapshot's amp has, vk_versions) is live in every store build (review 4,
finding 1: build_floor2 dropped NAM_STORE_LITE before this stage and every image carried 0); and the paint
task's call of the frame present goes to its vk_frame, with the present's trampoline and literal left as the stock's.

    HX_FLOOR_REFS=the-references-folder python -m pytest test_version_knob_refs.py
"""
import os
import struct
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nam_store as NS  # noqa: E402
import version_knob as vk  # noqa: E402

REFS = os.environ.get("HX_FLOOR_REFS", "")


@unittest.skipUnless(os.path.isdir(REFS), "HX_FLOOR_REFS (builder_references' output folder) not set")
class TestReferencesCarryTheStore(unittest.TestCase):
    def test_vk_sb_in_every_version_knob_image(self):
        import stage_main as sm
        seen = {}
        for name in sorted(os.listdir(REFS)):
            if not name.endswith(".hxf"):
                continue
            data, _ = sm.pa.load_l6ia_from_any(os.path.join(REFS, name))
            im = sm.Image(sm.pa.get_entry_swapped(data, 0))
            base = vk.module_base(im.rd)
            if base is None:
                continue
            log = os.path.join(REFS, name + ".build.log")
            store = os.path.isfile(log) and "NAM_STORE_LITE" in open(log, encoding="utf-8", errors="replace").read()
            syms = vk.load()[1]
            sb = struct.unpack("<I", im.rd(base + syms["vk_sb"], 4))[0]
            seen[name] = sb
            self.assertEqual(sb, NS.SB if store else 0, name)
            self.assertEqual(im.rd(vk.PRESENT_CALL, 4), vk.bl(vk.PRESENT_CALL, base + syms["vk_frame"]), name)
            self.assertEqual(im.rd(vk.PRESENT, 8).hex(), "5ff800f0f9320010", name)
        self.assertTrue(any(seen.values()), f"no reference with the version knob and the store: {seen}")


if __name__ == "__main__":
    unittest.main()
