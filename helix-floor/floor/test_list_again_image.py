"""The NAM list written again while the Floor runs (auto/floor_list.py, m4/list_again.s) on a built image: the image's own list
module, folder and Look A in unicorn (test_amp_list.Floor's stand-ins for the card and the assignment), with floor_list
itself as the PC's side. tests/test_floor_list.py has the cases of the routine; this one shows that it finds and takes the
module of a real build, wherever that build put it.

    HX_FLOOR_HXF=stock.hxf HX_VK_IMAGE=the-built-image.hxf python -m pytest test_list_again_image.py
"""
import os
import struct
import sys
import types
import unittest
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "auto"))
sys.path.insert(0, os.path.join(HERE, "auto", "hx"))
import amp_list as al  # noqa: E402
import settings  # noqa: E402
import test_amp_list as T  # noqa: E402

IMAGE = os.environ.get("HX_VK_IMAGE", "")
NEED = unittest.skipUnless(T.STOCK_HXF and os.path.isfile(IMAGE), "HX_FLOOR_HXF and HX_VK_IMAGE (a built image) not set")
OLD, NEW = {n: 1 for n in T.KIND_CAPS}, {n: c[4] for n, c in T.KIND_CAPS.items()}


def image():
    """test_amp_list.images()'s entry for a finished image: the module and its words where the image has them."""
    if IMAGE not in T._IMAGES:
        import stage_main as sm
        data, _ = sm.pa.load_l6ia_from_any(IMAGE)
        e0 = sm.pa.get_entry_swapped(data, 0)
        im = sm.Image(e0)
        syms = al.load()[1]
        base = (im.u32(al.ASSIGN_WORD) & ~1) - syms["al_assign"]
        words = struct.unpack("<3I", im.rd(base + syms["al_data"], 12))
        names = im.u32(base + syms["al_data"] + al.D["NAMES"])
        T._IMAGES[IMAGE] = dict(base=e0, amp=e0, info=dict(base=base, syms=syms, folder=words[1], ntypes=words[2], names=names))
    return T._IMAGES[IMAGE]


class Pc:
    """floor_poke.Poke and floor_check.Check over the machine, a UI tick between two requests."""
    def __init__(self, floor):
        self.f, self.asked = floor, []
        self.checker = types.SimpleNamespace(ask=self._ask)
        self.ctl = types.SimpleNamespace(ed=types.SimpleNamespace(idle=lambda s: self._tick()))

    def _tick(self):
        self.f.call(self.f.sym("al_tick"), 0, 0)

    def _ask(self, addr, n):
        import floor_emmc
        self._tick()
        return zlib.crc32(self.f.rd(addr, n)), self.f.rd(floor_emmc.SLOTS_AT, floor_emmc.SLOTS_LEN)

    def write(self, addr, data):
        self.f.u.mem_write(addr, bytes(data))
        self.f.u.ctl_remove_cache(addr, addr + len(data) + 2)
    write_bulk = write

    def call(self, addr):
        self.asked.append(addr)
        self.f.call(addr)


@NEED
class TestImage(unittest.TestCase):
    def setUp(self):
        image()
        f = self.f = T.Floor(path=IMAGE)
        f.ready()
        place = settings.registry("version_knob.auto_max")      # "Auto NAM / Largest" A2 Full: the list shows every capture
        f.w32(settings.RECORDS + settings.RECORD * place.word + settings.VALUE, settings.PACK_WORD | 1 << place.lsb)
        f.store({n: c[:4] for n, c in T.KIND_CAPS.items()})
        f.kinds(OLD)
        f.call(f.sym("al_tick"), 0, 0)
        self.assertEqual(self.listed(), [(n, 1) for n in sorted(T.KIND_ORDER)])

    def listed(self):
        return [(it[0x29], it[al.KIND_AT]) for it in self.f.getter_items() if tuple(it[0x2A:0x2C]) == al.TAG]

    def test_the_new_kinds(self):
        import floor_list
        p, header = Pc(self.f), self.f.kinds(NEW)
        self.assertEqual(floor_list.again(p, header), "live")
        self.assertEqual(self.listed(), [(n, T.KIND_GROUP[n]) for n in T.KIND_ORDER])
        its = self.f.getter_items()
        self.assertEqual([T.pid_of(i) for i in its[len(T.KIND_ORDER):]], list(al.VISIBLE), "then the block types")
        self.assertEqual(floor_list.again(p, header), "same")
        self.assertEqual(p.asked.count(floor_list.AT), 1)

    def test_only_its_words(self):
        """What the routine writes: its result, the folder's two words and six of the list's data."""
        import floor_list
        import floor_emmc
        f, p = self.f, Pc(self.f)
        data = floor_list.find(p)
        self.assertEqual(data, f.sym("al_data"))
        f.writes.clear()
        self.assertEqual(floor_list.ask(p, data), floor_list.DONE)
        ours = {data + al.D[k] for k in ("COUNT", "PLACED", "KSTATE", "KBUSY", "STATE")}
        routine = [a for a, n, _ in f.writes if not T.STACK - 0x400 <= a < T.STACK]
        first = routine[:routine.index(floor_list.SAID) + 1]
        self.assertEqual(set(first), ours | {al.FOLDER_PTR, al.FOLDER_CNT, floor_list.SAID})
        self.assertLess(first.index(al.FOLDER_CNT), first.index(al.FOLDER_PTR))
        self.assertEqual(floor_emmc.RESULT + 0x38, floor_list.SAID)

    def test_pick_after_it(self):
        """The assign of each entry sets the Model to its own number, in the new order."""
        import floor_list
        self.assertEqual(floor_list.again(Pc(self.f), self.f.kinds(NEW)), "live")
        for idx, n in enumerate(T.KIND_ORDER):
            r, calls = T.TestAssign.run_assign(None, self.f, al.RETS[0], idx=idx, cur=200)
            self.assertEqual(r, 0)
            self.assertEqual(calls[-1][:5], ("adjust", T.CTX, T.BLOCK, (-2, 0, 0), n - 200), (idx, n))

    def test_not_with_the_list_open(self):
        import floor_list
        self.f.w32(T.MODELS_NODE, 1)
        floor_list.ASK, was = 0.05, floor_list.ASK
        try:
            with self.assertRaises(floor_list.Unknown):
                floor_list.again(Pc(self.f), self.f.kinds(NEW))
        finally:
            floor_list.ASK = was
        self.assertEqual(self.listed(), [(n, 1) for n in sorted(T.KIND_ORDER)])


if __name__ == "__main__":
    unittest.main()
