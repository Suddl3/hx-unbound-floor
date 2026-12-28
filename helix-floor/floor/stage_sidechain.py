#!/usr/bin/env python3
"""NAM_SIDECHAIN=1, step 1 (docs/SIDECHAIN.md): the "Sidechain/Key" folder in Dynamics with Hard Gate Key, a
copy of Hard Gate Mono whose key can come from any input. The stock Hard Gate stays stock.

Runs after stage_kernel, before stage_main (which adds the Entry 0 rows and the folder through e0_rows()).

Entry 2   InputTap (input_tap.py) in the dead code of unused primitives 0x100 / 0x209; 0x100's registry row
          becomes InputTap's (init: the stock 4-word clear; control: the link receive's, pid 1 = the Key index).
          Stock bytes and rows hashed first; ssim runs InputTap against the stock readers / link receive.
Entry 5   Blob 0: a new composite, Hard Gate Mono's (0x6000e0) with InputTap inserted as member 2 (after the
          self tap, writing the key buffer 1; 4 DM words); core, Level and output become members 3, 4, 5.
          A new model blob: Hard Gate Mono's on the new composite, paths renumbered (core [3] -> [4], Level
          [4] -> [5]), InputTap's tree and sub-list entries (path [3]), map word 23 = 3 with its member table
          moved to the map's end, and an int input on slot 6 (Key) writing InputTap's pid 1 (as stock
          HD2_AppDSPFlow2Input's linkLChannel writes its link receive's pid 1).
Entry 4   The model HD2_GateHardGateKeyMono, "Hard Gate Key": Hard Gate Mono's record, parameters and states,
          plus Key (slot 6, int list, Self .. Variax Mags, default Self) and its state.
Entry 0   (e0_rows, called by stage_main) Table 1 row (preset id 382, DSP cost 140), Table 2 row (6 parameters),
          folder 3 of category 3 "Sidechain/Key" with the one item.

NAM_KEY_FILTERS=1 (needs NAM_SIDECHAIN=1; step 2, docs/SIDECHAIN.md): key Low Cut / High Cut, nam-lite GK11's
filters (passed on the unit 2026-11-24) on Hard Gate Key. Two stock biquads (primitive 0x102, copies of the EQ
"Low and High Cut" block's member 2) filter the key buffer 1 -> 1 after InputTap: members 3 high-pass, 4 low-pass;
core, Level and output become members 5, 6, 7. The model blob sets their pids (type 4 / 3, 19.9 / 20100 Hz, gain 0,
Q 0.707) and two float inputs on slots 7, 8 write their pid 2; map word 23 = 5. Entry 4 gets KeyLowCut /
KeyHighCut with the EQ block's ranges and labels ("Low Cut" / "High Cut", short "Hi Cut"; owner 2026-12-15, SCL1;
KF1..HPD1 showed "Key Low Cut" / "Key High Cut"); DSP cost 140 -> 195 (GK11: + 55).

NAM_KEY_LISTEN=1 (needs NAM_KEY_FILTERS=1; step 3, key_listen.py): Key Listen. ListenWrite / ListenRead code and rows
(Entry 2); ListenWrite as member 7 of Hard Gate Key (output -> 8), enabled by root port 0; an int input on slot 9
writing root port 0; Entry 4 KeyListen (Off / On); DSP cost + 10. The system graphs (DSP0 member 85 -> bus 11, DSP1's
headphone read -> ListenRead) change in a separate pass, `--graphs`, after Headphones Monitor's stage. The guards
(main program: save / load / paste / exclusive / Clear Listen / warning) are stage_main's (key_listen_arm.py).

usage: stage_sidechain.py <in.l6ia> <out.l6ia>
       stage_sidechain.py --graphs <in.l6ia> <out.l6ia>   (NAM_KEY_LISTEN: the system graphs, after Headphones Monitor)
       stage_sidechain.py --check <image>      (the finished image: InputTap and the model still as built)
"""
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from upstream import TOOLS  # noqa: E402
sys.path.insert(0, TOOLS)
import l6ia  # noqa: E402
import patch_amp as pa  # noqa: E402
import graph_lib as gl  # noqa: E402
import model_blob as mb  # noqa: E402
import input_tap as it  # noqa: E402
import key_tap as kt  # noqa: E402
import key_listen as kl  # noqa: E402
import key_listen_out as klo  # noqa: E402
import key_words  # noqa: E402
import more_ids  # noqa: E402
from stage_kernel import E2_MAX  # noqa: E402
from stage_slots import sums  # noqa: E402

E_MAIN, E_COPY, E_DSP, E_DB, E_GL = 0, 1, 2, 4, 5
ENABLED = os.environ.get("NAM_SIDECHAIN") == "1"
KEY_FILTERS = os.environ.get("NAM_KEY_FILTERS") == "1"
KEY_LISTEN = kl.ENABLED
KEY_LISTEN_OUT = klo.ENABLED                   # step 4: Listen Output routing (key_listen_out.py)
KEY_STEREO = os.environ.get("NAM_KEY_STEREO") == "1"   # Hard Gate Key Stereo (docs/HGK_STEREO_PLAN.md, HGS1)
KEY_NOISE = os.environ.get("NAM_KEY_NOISE") == "1"     # Noise Gate Key (+ Stereo with NAM_KEY_STEREO; docs/NGK_TEST1.md)
KEY_COMP = os.environ.get("NAM_KEY_COMP") == "1"       # Deluxe Comp Key (+ Stereo with NAM_KEY_STEREO; docs/DCK_TEST1.md)
KEY_PAIRS = os.environ.get("NAM_KEY_PAIRS") == "1"     # a stereo key from two taps, the 14-item list (key_tap.py, class Pairs)
KEY_ENVF = os.environ.get("NAM_KEY_ENVF") == "1"       # + the envelope filters: Mutant, Mystery, Autofilter (docs/EFK_TEST1.md)
KEY_SWELL = os.environ.get("NAM_KEY_SWELL") == "1"     # + Autoswell (docs/AHK_TEST1.md)
KEY_HORIZON = os.environ.get("NAM_KEY_HORIZON") == "1" # + Horizon Gate (docs/AHK_TEST1.md)
KEY_ROCHESTER = os.environ.get("NAM_KEY_ROCHESTER") == "1"     # + Rochester Comp (docs/RKK_TEST1.md)
KEY_KINKY = os.environ.get("NAM_KEY_KINKY") == "1"     # + Kinky Comp (docs/RKK_TEST1.md)
KEY_STUDIO = os.environ.get("NAM_KEY_STUDIO") == "1"     # + LA Studio Comp (docs/LRS_TEST1.md)
KEY_SQUEEZE = os.environ.get("NAM_KEY_SQUEEZE") == "1"     # + Red Squeeze (docs/LRS_TEST1.md)
KEY_3BAND = os.environ.get("NAM_KEY_3BAND") == "1"     # + 3-Band Comp (docs/TBC_TEST1.md)
KEY_OPTO = os.environ.get("NAM_KEY_OPTO") == "1"       # + Ampeg Opto Comp (docs/ODT_TEST1.md)
KEY_DELAY = os.environ.get("NAM_KEY_DELAY") == "1"     # + Ducked Delay, in Delay -> Sidechain (docs/ODT_TEST1.md)
KEY_TRANSIENT = os.environ.get("NAM_KEY_TRANSIENT") == "1"     # + Transient Shaper, a hidden stock model (docs/ODT_TEST1.md)
KEY_FLANGER = os.environ.get("NAM_KEY_FLANGER") == "1"     # + Dynamix Flanger, in Modulation -> Sidechain (docs/DFK_TEST1.md)
KEY_SWELL_DELAY = os.environ.get("NAM_KEY_SWELL_DELAY") == "1"     # + Adriatic Swell, Vintage Swell, in Delay -> Sidechain (docs/SDK_TEST1.md)
DB_PACK = os.environ.get("NAM_DB_PACK") == "1"         # the model database without its hole (db_pack.py)
KEY_CUT_OFF = os.environ.get("NAM_KEY_CUT_OFF") == "1"     # the key's cuts leave the graph at Off (docs/KCO_TEST1.md)
KEY_TITLE = os.environ.get("NAM_KEY_TITLE") == "1"     # picker names Model.picker; title / icon: key_title_arm.py (HGT1)
FOLDER = (3, "Sidechain" if KEY_TITLE else "Sidechain/Key")   # category 3 = Dynamics (Mono, Stereo, Legacy): its 4th
#                                              folder (NAM_KEY_TITLE, HGT1: "Sidechain", owner 2026-12-16)
# Preset id: fixed (saved presets name it). Ids must be <= 832 (a reverse map of 833 entries, FINDINGS.md); stock
# leaves 380..383, 516..518, 572, 605, 768 free; NAM takes 380 (A2 Lite), 383 / 517 (A2 Full), 516, 572 (Lite 16 / 14), 768 (Pedal).
# With those gone, a model takes the id of a stock Legacy model (RECLAIM; the owner 2026-12-25: legacy effects may go,
# the delays last): the stock model's Table 1 row goes, so its name has no preset id, and its item leaves the browser
# list; its database entry, blob and Table 2 row stay. An id may be here only if the code never tests it (the test
# test_reclaimed_ids_are_safe; docs/SIDECHAIN.md has the others that qualify).
RECLAIM = {435: "HD2_DM4VettaComp", 436: "HD2_DM4VettaJuice",
           442: "HD2_FM4QFilter", 443: "HD2_FM4Seeker", 449: "HD2_FM4TronDown", 450: "HD2_FM4TronUp",
           451: "HD2_FM4VoiceBox", 452: "HD2_FM4VTron",
           415: "HD2_DM4BlueComp", 416: "HD2_DM4BlueCompTreb", 430: "HD2_DM4RedComp", 433: "HD2_DM4TubeComp",
           418: "HD2_DM4BuzzSaw", 419: "HD2_DM4ClassicDistortion", 420: "HD2_DM4ColorDrive", 421: "HD2_DM4FacialFuzz",
           422: "HD2_DM4FuzzPi", 423: "HD2_DM4HeavyDistortion", 424: "HD2_DM4JetFuzz", 425: "HD2_DM4JumboFuzz",
           426: "HD2_DM4Line6Distortion", 427: "HD2_DM4Line6Drive",
           428: "HD2_DM4OctaveFuzz", 429: "HD2_DM4Overdrive", 431: "HD2_DM4Screamer", 434: "HD2_DM4TubeDrive",
           453: "HD2_M1380AFlanger", 454: "HD2_M13ACFlanger",
           455: "HD2_MM4AnalogChorus", 456: "HD2_MM4AnalogFlanger", 457: "HD2_MM4BarberpolePhaser", 458: "HD2_MM4BiasTremolo"}
# Ids of stock models that no menu shows: the Key model takes its own stock model's id (Transient Shaper, never released).
HIDDEN = {586: "HD2_CompressorTransientShaperMono", 587: "HD2_CompressorTransientShaperStereo"}
COST_PRE = 10                                 # Front's added copy or sum (one 16-sample loop)
COST_TAP, COST_FILT = 25, 55                  # InputTap at most 315 instructions a call (~0.2% of a DSP, ~19 units
#                                                of 9,000), rounded up with a margin; the two biquads + 55 (GK11:
#                                                Hard Gate 115 -> 170). Key Listen: kl.COST_ADD.
CORE, LEVEL, SUM = 0x23f0, 0x80, 0x89
COMP_CORE, ABS, MAX = 0x271a, 0x239d, 0x239e    # Deluxe Comp's core: [audio, detector]; |x|; the larger of two (sample)
NOISE_CORE = 0x2720                            # Noise Gate's core: inputs [audio, key] as Hard Gate's
TAP_MEMBER = 2                                 # after member 1, whose output list is the key buffer in every model
TAP_PATH = TAP_MEMBER + 1                      # paths are 1-based member numbers
KEY_NAME = "Key"
# A model's added knobs follow its n_src stock ones: Key, Low Cut, High Cut, Key Listen (Layout.key_slot, .filters,
# .listen_slot). Hard Gate: 5 stock knobs, so Key 6, the cuts 7 / 8, Listen 9 (FILTERS and kl.SLOT say the same).


class Front:
    """For a stock model without a raw key buffer (Deluxe Comp: member 1 already writes |audio|). A new member 1 makes
    one: a copy of a stock gate's (`src` = that gate: Hard Gate Mono's self copy or Hard Gate Stereo's L + R sum)
    from the block's input to buffer `key`. drop = the stock members left out; rewire = {stock member: its new
    (in buffers, out buffers)}: the first one kept reads the key buffer. Key Listen's ListenWrite then sits right
    after the key filters, because the stock members after them write over the key buffer."""
    def __init__(self, src, key, drop, rewire):
        self.src, self.key, self.drop, self.rewire = src, [key], drop, rewire


class Step:
    """A member a Pairs layout adds: what = cp (copy), mix (two buffers, `gain` dB each), tap (side = L / R), filter
    (side = 0 high-pass, 1 low-pass), lw (ListenWrite), lmix (a mix only Key Listen hears: on while it is On), twin (a second
    copy of stock member `side`, a filter or a gain: with its settings, and on its knobs)."""
    def __init__(self, what, ins, outs, side=None, gain=-6.0):
        self.what, self.ins, self.outs, self.side, self.gain = what, ins, outs, side, gain


HALF = -6.0206                                 # dB: two equal signals mix to the same signal (stock's -6.0: + 0.02 dB)


def cp(a, b):
    return Step("cp", [a], [b])


def taps(a, b):
    return [Step("tap", [], [a], "L"), Step("tap", [], [b], "R")]


def filt(*bufs):
    return [Step("filter", [b], [b], j) for b in bufs for j in (0, 1)]


def lw(b):
    return Step("lw", [b], [])


def mono_key(a, b, src=0):
    """The block's input (buffer src) into a and b, a tap on each, their mix in a, filtered: one raw key."""
    return [cp(src, a), cp(src, b)] + taps(a, b) + [Step("mix", [a, b], [a], gain=HALF)] + filt(a) + [lw(a)]


def stereo_key(a, b, c, left=0, right=1):
    """The left input (buffer left) into a and the right one into b, a tap and the filters on each: a key per side. Key Listen plays
    their mix (buffer c)."""
    return [cp(left, a), cp(right, b)] + taps(a, b) + filt(a, b) + [Step("lmix", sorted([a, b]), [c]), lw(c)]


def side_key(src, b, side):
    """One side of a stereo_key, for a stock block that has its two sides' signals at different places of its member list:
    the signal in buffer src into b, that side's tap, the filters."""
    return [cp(src, b), Step("tap", [], [b], side)] + filt(b)


def twins(*rows):
    """[(stock member, buffer in, buffer out)] -> its twins: the key's own copy of a stock filter (3-Band Comp's crossovers) or gain
    (Ampeg Opto Comp's Compression)."""
    return [Step("twin", [a], [b], k) for k, a, b in rows]


class Pairs:
    """NAM_KEY_PAIRS: how a model takes the two-sided key. head = the members after the stock member 0 (Steps, and stock
    members by number), then come the stock members head doesn't name, in order: none is left out. rewire = {stock
    member: its new (in buffers, out buffers)}; n_buf = the composite's buffers (stock: the highest one used + 1)."""
    def __init__(self, head, rewire, n_buf):
        self.head, self.rewire, self.n_buf = head, rewire, n_buf


class Model:
    """A Sidechain/Key model: a stock dynamics model with InputTap (and the build's key filters / Key Listen) after
    its member 1, whose output list is the key buffer (Hard Gate Mono: the self copy -> [1]; Hard Gate Stereo: the
    L + R sum -> [2]). io = the stock composite's members (type, kind, in buffers, out buffers), checked first;
    tree = the stock model blob's tree / sub-list paths; meter = the path its op 2 node (gain reduction) reads;
    folder = the stock model's Dynamics folder (0 Mono, 1 Stereo), whose browser item is copied.
    picker = the folder item's name with NAM_KEY_TITLE=1 (HGT1; the title then shows TITLE, key_title_arm.py);
    n_src = the stock model's number of parameters; core, level = its core's and Level's member types;
    title = the block's title with NAM_KEY_TITLE=1 (one for the mono and the stereo model);
    front = a Front, when member 1's output is not a raw key; ports = the stock composite's root ports (Key Listen
    takes the next one); pairs = a Pairs, for NAM_KEY_PAIRS=1 (front is for builds without it);
    cat = the browser category (3 Dynamics, 9 Filter), whose folder "Sidechain" gets the model; meter = None: no op 2
    node, a list: one node per path; src_pid = the stock model's preset id, for the models after the first six: they
    take the two-sided key only, their rows need the tables in SDRAM, and a build may give them real-gear names;
    delays = the composite's delay-line records, {its number from 1, kind, 0, words}: a member's word 19 names one;
    swaps = {tree entry: type}: the types the model's own blob puts in place of its composite's (a tree row's word 1);
    slots = the stock knobs' slots, in the order of the knobs (None: 1, 2, ..); hidden = how many of them, the last ones, no page shows
    (a delay's tempo sync): the Key's knobs go before those; cuts = the cuts' (label, short label), for a block that has a Low Cut
    and a High Cut of its own; listed = False: no menu shows the stock model (its id is in HIDDEN); links = links Line 6 left out of the
    stock model's knob map, {(a knob's slot, a member's path)}: the knob becomes input 0 of the node in front of that member."""
    def __init__(self, src, name, display, short, pid, src_cost, comp, n_buf, io, tree, meter, folder, picker=None,
                 n_src=5, core=CORE, level=LEVEL, title="Hard Gate Key", front=None, ports=0, pairs=None, cat=3, src_pid=None,
                 delays=0, swaps=None, slots=None, hidden=0, cuts=None, listed=True, links=()):
        self.n_src, self.core, self.level, self.title = n_src, core, level, title
        self.src, self.name, self.display, self.short = src, name, display, short
        self.picker = picker or display
        self.pid, self.src_cost, self.comp, self.n_buf = pid, src_cost, comp, n_buf
        self.io, self.tree, self.meter, self.folder = io, tree, meter, folder
        self.meters = [] if meter is None else list(meter) if isinstance(meter, (list, tuple)) else [meter]
        self.types = [t for t, _, _, _ in io]
        self.kinds = [k for _, k, _, _ in io]
        self.front, self.ports, self.pairs, self.cat, self.src_pid = front, ports, pairs, cat, src_pid
        self.key = front.key if front else io[1][3]    # the key buffer
        self.delays, self.swaps = delays, swaps or {}
        self.slots, self.hidden, self.cuts, self.listed = list(slots or range(1, n_src + 1)), hidden, cuts, listed
        self.links = links
        assert len(self.slots) == n_src and self.slots == sorted(self.slots) and listed == (pid not in HIDDEN)
        assert len(short) <= 16 and len(display) <= 25 and len(self.picker) <= 25 and io[0][1] == 4
        assert self.kinds.count(8) == 1 and (io[-1][1] == 8 or not front and pairs)    # (Horizon Gate: detectors after it)


# Preset ids: fixed (saved presets name them). Hard Gate Key Stereo: 518 (383 in HGS1 / HGT1; that is NAM A2 Full's now).
MONO = Model("HD2_GateHardGateMono", "HD2_GateHardGateKeyMono", "Hard Gate Key", "Hard Gate Key", 382, 115,
             0x6000e0, 2, [(0, 4, [], [0]), (0, 1, [0], [1]), (CORE, 0, [0, 1], [0]), (LEVEL, 0, [0], [0]),
                           (0, 8, [0], [])], [3, 4], 3, 0, "Hard Gate",
             pairs=Pairs([1] + mono_key(1, 2)[1:], {}, 3))     # (member 1 is mono_key's first copy)
STEREO = Model("HD2_GateHardGateStereo", "HD2_GateHardGateKeyStereo", "Hard Gate Key Stereo", "Hard Gate Key St", 518,
               218, 0x600035, 5, [(0, 4, [], [0, 1]), (SUM, 0, [0, 1], [2]), (CORE, 0, [1, 2], [1]),
                                  (LEVEL, 0, [1], [1]), (0, 1, [0], [3]), (0, 1, [2], [4]), (CORE, 0, [3, 4], [3]),
                                  (LEVEL, 0, [3], [3]), (0, 1, [3], [0]), (0, 8, [0, 1], [])], [2, 3, 4, 7, 8], 7, 1,
               "Hard Gate Stereo", pairs=Pairs([cp(0, 3), cp(1, 4)] + taps(3, 4) + [1] + filt(2) + [lw(2)], {1: ([3, 4], [2])}, 5))
# NAM_KEY_NOISE=1: Noise Gate, the same members as Hard Gate with another core and 3 parameters (Threshold, Decay,
# Level); the stereo one's blob doesn't name the L + R sum (path 2). Preset ids 381 and 605: the last two free ones.
NOISE = Model("HD2_GateNoiseGateMono", "HD2_GateNoiseGateKeyMono", "Noise Gate Key", "Noise Gate Key", 381, 150,
              0x6000ed, 2, [(NOISE_CORE,) + x[1:] if x[0] == CORE else x for x in MONO.io], [3, 4], 3, 0, "Noise Gate",
              3, NOISE_CORE, title="Noise Gate Key", pairs=MONO.pairs)
NOISE_ST = Model("HD2_GateNoiseGateStereo", "HD2_GateNoiseGateKeyStereo", "Noise Gate Key Stereo", "NoiseGate Key St",
                 605, 190, 0x600042, 5, [(NOISE_CORE,) + x[1:] if x[0] == CORE else x for x in STEREO.io],
                 [3, 4, 7, 8], 7, 1, "Noise Gate Stereo", 3, NOISE_CORE, title="Noise Gate Key", pairs=STEREO.pairs)
# NAM_KEY_COMP=1: Deluxe Comp. Stock mono: |audio| -> [1], two filters on it (off: root ports 0, 1), the core on
# [audio, 1], Mix, Level. Here: audio -> [1], InputTap, the key filters, ListenWrite, then |x| in place and the rest.
# Stock stereo: |R| -> [2], |L| -> [3], the larger -> [3]. Here one key for both sides, as Hard Gate Stereo: L + R
# (-6 dB each) -> [3], InputTap .., |x| in place, the rest; so with Key = Self a wide signal is detected lower than
# in the stock block (the same when L = R). Preset ids: RECLAIM.
_CP, _BQ, _MIX = 0x0, 0x102, 0x89
COMP = Model("HD2_CompressorDeluxeCompMono", "HD2_CompressorDeluxeCompKeyMono", "Deluxe Comp Key", "Deluxe Comp Key",
             435, 175, 0x6000ca, 2,
             [(0, 4, [], [0]), (ABS, 0, [0], [1]), (_BQ, 0, [1], [1]), (_BQ, 0, [1], [1]), (COMP_CORE, 0, [0, 1], [1]),
              (_MIX, 0, [0, 1], [0]), (LEVEL, 0, [0], [0]), (0, 8, [0], [])],
             [3, 4, 5, 6, 7], 5, 0, "Deluxe Comp", 7, COMP_CORE, title="Deluxe Comp Key",
             front=Front(MONO, 1, (), {1: ([1], [1])}), ports=2, pairs=Pairs(mono_key(1, 2), {1: ([1], [1])}, 3))
COMP_ST = Model("HD2_CompressorDeluxeCompStereo", "HD2_CompressorDeluxeCompKeyStereo", "Deluxe Comp Key Stereo",
                "DeluxeCmp Key St", 436, 297, 0x60001f, 6,
                [(0, 4, [], [0, 1]), (ABS, 0, [1], [2]), (ABS, 0, [0], [3]), (_CP, 1, [2], [4]), (MAX, 0, [3, 4], [3]),
                 (_BQ, 0, [3], [3]), (_BQ, 0, [3], [2]), (_CP, 1, [2], [3]), (_CP, 1, [3], [2]), (_CP, 1, [1], [4]),
                 (_CP, 1, [3], [5]), (COMP_CORE, 0, [4, 5], [4]), (_CP, 1, [1], [3]), (_MIX, 0, [3, 4], [3]),
                 (LEVEL, 0, [3], [3]), (_CP, 1, [2], [1]), (COMP_CORE, 0, [0, 1], [1]), (_MIX, 0, [0, 1], [0]),
                 (LEVEL, 0, [0], [0]), (_CP, 1, [3], [1]), (0, 8, [0, 1], [])],
                [6, 7, 12, 14, 15, 17, 18, 19], 17, 1, "Deluxe Comp Stereo", 7, COMP_CORE, title="Deluxe Comp Key",
                front=Front(STEREO, 3, (1, 3, 4), {2: ([3], [3])}), ports=2,
                pairs=Pairs(stereo_key(3, 2, 4), {1: ([2], [2]), 2: ([3], [3])}, 6))
# NAM_KEY_ENVF=1: the three envelope filters. All share two composites. Stock mono: audio -> 0x81c (the sensitivity) ->
# [1], the envelope 0x40d, the filter core on [audio, 1], then tone, mix and level. Stereo: the larger of L and R ->
# [2], the same chain on it, a core per side. Here the taps and key filters come first, so 0x81c (mono) or the maximum
# (stereo) reads the key: with Self that is the block's input, as stock. Buffers 3..5 are free until the cores.
ENV, SENS, FCORE = 0x40d, 0x81c, 0x40e
_FM = [(0, 4, [], [0]), (SENS, 0, [0], [1]), (ENV, 0, [1], [1]), (FCORE, 0, [0, 1], [1]), (0x2338, 0, [1], [1]),
       (_MIX, 0, [0, 1], [1]), (_BQ, 0, [1], [1]), (_MIX, 0, [0, 1], [0]), (0x80, 0, [0], [0]), (0, 8, [0], [])]
_FS = [(0, 4, [], [0, 1]), (MAX, 0, [0, 1], [2]), (SENS, 0, [2], [2]), (ENV, 0, [2], [2]), (FCORE, 0, [1, 2], [3]),
       (0x2338, 0, [3], [3]), (_CP, 1, [1], [4]), (_CP, 1, [3], [5]), (_MIX, 0, [4, 5], [4]), (_BQ, 0, [4], [4]),
       (_CP, 1, [1], [3]), (_MIX, 0, [3, 4], [3]), (0x80, 0, [3], [3]), (_CP, 1, [2], [1]), (FCORE, 0, [0, 1], [1]),
       (0x2338, 0, [1], [1]), (_MIX, 0, [0, 1], [1]), (_BQ, 0, [1], [1]), (_MIX, 0, [0, 1], [0]), (0x80, 0, [0], [0]),
       (_CP, 1, [3], [1]), (0, 8, [0, 1], [])]


def _filters(src, disp, short, n_src, mono, stereo):
    """A stock filter's two models. mono, stereo = (preset id, the stock one's id, its DSP cost, blob paths, meter path)."""
    out = []
    for st, (pid, src_pid, cost, tree, meter) in enumerate((mono, stereo)):
        w = ("Mono", "Stereo")[st]
        out.append(Model(f"HD2_Filter{src}{w}", f"HD2_Filter{src}Key{w}", f"{disp} Key" + " Stereo" * st, short[st], pid,
                         cost, (0x6000dc, 0x60002e)[st], (2, 6)[st], (_FM, _FS)[st], tree, meter, st,
                         disp + " Stereo" * st, n_src, FCORE, 0x80, title=f"{disp} Key", cat=9, src_pid=src_pid,
                         pairs=Pairs(stereo_key(3, 4, 5), {1: ([3, 4], [2])}, 6) if st else
                         Pairs(mono_key(1, 2), {1: ([1], [1])}, 3)))
    return out


ENVF = _filters("MutantFilter", "Mutant Filter", ("Mutant Filt Key", "MutantFlt Key St"), 7,
                (449, 137, 179, [2, 3, 4, 5, 8, 9], 5), (450, 139, 263, [3, 4, 5, 6, 12, 13, 15, 16, 19, 20], 16)) + \
    _filters("MysterFilter", "Mystery Filter", ("Mystery Filt Key", "MystryFlt Key St"), 7,
             (442, 138, 181, [2, 3, 4, 6, 7, 8, 9], None),
             (443, 140, 261, [3, 4, 5, 9, 10, 12, 13, 15, 17, 18, 19, 20], None)) + \
    _filters("AutoFilter", "Autofilter", ("Autofilter Key", "AutofilterKey St"), 11,
             (451, 300, 280, [2, 3, 4, 5, 8, 9], 5), (452, 301, 425, [3, 4, 5, 6, 12, 13, 15, 16, 19, 20], 16))
# NAM_KEY_SWELL=1: Autoswell. Stock mono: audio -> a 40 Hz high-pass (a plain copy while root port 0 is 0) -> [1], the
# swell 0x2717 makes the gain of it, 0x233 multiplies the audio by it, Level. Stereo: L + R (0x2391, a plain sum) -> [2],
# one gain for both sides. Here the key takes the audio's place in front of that; the stereo one filters each side,
# because the plain sum would be 6 dB louder in Key Listen. Preset ids: RECLAIM (Blue Comp, Blue Comp Treb).
SWELL_CORE, MUL, ADD = 0x2717, 0x233, 0x2391
SWELL = Model("HD2_CompressorAutoSwellMono", "HD2_CompressorAutoSwellKeyMono", "Autoswell Key", "Autoswell Key", 415, 180,
              0x6000fd, 2, [(0, 4, [], [0]), (_BQ, 0, [0], [1]), (_CP, 1, [0], [1]), (SWELL_CORE, 0, [1], [1]),
                            (MUL, 0, [0, 1], [0]), (LEVEL, 0, [0], [0]), (0, 8, [0], [])],
              [2, 4, 5, 6], None, 0, "Autoswell", 6, SWELL_CORE, title="Autoswell Key", ports=4, src_pid=361,
              pairs=Pairs(mono_key(2, 3), {1: ([2], [1]), 2: ([2], [1])}, 4))
SWELL_ST = Model("HD2_CompressorAutoSwellStereo", "HD2_CompressorAutoSwellKeyStereo", "Autoswell Key Stereo",
                 "Autoswell Key St", 416, 215, 0x600055, 5,
                 [(0, 4, [], [0, 1]), (ADD, 0, [0, 1], [2]), (_BQ, 0, [2], [2]), (SWELL_CORE, 0, [2], [2]),
                  (MUL, 0, [1, 2], [1]), (LEVEL, 0, [1], [1]), (_CP, 1, [0], [3]), (_CP, 1, [2], [4]), (MUL, 0, [3, 4], [3]),
                  (LEVEL, 0, [3], [3]), (_CP, 1, [3], [0]), (0, 8, [0, 1], [])],
                 [2, 3, 4, 5, 6, 9, 10], None, 1, "Autoswell Stereo", 6, SWELL_CORE, title="Autoswell Key", src_pid=362,
                 pairs=Pairs(stereo_key(3, 4, 5), {1: ([3, 4], [2])}, 6))
# NAM_KEY_HORIZON=1: Horizon Gate. The audio goes through a low-pass and a gain; a gain (Sensitivity), two filters and
# the level meter 0x23a4 run on another copy, and the knob map turns the meter's reading into that low-pass and gain.
# The stereo one has such a chain per side. Here the key takes the place of that copy, right key -> right chain. The
# chains come after the output member; SINK ends each. Preset ids: RECLAIM (Red Comp, Tube Comp).
METER, SINK = 0x23a4, 0
_HD = lambda a, b: [(LEVEL, 0, [a], [b]), (_BQ, 0, [b], [b]), (_BQ, 0, [b], [b]), (METER, 0, [b], [b]), (SINK, 0, [b], [])]
HORIZON = Model("HD2_GateHorizonGateMono", "HD2_GateHorizonGateKeyMono", "Horizon Gate Key", "Horizon Gate Key", 430, 300,
                0x60013c, 2, [(0, 4, [], [0]), (_BQ, 0, [0], [1]), (LEVEL, 0, [1], [1]), (0, 8, [1], [])] + _HD(0, 0),
                [2, 3, 5, 6, 7, 8], 8, 0, "Horizon Gate", 4, METER, title="Horizon Gate Key", src_pid=597,
                pairs=Pairs(mono_key(2, 3), {4: ([2], [0])}, 4))
HORIZON_ST = Model("HD2_GateHorizonGateStereo", "HD2_GateHorizonGateKeyStereo", "Horizon Gate Key Stereo",
                   "HorizGate Key St", 433, 500, 0x60009f, 4,
                   [(0, 4, [], [0, 1])] + _HD(1, 2) + [(_BQ, 0, [1], [1]), (LEVEL, 0, [1], [1]), (_BQ, 0, [0], [2]),
                    (LEVEL, 0, [2], [2]), (_CP, 1, [1], [3]), (0, 8, [2, 3], [])] + _HD(0, 0),
                   [2, 3, 4, 5, 7, 8, 9, 10, 13, 14, 15, 16], (16, 5), 1, "Horizon Gate Stereo", 4, METER,
                   title="Horizon Gate Key", src_pid=598,
                   pairs=Pairs(stereo_key(4, 5, 6), {1: ([5], [2]), 12: ([4], [0])}, 7))
# NAM_KEY_KINKY=1, NAM_KEY_ROCHESTER=1: Kinky Comp and Rochester Comp. Both: tone filters, a copy of their output for the
# compressor (wet), then the detector on the same buffer: a gain (0x81c), filters, |x|, a gain, the core. The key goes in
# after the tone filters, where the detector starts, so with Self the detector hears them as in stock and another key
# comes in as it is. Rochester's wet path has a 2 ms delay (0x2396, a delay-line record), so its detector is 2 ms ahead.
# Stereo: the larger of the two sides' detectors works both, as stock. Preset ids: RECLAIM (Buzz Saw .. Facial Fuzz).
KINKY_CORE, DELAY = 0x2719, 0x2396
KINKY = Model("HD2_CompressorKinkyCompMono", "HD2_CompressorKinkyCompKeyMono", "Kinky Comp Key", "Kinky Comp Key", 418, 535,
              0x600118, 4, [(0, 4, [], [0]), (_BQ, 0, [0], [1]), (_BQ, 0, [1], [1])] + [(_BQ, 0, [0], [0])] * 3 +
              [(LEVEL, 0, [0], [2]), (SENS, 0, [0], [0]), (_BQ, 0, [0], [0]), (_BQ, 0, [0], [0]), (ABS, 0, [0], [0]),
               (LEVEL, 0, [0], [0]), (_CP, 1, [0], [3]), (KINKY_CORE, 0, [2, 3], [2]), (_BQ, 0, [2], [2]),
               (_MIX, 0, [1, 2], [1]), (LEVEL, 0, [1], [1]), (0, 8, [1], [])],
              [2, 3, 4, 5, 6, 7, 9, 10, 12, 14, 15, 16, 17], 14, 0, "Kinky Comp", 5, KINKY_CORE, title="Kinky Comp Key",
              src_pid=476, pairs=Pairs([1, 2, 3, 4, 5, 6] + mono_key(4, 5), {7: ([4], [0])}, 6),
              swaps={9: 0x2711, 14: 0x2710})
KINKY_ST = Model("HD2_CompressorKinkyCompStereo", "HD2_CompressorKinkyCompKeyStereo", "Kinky Comp Key Stereo",
                 "KinkyComp Key St", 419, 1010, 0x600080, 8,
                 [(0, 4, [], [0, 1]), (_BQ, 0, [1], [2]), (_BQ, 0, [2], [2]), (_BQ, 0, [2], [2]), (LEVEL, 0, [2], [3]),
                  (_BQ, 0, [0], [4]), (_BQ, 0, [4], [4]), (_BQ, 0, [4], [4]), (LEVEL, 0, [4], [5]),
                  (SENS, 0, [4], [4]), (_BQ, 0, [4], [4]), (_BQ, 0, [4], [4]), (ABS, 0, [4], [4]),
                  (SENS, 0, [2], [2]), (_BQ, 0, [2], [2]), (_BQ, 0, [2], [2]), (ABS, 0, [2], [2]),
                  (_CP, 1, [4], [6]), (_CP, 1, [2], [7]), (MAX, 0, [6, 7], [6]), (LEVEL, 0, [6], [2]), (_CP, 1, [2], [4]),
                  (KINKY_CORE, 0, [3, 4], [3]), (_BQ, 0, [3], [3]), (_BQ, 0, [1], [1]), (_BQ, 0, [1], [1]), (_CP, 1, [3], [2]),
                  (_MIX, 0, [1, 2], [1]), (LEVEL, 0, [1], [1]), (_BQ, 0, [0], [0]), (_BQ, 0, [0], [0]), (LEVEL, 0, [6], [6]),
                  (KINKY_CORE, 0, [5, 6], [5]), (_BQ, 0, [5], [5]), (_CP, 1, [0], [4]), (_MIX, 0, [4, 5], [4]),
                  (LEVEL, 0, [4], [4]), (_CP, 1, [4], [0]), (0, 8, [0, 1], [])],
                 [2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 15, 16, 21, 23, 24, 25, 26, 28, 29, 30, 31, 32, 33, 34, 36, 37], 33, 1,
                 "Kinky Comp Stereo", 5, KINKY_CORE, title="Kinky Comp Key", src_pid=477,
                 pairs=Pairs([1, 2, 3, 4, 5, 6, 7, 8] + stereo_key(6, 7, 8, 4, 2), {9: ([6], [4]), 13: ([7], [2])}, 9),
                 swaps={11: 0x2711, 15: 0x2711, 23: 0x2710, 33: 0x2710})
ROCHESTER = Model("HD2_CompressorRochesterCompMono", "HD2_CompressorRochesterCompKeyMono", "Rochester Comp Key",
                  "Rochester Key", 420, 450, 0x600128, 4,
                  [(0, 4, [], [0])] + [(_BQ, 0, [0], [0])] * 3 +
                  [(DELAY, 0, [0], [1]), (LEVEL, 0, [1], [2]), (SENS, 0, [0], [0]), (_BQ, 0, [0], [0]), (ABS, 0, [0], [0]),
                   (LEVEL, 0, [0], [0]), (_CP, 1, [0], [3]), (COMP_CORE, 0, [2, 3], [2]), (_BQ, 0, [2], [2]),
                   (_MIX, 0, [1, 2], [1]), (LEVEL, 0, [1], [1]), (0, 8, [1], [])],
                  [2, 3, 4, 5, 6, 8, 10, 12, 13, 14, 15], 12, 0, "Rochester Comp", 8, COMP_CORE, title="Rochester Comp Key",
                  src_pid=557, pairs=Pairs([1, 2, 3, 4, 5] + mono_key(4, 5), {6: ([4], [0])}, 6), delays=1)
ROCHESTER_ST = Model("HD2_CompressorRochesterCompStereo", "HD2_CompressorRochesterCompKeyStereo", "Rochester Comp Key Stereo",
                     "Rochester Key St", 421, 900, 0x600093, 8,
                     [(0, 4, [], [0, 1])] + [(_BQ, 0, [1], [1])] * 3 + [(DELAY, 0, [1], [2]), (LEVEL, 0, [2], [3])] +
                     [(_BQ, 0, [0], [0])] * 3 + [(DELAY, 0, [0], [4]), (LEVEL, 0, [4], [5]),
                      (SENS, 0, [0], [0]), (_BQ, 0, [0], [0]), (ABS, 0, [0], [0]),
                      (SENS, 0, [1], [1]), (_BQ, 0, [1], [1]), (ABS, 0, [1], [1]), (MAX, 0, [0, 1], [0]), (LEVEL, 0, [0], [1]),
                      (_CP, 1, [3], [6]), (_CP, 1, [1], [7]), (COMP_CORE, 0, [6, 7], [6]), (_BQ, 0, [6], [6]), (_CP, 1, [6], [3]),
                      (_MIX, 0, [2, 3], [2]), (LEVEL, 0, [2], [2]), (LEVEL, 0, [0], [0]), (_CP, 1, [0], [6]),
                      (COMP_CORE, 0, [5, 6], [5]), (_BQ, 0, [5], [5]), (_MIX, 0, [4, 5], [4]), (LEVEL, 0, [4], [4]),
                      (_CP, 1, [4], [1]), (0, 8, [1, 2], [])],
                     [2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 16, 19, 22, 23, 25, 26, 27, 29, 30, 31, 32], 29, 1,
                     "Rochester Comp Stereo", 8, COMP_CORE, title="Rochester Comp Key", src_pid=558,
                     pairs=Pairs(list(range(1, 11)) + stereo_key(6, 7, 8), {11: ([6], [0]), 14: ([7], [1])}, 9), delays=2)
# NAM_KEY_STUDIO=1, NAM_KEY_SQUEEZE=1: LA Studio Comp and Red Squeeze, two stock models on one pair of composites (their
# blobs swap other types in). Each Key model has its own copy. The same places as Kinky Comp: tone filters, whose output
# the sound (through a clipper) and the detector share; the key goes in where the detector starts. Stereo: stock works
# the right side's detector through (4..8) before the left side's tone filters (9..11), so each side's key goes in at its
# own place, the right one first, and the stock members keep their order. Preset ids: RECLAIM (Fuzz Pi .. Jumbo Fuzz).
CLIP, WAVE = 0x23f3, 0x832
_LA_DET = lambda i, o: [(SENS, 0, [i], [o])] + [(_BQ, 0, [o], [o])] * 3 + [(ABS, 0, [o], [o])]
_LA_OUT = lambda b: [(LEVEL, 0, [b], [b]), (WAVE, 0, [b], [b])] + [(_BQ, 0, [b], [b])] * 4
_LA_MONO = dict(comp=0x6000cb, n_buf=5, io=[
    (0, 4, [], [0]), (_BQ, 0, [0], [1]), (_BQ, 0, [1], [1]), (_BQ, 0, [1], [1])] + _LA_DET(1, 2) + [
    (LEVEL, 0, [2], [2]), (_CP, 1, [1], [3]), (_CP, 1, [1], [4]), (CLIP, 0, [3, 4], [3]), (LEVEL, 0, [3], [3]),
    (_CP, 1, [3], [1]), (KINKY_CORE, 0, [1, 2], [1])] + _LA_OUT(1) + [
    (_MIX, 0, [0, 1], [0]), (LEVEL, 0, [0], [0]), (0, 8, [0], [])], meter=16, folder=0,
    pairs=Pairs([1, 2, 3] + mono_key(5, 6, 1), {4: ([5], [2])}, 7))
_LA_STEREO = dict(comp=0x60001e, n_buf=8, io=[
    (0, 4, [], [0, 1]), (_BQ, 0, [1], [2]), (_BQ, 0, [2], [2]), (_BQ, 0, [2], [2])] + _LA_DET(2, 3) + [
    (_BQ, 0, [0], [4]), (_BQ, 0, [4], [4]), (_BQ, 0, [4], [4])] + _LA_DET(4, 5) + [
    (_CP, 1, [3], [6]), (MAX, 0, [5, 6], [5]), (LEVEL, 0, [5], [3]), (_CP, 1, [2], [6]), (_CP, 1, [2], [7]),
    (CLIP, 0, [6, 7], [6]), (LEVEL, 0, [6], [6]), (_CP, 1, [6], [2]), (KINKY_CORE, 0, [2, 3], [2])] + _LA_OUT(2) + [
    (_MIX, 0, [1, 2], [1]), (LEVEL, 0, [1], [1]), (_CP, 1, [4], [3]), (CLIP, 0, [3, 4], [3]), (LEVEL, 0, [3], [3]),
    (LEVEL, 0, [5], [5]), (_CP, 1, [5], [4]), (KINKY_CORE, 0, [3, 4], [3])] + _LA_OUT(3) + [
    (_CP, 1, [0], [2]), (_MIX, 0, [2, 3], [2]), (LEVEL, 0, [2], [2]), (_CP, 1, [2], [0]), (0, 8, [0, 1], [])],
    meter=40, folder=1, pairs=Pairs([1, 2, 3] + side_key(2, 9, "R") + list(range(4, 12)) + side_key(4, 8, "L") +
                                      [Step("lmix", [8, 9], [10]), lw(10)], {4: ([9], [3]), 12: ([8], [5])}, 11))
STUDIO = Model("HD2_CompressorLAStudioCompMono", "HD2_CompressorLAStudioCompKeyMono", "LA Studio Comp Key", "LA Studio Key", 422,
               578, picker="LA Studio Comp", n_src=6, core=KINKY_CORE, title="LA Studio Comp Key", src_pid=120, swaps={13: MAX},
               tree=[2, 3, 4, 5, 6, 7, 8, 10, 13, 14, 16, 17, 18, 19, 20, 21, 22, 23, 24], **_LA_MONO)
STUDIO_ST = Model("HD2_CompressorLAStudioCompStereo", "HD2_CompressorLAStudioCompKeyStereo", "LA Studio Comp Key Stereo",
                  "LA Studio Key St", 423, 1080, picker="LA Studio Comp Stereo", n_src=6, core=KINKY_CORE, title="LA Studio Comp Key", src_pid=125,
                  swaps={23: MAX, 36: MAX},
                  tree=[2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14, 15, 16, 20, 23, 24, 26, 27, 28, 29, 30, 31, 32, 33, 34, 36, 37,
                        38, 40, 41, 42, 43, 44, 45, 46, 48, 49], **_LA_STEREO)
SQUEEZE = Model("HD2_CompressorRedSqueezeMono", "HD2_CompressorRedSqueezeKeyMono", "Red Squeeze Key", "Red Squeeze Key", 424,
                897, picker="Red Squeeze", n_src=3, core=KINKY_CORE, title="Red Squeeze Key", src_pid=121, swaps={6: 0x2711, 16: 0x2710, 18: 0x225},
                tree=[2, 3, 4, 6, 7, 8, 10, 13, 14, 16, 17, 18, 19, 20, 21, 22, 23], **_LA_MONO)
SQUEEZE_ST = Model("HD2_CompressorRedSqueezeStereo", "HD2_CompressorRedSqueezeKeyStereo", "Red Squeeze Key Stereo",
                   "Red Sqz Key St", 425, 1223, picker="Red Squeeze Stereo", n_src=3, core=KINKY_CORE, title="Red Squeeze Key", src_pid=126,
                   swaps={6: 0x2711, 14: 0x2711, 26: 0x2710, 40: 0x2710, 28: 0x225, 42: 0x225},
                   tree=[2, 3, 4, 6, 7, 8, 10, 11, 12, 14, 15, 16, 20, 23, 24, 26, 27, 28, 29, 30, 31, 32, 33, 36, 37, 38, 40, 41,
                         42, 43, 44, 45, 46, 48], **_LA_STEREO)
# NAM_KEY_3BAND=1: 3-Band Comp. Stock splits the sound in three (high: two high-passes at Hi X; mid: two low-passes at Hi X, two
# high-passes at Lo X; low: two low-passes at Lo X), and each band's compressor hears its own band. The key takes the same way: after
# Low Cut and High Cut (and Key Listen) it goes through twins of the crossover filters, on the same knobs, and each band of it feeds that
# band's detector. Stereo: a key per side; the stock Detector knob links the sides as before. Line 6's stereo blob leaves the left low
# band's first filter (member 27) without a knob, at 1000 Hz, and writes the right one's (30) twice. The twins take whatever writers the
# stock blob in the image has: with NAM_3BAND_FIX=1 (stage_3band_fix.py, run before) both blocks are right, without it both are as
# Line 6's, and Key = Self is the stock block either way. Preset ids: RECLAIM (L6 Distortion, L6 Drive).
MIX4, MUTE = 0x236, 0x225
_3B_BAND = lambda i, b, n: [(_BQ, 0, [i], [b])] + [(_BQ, 0, [b], [b])] * (n - 1)
_3B_MONO = [(0, 4, [], [0]), (LEVEL, 0, [0], [0])] + \
    _3B_BAND(0, 1, 2) + [(ABS, 0, [1], [2]), (COMP_CORE, 0, [1, 2], [1])] + \
    _3B_BAND(0, 2, 4) + [(ABS, 0, [2], [3]), (COMP_CORE, 0, [2, 3], [2])] + \
    _3B_BAND(0, 3, 2) + [(ABS, 0, [3], [4]), (COMP_CORE, 0, [3, 4], [3])] + \
    [(MUTE, 0, [0], [0]), (_CP, 1, [0], [4]), (MIX4, 0, [1, 2, 3, 4], [1]), (LEVEL, 0, [1], [1]), (0, 8, [1], [])]
_3B_CP = lambda *ab: [(_CP, 1, [a], [b]) for a, b in ab]
_3B_STEREO = [(0, 4, [], [0, 1]),
    (LEVEL, 0, [1], [1]), (MUTE, 0, [1], [2])] + _3B_BAND(1, 3, 2) + [(ABS, 0, [3], [4]),
    (LEVEL, 0, [0], [0]), (MUTE, 0, [0], [5])] + _3B_BAND(0, 6, 2) + [(ABS, 0, [6], [7])] + _3B_CP((4, 8)) + [
    (MAX, 0, [7, 8], [7])] + _3B_CP((7, 4)) + \
    _3B_BAND(0, 8, 4) + [(ABS, 0, [8], [9])] + _3B_BAND(1, 10, 4) + [(ABS, 0, [10], [11])] + _3B_CP((9, 12), (11, 13)) + [
    (MAX, 0, [12, 13], [9])] + \
    _3B_BAND(0, 0, 2) + [(ABS, 0, [0], [12])] + _3B_BAND(1, 1, 2) + [(ABS, 0, [1], [13]), (MAX, 0, [12, 13], [12])] + \
    _3B_CP((9, 14), (9, 14), (9, 11), (12, 9), (12, 9), (12, 13), (1, 12)) + [
    (COMP_CORE, 0, [12, 13], [12]), (COMP_CORE, 0, [3, 4], [3]), (COMP_CORE, 0, [10, 11], [10])] + \
    _3B_CP((3, 15), (10, 16), (12, 17), (2, 18)) + [(MIX4, 0, [15, 16, 17, 18], [15]), (LEVEL, 0, [15], [15]),
    (COMP_CORE, 0, [6, 7], [6])] + _3B_CP((8, 13)) + [(COMP_CORE, 0, [13, 14], [13])] + _3B_CP((9, 1)) + [
    (COMP_CORE, 0, [0, 1], [0])] + _3B_CP((6, 2), (13, 3), (0, 4)) + [
    (MIX4, 0, [2, 3, 4, 5], [2]), (LEVEL, 0, [2], [2])] + _3B_CP((15, 3)) + [(0, 8, [2, 3], [])]
BAND3 = Model("HD2_Compressor3BandCompMono", "HD2_Compressor3BandCompKeyMono", "3-Band Comp Key", "3-Band Comp Key", 426, 400,
              0x6000fe, 5, _3B_MONO, [2, 3, 4, 6, 7, 8, 9, 10, 12, 13, 14, 16, 17, 19, 20], [16, 12, 6], 0, "3-Band Comp", n_src=12,
              core=COMP_CORE, title="3-Band Comp Key", src_pid=367,
              pairs=Pairs([1] + mono_key(5, 6) + twins((2, 5, 6), (3, 6, 6), (6, 5, 7), (7, 7, 7), (8, 7, 7), (9, 7, 7),
                                                       (12, 5, 5), (13, 5, 5)),
                          {4: ([6], [2]), 10: ([7], [3]), 14: ([5], [4])}, 8))
BAND3_ST = Model("HD2_Compressor3BandCompStereo", "HD2_Compressor3BandCompKeyStereo", "3-Band Comp Key Stereo", "3-Band Key St",
                 427, 800, 0x600056, 19, _3B_STEREO,
                 [2, 3, 4, 5, 7, 8, 9, 10, 15, 16, 17, 18, 20, 21, 22, 23, 28, 29, 31, 32, 42, 43, 44, 49, 50, 51, 53, 55, 59, 60],
                 [55, 53, 51], 1, "3-Band Comp Stereo", n_src=13, core=COMP_CORE, title="3-Band Comp Key", ports=1, src_pid=368,
                 pairs=Pairs([1] + side_key(1, 20, "R") + twins((3, 20, 21), (4, 21, 21)) + [2, 3, 4, 5, 6] +
                             side_key(0, 19, "L") + [Step("lmix", [19, 20], [21]), lw(21)] +
                             twins((8, 19, 21), (9, 21, 21), (14, 19, 22), (15, 22, 22), (16, 22, 22), (17, 22, 22),
                                   (19, 20, 23), (20, 23, 23), (21, 23, 23), (22, 23, 23),
                                   (27, 19, 19), (28, 19, 19), (30, 20, 20), (31, 20, 20)),
                             {5: ([21], [4]), 10: ([21], [7]), 18: ([22], [9]), 23: ([23], [11]), 29: ([19], [12]),
                              32: ([20], [13])}, 24))
# NAM_KEY_OPTO=1: Ampeg Opto Comp. Compression is two gains: one on the block's input, for the sound and the detector (member 1; right side
# 1, left side 11), and one in the detector. The key goes in at the block's input and gets a twin of the first one, so the knob does all of its
# work for every key, and with Self the detector hears what it hears in stock. Stereo: a detector per side, as stock. Ids: RECLAIM
# (Octave Fuzz, Overdrive).
_OP = lambda i, w, d: [(LEVEL, 0, [i], [w]), (SENS, 0, [w], [d]), (_BQ, 0, [d], [d]), (_BQ, 0, [d], [d]), (ABS, 0, [d], [d]), (LEVEL, 0, [d], [d])]
MIX2 = 0x84
OPTO = Model("HD2_CompressorOptoCompMono", "HD2_CompressorOptoCompKeyMono", "Ampeg Opto Comp Key", "Ampeg Opto Key", 428, 600,
             0x60014d, 3, [(0, 4, [], [0])] + _OP(0, 1, 2) + [(KINKY_CORE, 0, [1, 2], [1]), (_CP, 1, [0], [2]), (MIX2, 0, [1, 2], [1]),
                           (LEVEL, 0, [1], [1]), (0, 8, [1], [])],
             [2, 4, 5, 7, 8, 10, 11], 8, 0, "Ampeg Opto Comp", 4, KINKY_CORE, title="Ampeg Opto Comp Key", src_pid=651,
             swaps={4: 0x2711, 8: 0x2710},
             pairs=Pairs(mono_key(3, 4) + twins((1, 3, 3)), {2: ([3], [2])}, 5))
OPTO_ST = Model("HD2_CompressorOptoCompStereo", "HD2_CompressorOptoCompKeyStereo", "Ampeg Opto Comp Key St", "AmpegOpto Key St", 429, 950,
                0x6000ae, 6, [(0, 4, [], [0, 1])] + _OP(1, 2, 3) + [(KINKY_CORE, 0, [2, 3], [2]), (_CP, 1, [1], [3]), (MIX2, 0, [2, 3], [2]),
                              (LEVEL, 0, [2], [2])] + _OP(0, 1, 3) + [(_CP, 1, [1], [4]), (_CP, 1, [3], [5]), (KINKY_CORE, 0, [4, 5], [4]),
                              (_CP, 1, [0], [5]), (MIX2, 0, [4, 5], [4]), (LEVEL, 0, [4], [4]), (_CP, 1, [4], [1]), (0, 8, [1, 2], [])],
                [2, 4, 5, 7, 8, 10, 11, 12, 14, 15, 17, 20, 22, 23], 20, 1, "Ampeg Opto Comp Stereo", 4, KINKY_CORE,
                title="Ampeg Opto Comp Key", src_pid=652,
                swaps={4: 0x2711, 8: 0x2710, 14: 0x2711, 20: 0x2710},
                pairs=Pairs(stereo_key(6, 7, 8) + twins((11, 6, 6), (1, 7, 7)), {2: ([7], [3]), 12: ([6], [3])}, 9))
# NAM_KEY_DELAY=1: Ducked Delay. A gain (member 9; stereo: 9 right, 21 left) and an envelope (0x440, with Threshold, Ducking, attack and
# release) run on a copy of the block's input and turn the repeats down: the key takes that copy's place. The delay lines (0x2397 reads,
# 0x2394 writes) are the stock ones. Root ports 0..2: its Low Cut, its High Cut, Dyn Type. Its two last knobs, tempo sync, are shown on no
# page: they stay last, and what the Time knob says about them (their slots) follows. Ids: RECLAIM (Screamer, Tube Drive).
DUCK_ENV, DL_READ, DL_WRITE, ONE, CLEAR = 0x440, 0x2397, 0x2394, 0x2714, 2
_DD_IN = lambda i, r, o: [(_BQ, 0, [i], [o]), (DL_READ, 0, [], [r]), (_MIX, 0, [o, r], [o]), (_BQ, 0, [o], [o]), (_BQ, 0, [o], [o]),
                          (DL_WRITE, 0, [o], [])]
_DD_ENV = lambda i, o: [(LEVEL, 0, [i], [o]), (DUCK_ENV, 0, [o], [o])]
_DD_ONE = lambda o: [(ONE, 0, [], [o]), (0, CLEAR, [], [o])]
_CUTS = tuple((f"{key_words.WORD} {a} Cut", f"{key_words.WORD} {b}Cut") for a, b in (("Low", "Lo"), ("High", "Hi")))
DUCKED = Model("HD2_DelayDuckedDelayMono", "HD2_DelayDuckedDelayKeyMono", "Ducked Delay Key", "Ducked Delay Key", 431, 286,
               0x6000e5, 6, [(0, 4, [], [0])] + _DD_IN(0, 2, 1) + _DD_ONE(1) + _DD_ENV(0, 3) + [
                   (_CP, 1, [1], [4]), (_CP, 1, [3], [5]), (ADD, 0, [4, 5], [4]), (ABS, 0, [4], [4]), (_CP, 1, [4], [1]),
                   (MUL, 0, [1, 2], [1]), (_MIX, 0, [0, 1], [0]), (LEVEL, 0, [0], [0]), (0, 8, [0], [])],
               [3, 4, 5, 6, 10, 11, 17, 18, 19], None, 0, "Ducked Delay", 13, DUCK_ENV, title="Ducked Delay Key", ports=3, cat=6,
               src_pid=77, delays=1, slots=[1, 2, 3, 4, 5, 6, 8, 9, 10, 11, 12, 13, 14], hidden=2, cuts=_CUTS,
               pairs=Pairs(mono_key(6, 7), {9: ([6], [3])}, 8))
DUCKED_ST = Model("HD2_DelayDuckedDelayStereo", "HD2_DelayDuckedDelayKeyStereo", "Ducked Delay Key Stereo", "DuckedDly Key St", 434, 448,
                  0x600039, 7, [(0, 4, [], [0, 1])] + _DD_IN(1, 3, 2) + _DD_ONE(2) + _DD_ENV(1, 4) + [
                      (_CP, 1, [2], [5]), (_CP, 1, [4], [6]), (ADD, 0, [5, 6], [5]), (ABS, 0, [5], [5]), (_CP, 1, [5], [2]),
                      (MUL, 0, [2, 3], [2]), (_MIX, 0, [1, 2], [1]), (LEVEL, 0, [1], [1])] + _DD_ONE(2) + _DD_ENV(0, 3) + [
                      (ADD, 0, [2, 3], [2]), (ABS, 0, [2], [2]), (DL_READ, 0, [], [3]), (_BQ, 0, [0], [4]), (_CP, 1, [3], [5]),
                      (_MIX, 0, [4, 5], [4]), (_BQ, 0, [4], [4]), (_BQ, 0, [4], [4]), (DL_WRITE, 0, [4], []), (MUL, 0, [2, 3], [2]),
                      (_CP, 1, [0], [3]), (_CP, 1, [2], [4]), (_MIX, 0, [3, 4], [3]), (LEVEL, 0, [3], [3]), (_CP, 1, [3], [0]),
                      (0, 8, [0, 1], [])],
                  [3, 4, 5, 6, 10, 11, 18, 19, 22, 23, 26, 29, 30, 31, 33, 36, 37], None, 1, "Ducked Delay Stereo", 14, DUCK_ENV,
                  title="Ducked Delay Key", ports=3, cat=6, src_pid=85, delays=2, hidden=2, cuts=_CUTS,
                  pairs=Pairs(stereo_key(7, 8, 9), {9: ([8], [4]), 21: ([7], [3])}, 10))
# NAM_KEY_TRANSIENT=1: Transient Shaper, a finished stock model that no menu shows (DSP cost 2150 / 3950, as Line 6 set it). Per side, four
# envelopes on the block's input in pairs (a fast one less a slow one), each pair into a level reading; the knob map turns those into the gains of
# the sound. The key feeds the envelopes. The stereo block's left ones come after the output member. Ids: its own (HIDDEN).
# A fault of Line 6's in the stereo one, found on the unit 2026-12-25: Attack and Sustain reach the left side's gains only (members 24, 25),
# so its right side did nothing. links adds the two for the right side (17, 16), as the mono block has them; all else there is complete.
READING = 0x92
_TS_DET = lambda i, a, b, c: [(ENV, 0, [i], [a]), (MUTE, 0, [a], [a]), (ENV, 0, [i], [b])] + ([(_CP, 1, [a], [c])] if c is not None else []) + [
    (ADD, 0, [b, c] if c is not None else [b, a], [b]), (METER, 0, [b], [b]), (READING, 0, [b], [])]
_TS_WET = lambda i, a, b, c: [(LEVEL, 0, [i], [a]), (LEVEL, 0, [i], [b])] + ([(_CP, 1, [a], [c])] if c is not None else []) + [
    (ADD, 0, [b, c] if c is not None else [a, b], [b if c is not None else a])]
TRANSIENT = Model("HD2_CompressorTransientShaperMono", "HD2_CompressorTransientShaperKeyMono", "Transient Shaper Key", "Transient Key", 586, 2150,
                  0x600139, 4, [(0, 4, [], [0])] + _TS_DET(0, 1, 2, 3) * 2 + _TS_WET(0, 1, 2, 3) + [
                      (LEVEL, 0, [2], [2]), (_CP, 1, [2], [1]), (MIX2, 0, [0, 1], [0]), (LEVEL, 0, [0], [0]), (0, 8, [0], [])],
                  [2, 4, 7, 9, 11, 14, 16, 17, 20, 22, 23], [14, 7], 0, "Transient Shaper", 6, ENV, title="Transient Shaper Key",
                  src_pid=586, listed=False,
                  pairs=Pairs(mono_key(4, 5), {1: ([4], [1]), 3: ([4], [2]), 8: ([4], [1]), 10: ([4], [2])}, 6))
TRANSIENT_ST = Model("HD2_CompressorTransientShaperStereo", "HD2_CompressorTransientShaperKeyStereo", "Transient Shaper Key St", "Transient Key St",
                     587, 3950, 0x60009b, 5, [(0, 4, [], [0, 1])] + _TS_DET(1, 2, 3, 4) * 2 + _TS_WET(1, 2, 3, 4) + [
                         (LEVEL, 0, [3], [3]), (_CP, 1, [3], [2]), (MIX2, 0, [1, 2], [1]), (LEVEL, 0, [1], [1])] +
                     _TS_WET(0, 2, 3, None) + [(LEVEL, 0, [2], [2]), (_CP, 1, [0], [3]), (_CP, 1, [2], [4]), (MIX2, 0, [3, 4], [3]),
                         (LEVEL, 0, [3], [3]), (_CP, 1, [1], [4]), (0, 8, [3, 4], [])] + _TS_DET(0, 1, 2, 3) + [
                         (ENV, 0, [0], [1]), (MUTE, 0, [1], [1]), (ENV, 0, [0], [0]), (ADD, 0, [0, 1], [0]), (METER, 0, [0], [0]),
                         (READING, 0, [0], [])],
                     [2, 4, 7, 9, 11, 14, 16, 17, 20, 22, 23, 24, 25, 27, 30, 31, 34, 36, 39, 41, 43, 45], [45, 39, 7, 14], 1,
                     "Transient Shaper Stereo", 6, ENV, title="Transient Shaper Key", src_pid=587, listed=False, links=((1, 17), (2, 16)),
                     pairs=Pairs(stereo_key(5, 6, 7), {1: ([6], [2]), 3: ([6], [3]), 8: ([6], [2]), 10: ([6], [3]), 33: ([5], [1]),
                                                       35: ([5], [2]), 40: ([5], [1]), 42: ([5], [0])}, 8))
# NAM_KEY_FLANGER=1: Dynamix Flanger. One control signal moves a delay (0x216) on the sound: the LFO (0x256 with Speed), an envelope or the
# Manual knob, each behind a gate (0x225) that Ctl Select opens. The envelope's chain (a filter, Env Lag, Env Input, CV Decay and Dyn) starts
# with a copy of the block's input: the key takes that copy's place, before the gate, so the LFO, the Manual knob and the sound never meet
# it. Stereo: the larger of the two sides works one envelope, and that one control signal both delays, as stock. Its two last knobs,
# tempo sync, are hidden as Ducked Delay's. Ids: RECLAIM (80A Flanger, AC Flanger).
SWEEP, GATE_CTL, LFO, SUM3, INVERT = 0x216, 0x225, 0x256, 0x251f, 0x255
_DF_CTL = lambda e, a, b: [(_BQ, 0, [e], [e]), (ONE, 0, [], [a]), (SWEEP, 0, [e, a], [e]), (SENS, 0, [e], [e]), (ENV, 0, [e], [e]),
                           (GATE_CTL, 0, [e], [e])] + [x for c in (a, b) for x in (
                               (ONE, 0, [], [c]), (LFO, 0, [c], [c]), (GATE_CTL, 0, [c], [c]))] + [
                          (SUM3, 0, [e, a, b], [e]), (LFO, 0, [e], [e]), (INVERT, 0, [e], [e])]
_DF_WET = lambda i, e, o: [(SWEEP, 0, [i, e], [o]), (GATE_CTL, 0, [o], [o]), (_BQ, 0, [o], [o]), (_BQ, 0, [o], [o])]
FLANGER = Model("HD2_FlangerDynamixFlangerMono", "HD2_FlangerDynamixFlangerKeyMono", "Dynamix Flanger Key", "Dynamix Flng Key", 453, 390,
                0x6000ef, 4, [(0, 4, [], [0]), (_BQ, 0, [0], [1])] + _DF_CTL(1, 2, 3)[1:] + _DF_WET(0, 1, 1) + [
                    (MIX2, 0, [0, 1], [0]), (_BQ, 0, [0], [0]), (0, 8, [0], [])],
                [4, 5, 6, 7, 9, 10, 12, 13, 15, 17, 18, 21], None, 0, "Dynamix Flanger", 15, ENV, MIX2, title="Dynamix Flanger Key", cat=5,
                src_pid=304, hidden=2, pairs=Pairs(mono_key(4, 5), {1: ([4], [1])}, 6))
FLANGER_ST = Model("HD2_FlangerDynamixFlangerStereo", "HD2_FlangerDynamixFlangerKeyStereo", "Dynamix Flanger Key St", "DynaFlang Key St", 454,
                   530, 0x600046, 6, [(0, 4, [], [0, 1]), (MAX, 0, [0, 1], [2])] + _DF_CTL(2, 3, 4) + _DF_WET(1, 2, 3) + [
                       (_CP, 1, [1], [4]), (_CP, 1, [3], [5]), (MIX2, 0, [4, 5], [4]), (_BQ, 0, [4], [4]), (_CP, 1, [2], [1])] +
                   _DF_WET(0, 1, 1) + [(MIX2, 0, [0, 1], [0]), (_BQ, 0, [0], [0]), (_CP, 1, [4], [1]), (0, 8, [0, 1], [])],
                   [5, 6, 7, 8, 10, 11, 13, 14, 16, 18, 19, 24, 27, 28, 31], None, 1, "Dynamix Flanger Stereo", 15, ENV, MIX2,
                   title="Dynamix Flanger Key", cat=5, src_pid=305, hidden=2,
                   pairs=Pairs(stereo_key(6, 7, 8), {1: ([6, 7], [2])}, 9))
# NAM_KEY_SWELL_DELAY=1: the delays Adriatic Swell and Vintage Swell. Autoswell's chain (a 40 Hz high-pass, the swell 0x2717, a multiply) in
# front of a delay: the swell makes the block's input louder from nothing, dry sound and repeats alike, and hears a copy of that input (stereo:
# L + R, one gain for both sides). The key takes the copy's place, a side each, as in Autoswell. The bucket brigade's reads and writes (0x45a,
# 0x459), Vintage's (0x2397, 0x2394) and all behind the multiply are stock's. The hidden tempo sync values stay on slots 25 and 26, far above
# the Key's. Ids: RECLAIM (Analog Chorus .. Bias Tremolo).


def _io(text):
    """A composite's members from "type[:kind] in>out, ..": "233 0,1>0" = (0x233, 0, [0, 1], [0])."""
    out = []
    for m in text.split(" | "):
        what, bufs = m.split(" ")
        typ, _, kind = what.partition(":")
        out.append((int(typ, 16), int(kind or 0), *([int(x) for x in s.split(",") if x] for s in bufs.split(">"))))
    return out


_VS_BITS = lambda i, o: (f"0:1 {i}>{o} | 46f {o},{i}>{o} | 0:1 {i}>{o} | " + f"102 {o}>{o} | " * 3 + f"23a3 {o}>{o} | " + f"102 {o}>{o} | " * 3 +
                         f"437 {o}>{o} | ")
ADRIATIC = Model("HD2_DelaySwellAdriaticMono", "HD2_DelaySwellAdriaticKeyMono", "Adriatic Swell Key", "Adriatic Swl Key", 455, 640, 0x6000fa, 5,
                 _io("0:4 >0 | 102 0>1 | 2717 1>1 | 233 0,1>0 | 80 0>0 | 45a >1 | 102 1>1 | 102 1>1 | 102 1>1 | 0:1 1>2 | 46f 1,2>1 | 102 1>2 | "
                     "0:1 0>3 | 0:1 2>4 | 89 3,4>3 | 80 3>3 | 0:8 3> | 102 1>1 | 102 1>1 | 102 0>0 | 89 0,1>0 | 0:1 0>1 | 46f 0,1>0 | 102 0>0 | "
                     "102 0>0 | 102 0>0 | 832 0>0 | 459 0>"),
                 [2, 3, 4, 5, 7, 8, 11, 12, 15, 16, 18, 19, 20, 21, 23, 24, 25, 26, 27, 28], None, 0, "Adriatic Swell", 13, SWELL_CORE,
                 title="Adriatic Swell Key", cat=6, src_pid=345, delays=1, slots=[*range(1, 12), 25, 26], hidden=2,
                 pairs=Pairs(mono_key(5, 6), {1: ([5], [1])}, 7))
ADRIATIC_ST = Model("HD2_DelaySwellAdriaticStereo", "HD2_DelaySwellAdriaticKeyStereo", "Adriatic Swell Key Stereo", "AdriSwell Key St", 456, 1120,
                    0x60004e, 10, _io("0:4 >0,1 | 89 0,1>2 | 102 2>2 | 2717 2>2 | 233 1,2>1 | 80 1>1 | 45a >3 | 102 3>3 | 102 3>3 | 102 3>3 | "
                                      "0:1 3>4 | 46f 3,4>3 | 102 3>4 | 0:1 1>5 | 0:1 4>6 | 89 5,6>5 | 80 5>5 | 0:1 0>6 | 0:1 2>7 | 233 6,7>6 | "
                                      "80 6>6 | 45a >0 | 102 0>0 | 102 0>0 | 102 0>0 | 0:1 0>7 | 0:1 0>8 | 46f 7,8>7 | 102 7>0 | 0:1 6>8 | "
                                      "0:1 0>9 | 89 8,9>8 | 80 8>8 | 0:1 8>4 | 0:8 4,5> | 102 7>7 | 102 7>7 | "
                                      "102 6>6 | 89 6,7>6 | 0:1 6>5 | 46f 5,6>5 | 102 5>5 | 102 5>5 | 102 5>5 | 832 5>5 | 459 5> | "
                                      "102 3>3 | 102 3>3 | 102 1>1 | 0:1 3>2 | 89 1,2>1 | 0:1 1>0 | 46f 0,1>0 | 102 0>0 | 102 0>0 | 102 0>0 | "
                                      "832 0>0 | 459 0>"),
                    [3, 4, 5, 6, 8, 9, 12, 13, 16, 17, 21, 23, 24, 28, 29, 32, 33, 36, 37, 38, 39, 41, 42, 43, 44, 45, 46, 47, 48, 49,
                     51, 53, 54, 55, 56, 57, 58], None, 1, "Adriatic Swell Stereo", 15, SWELL_CORE, title="Adriatic Swell Key", cat=6, src_pid=346, delays=2,
                    slots=[*range(1, 14), 25, 26], hidden=2, pairs=Pairs(stereo_key(10, 11, 12), {1: ([10, 11], [2])}, 13))
VINTAGE = Model("HD2_DelaySwellVintageDigitalMono", "HD2_DelaySwellVintageDigitalKeyMono", "Vintage Swell Key", "Vintage Swl Key", 457, 405,
                0x6000fb, 3, _io("0:4 >0 | 102 0>1 | 2717 1>1 | 233 0,1>0 | 80 0>0 | 2397 >1 | 102 1>1 | 89 0,1>2 | 80 2>2 | 0:8 2> | 89 0,1>0 | "
                                 "0:1 0>1 | 46f 0,1>0 | 102 0>0 | 102 0>0 | 102 0>0 | 23a3 0>0 | 102 0>0 | 102 0>0 | 102 0>0 | 437 0>1 | "
                                 "0:1 1>0 | 0:1 0>1 | 0:1 0>2 | 46f 1,2>1 | 2394 1>"),
                [2, 3, 5, 6, 7, 8, 9, 11, 13, 14, 15, 16, 17, 18, 19, 20, 21, 25], None, 0, "Vintage Swell", 13, SWELL_CORE,
                title="Vintage Swell Key", ports=3, cat=6, src_pid=347, delays=1, slots=[*range(1, 12), 25, 26], hidden=2,
                pairs=Pairs(mono_key(3, 4), {1: ([3], [1])}, 5))
VINTAGE_ST = Model("HD2_DelaySwellVintageDigitalStereo", "HD2_DelaySwellVintageDigitalKeyStereo", "Vintage Swell Key Stereo", "VintSwell Key St",
                   458, 730, 0x60004f, 7, _io("0:4 >0,1 | 89 0,1>2 | 102 2>2 | 2717 2>2 | 233 1,2>1 | 80 1>1 | 2397 >3 | 102 3>3 | 0:1 1>4 | "
                                              "0:1 3>5 | 89 4,5>4 | 80 4>4 | 0:1 0>5 | 0:1 2>6 | 233 5,6>5 | 80 5>5 | 2397 >0 | 102 0>0 | "
                                              "0:1 0>6 | 89 5,6>6 | 80 6>6 | 0:1 6>3 | 0:8 3,4> | 0:1 0>6 | 89 5,6>5 | " + _VS_BITS(5, 4) +
                                              "0:1 4>3 | 46f 3,4>3 | 0:1 4>3 | 2394 3> | 2397 >0 | 102 0>0 | 0:1 0>2 | 89 1,2>1 | " +
                                              _VS_BITS(1, 0) + "0:1 0>1 | 46f 0,1>0 | 2394 0>"),
                   [3, 4, 5, 6, 7, 8, 11, 12, 15, 16, 17, 18, 20, 21, 25, 27, 29, 30, 31, 32, 33, 34, 35, 36, 38, 41, 42, 44, 46, 48, 49,
                    50, 51, 52, 53, 54, 55, 57], None, 1, "Vintage Swell Stereo", 14, SWELL_CORE, title="Vintage Swell Key", ports=1, cat=6, src_pid=348,
                   delays=2, slots=[*range(1, 11), 13, 14, 25, 26], hidden=2, pairs=Pairs(stereo_key(7, 8, 9), {1: ([7, 8], [2])}, 10))
# the mono model's names, as before the per-model refactor (tests, stage_main)
SRC_MODEL, NAME, DISPLAY, SHORT, MODEL_PID = MONO.src, MONO.name, MONO.display, MONO.short, MONO.pid
SRC_COST, GATE, GATE_TYPES, GATE_KINDS = MONO.src_cost, MONO.comp, MONO.types, MONO.kinds
COST_SC, COST_KF = SRC_COST + COST_TAP, SRC_COST + COST_TAP + COST_FILT
INT_INPUT_OP, WRITE_OP, READ_OP, FLOAT_INPUT_OP = 0x0b, 1, 2, 10
# NAM_KEY_FILTERS: the EQ block's biquad, two copies after InputTap
EQ_DONOR, EQ = "HD2_EQLowCutHighCutMono", 0x6000d2
BIQUAD = 0x102
TWIN_TYPES = (BIQUAD, LEVEL)
Q = 0.707
F = lambda x: struct.unpack('<I', struct.pack('<f', x))[0]
# (member path, biquad type, frequency = Off, knob slot, Entry 4 name, the donor's parameter). The labels are the
# donor's, unchanged: "Low Cut" / "High Cut" (short "Hi Cut"). The Entry 4 names stay, so presets keep their values.
FILTERS = ((4, 4, 19.9, 7, "KeyLowCut", "LowCut"),
           (5, 3, 20100.0, 8, "KeyHighCut", "HighCut"))
# NAM_KEY_CUT_OFF=1: a cut's biquads run only while the knob isn't Off, each cut on its own root port, as in the donor.
# Without it they always run, at 19.9 Hz and 20.1 kHz: Key = Self then differs from stock below 100 Hz, and an envelope
# filter moves with that (measured on the unit, 2026-12-25). The donor's comparisons, node for node (verify_donor_off):
# per cut, [(op, its number, None = none)] fed by the knob, and the op that takes them and feeds the port's writer.
CUT_ON = (([(68, 20.0), (64, 20.0)], 88), ([(64, 20000.0)], 78))
CMP_NODE, JOIN_NODE = [1, 3, 1, 1, 0, 0], [1, 1, 0, 0, 0, 0]       # (a node's words after its op)
PORT_NODE = [WRITE_OP, 0, 3, 3, 3, 0, 0]


def verify_donor_off(words):
    """CUT_ON is what the stock Low and High Cut block's blob holds: knob -> comparisons -> join -> root ports 0, 1 (Low
    Cut's two biquads) and 3, 4 (High Cut's), all on while the port is 1."""
    x = mb.Blob.load(words)
    nodes, edges = gl.map_tables(x.pm)
    pm = x.pm
    slot = {r[0]: r[2] for r in (pm[pm[6] + 4 * k: pm[6] + 4 * k + 4] for k in range(pm[21]))}
    for j, (tests, join) in enumerate(CUT_ON):
        (n,) = [k for k, nd in enumerate(nodes) if nd[3] == join]
        assert nodes[n][4:] == JOIN_NODE
        src = sorted((e[3], e[0]) for e in edges if e[1] == n)
        assert [(nodes[s][3], pm[nodes[s][0]]) for _, s in src] == [(op, F(v)) for op, v in tests]
        for a, s in src:
            assert nodes[s][4:] == CMP_NODE and [slot[e[0]] for e in edges if e[1] == s] == [j + 1], "not the cut's knob"
        outs = [nodes[e[1]] for e in edges if e[0] == n]
        assert all(o[3:] == PORT_NODE and x.value(pm[o[0]]) == [0] and pm[o[0] + 2] == 0 for o in outs)
        assert sorted(pm[o[0] + 1] for o in outs) == [[0, 1], [3, 4]][j]


class Layout:
    """Member layout of a Sidechain/Key model (Hard Gate Key unless `model` says otherwise): step 1 (SC), with the
    key filters (KF), with Key Listen too (KL). `out` (KLO, Listen Output) changes no member: only the Listen code
    in Entry 2 (lx) and the system graphs. Members: the stock 0, 1, InputTap, the filters, the stock 2 .. last - 1,
    ListenWrite, the stock output. With a Front: the stock 0, the front's member 1, InputTap, the filters,
    ListenWrite, the stock 1 .. last without front.drop. plan = that list: a stock member's number, or a name.
    pairs (NAM_KEY_PAIRS, needs Key Listen): Pairs' members instead; plan = stock numbers and Steps.
    tap_paths, filter_paths: the paths of the taps, and of the filters each cut knob sets."""
    def __init__(self, kf, listen=False, out=False, model=MONO, pairs=False, off=False):
        assert kf or not listen, "Key Listen builds on the key filters (Listen = value 8)"
        assert listen or not out, "Listen Output builds on Key Listen: NAM_KEY_LISTEN_OUT=1 needs NAM_KEY_LISTEN=1"
        assert listen or not pairs, "the two-sided key builds on Key Listen: NAM_KEY_PAIRS=1 needs NAM_KEY_LISTEN=1"
        self.kf, self.listen, self.out, self.model, self.pairs = kf, listen, out, model, pairs
        self.tap = kt if pairs else it
        assert pairs or model.src_pid is None, f"{model.display} takes the two-sided key only (NAM_KEY_PAIRS=1)"
        self.lx = klo if out else kl                   # the Entry 2 part: ListenRead, or ListenOut and its control
        ns = model.n_src
        self.n_top = ns - model.hidden                 # the stock knobs a page shows; the Key's come after them, at the next slots
        self.key_slot = model.slots[self.n_top - 1] + 1
        self.listen_slot, self.listen_index = self.key_slot + 3, self.n_top + 3      # (index: the knob's place in the list, from 0)
        self.filters = tuple(fl[:3] + (self.key_slot + 1 + j,) + fl[4:] for j, fl in enumerate(FILTERS)) if kf else ()
        n, nl, t, N = len(self.filters), int(listen), model.types, len(model.io)
        fr, lw = model.front, ["lw"] * nl
        if pairs:
            head = model.pairs.head
            self.plan = [0] + head + [k for k in range(1, N) if k not in head]
        elif fr:
            self.plan = [0, "pre", "tap"] + ["filter"] * n + lw + [k for k in range(1, N) if k not in fr.drop]
        else:
            self.plan = [0, 1, "tap"] + ["filter"] * n + list(range(TAP_MEMBER, N - 1)) + lw + [N - 1]
        assert pairs or self.plan[TAP_MEMBER] == "tap"
        new = {"pre": fr and fr.src.io[1][0], "tap": it.TAP_ID, "filter": BIQUAD, "lw": kl.LW_ID, "cp": 0, "mix": SUM,
               "lmix": SUM}
        self.types = [t[k] if isinstance(k, int) else t[k.side] if getattr(k, "what", "") == "twin" else kt.IDS[k.side] if getattr(k, "what", "") == "tap" else
                      new[getattr(k, "what", k)] for k in self.plan]
        self.member_move = [self.plan.index(k) if k in self.plan else None for k in range(N)]
        self.slot_move = {k + 1: j + 1 for k, j in enumerate(self.member_move) if j not in (k, None)}   # (tree slot /
        #                                                                                   path = member + 1)
        self.dropped = {k + 1 for k, j in enumerate(self.member_move) if j is None}
        self.port = model.ports                        # Key Listen's root port: the first free one
        assert pairs or not off, "NAM_KEY_CUT_OFF=1 needs NAM_KEY_PAIRS=1"
        self.cut_ports = [model.ports + 1 + j for j in range(n)] if off else []      # then one per cut
        self.core_paths = [self.slot_move.get(k + 1, k + 1) for k, x in enumerate(t) if x == model.core]
        self.level_paths = [self.slot_move.get(k + 1, k + 1) for k, x in enumerate(t) if x == model.level]
        self.core_path, self.level_path = self.core_paths[0], self.level_paths[0]
        what = [getattr(k, "what", k) for k in self.plan]
        self.lw_member = what.index("lw") if listen else None
        self.tap_paths = [k + 1 for k, x in enumerate(what) if x == "tap"]
        if pairs:                                      # the left tap first, wherever they are
            self.tap_paths.sort(key=lambda p: self.plan[p - 1].side)
        self.twins = [(k + 1, p.side) for k, p in enumerate(self.plan) if getattr(p, "what", "") == "twin"]   # (path, its
        fp = [k + 1 for k, x in enumerate(what) if x == "filter"]                              #                stock member)
        self.filter_paths = [fp[j::2] for j in range(n)]
        self.filters = tuple((fp[j],) + fl[1:] for j, fl in enumerate(self.filters))
        self.cost = model.src_cost + COST_TAP + COST_FILT * int(kf) + kl.COST_ADD * nl + COST_PRE * bool(fr)
        if pairs:                                      # (a copy or a mix: as Front's)
            self.cost = model.src_cost + COST_TAP * 2 + COST_FILT * (len(fp) // 2) + kl.COST_ADD + \
                COST_PRE * sum(what.count(x) for x in ("cp", "mix", "lmix")) + \
                COST_FILT * sum(t[k] == BIQUAD for _, k in self.twins) // 2 + COST_PRE * sum(t[k] != BIQUAD for _, k in self.twins)
        n_new = 1 + n + nl
        self.n_par = ns + n_new
        # the hidden knobs' slots, stock -> here: past the Key's, so that the slots rise along the list as in every stock model
        late = model.slots[self.n_top:]                # (the swell delays' are 25 and 26: far enough already)
        self.knob_move = {k: k + n_new * (late[0] < self.key_slot + n_new) for k in late}


LAY = Layout(KEY_FILTERS, KEY_LISTEN, KEY_LISTEN_OUT, pairs=KEY_PAIRS, off=KEY_CUT_OFF)
MODELS = [MONO] + [STEREO] * KEY_STEREO + [NOISE] * KEY_NOISE + [NOISE_ST] * (KEY_NOISE and KEY_STEREO) + \
    [COMP] * KEY_COMP + [COMP_ST] * (KEY_COMP and KEY_STEREO) + \
    [m for m in ENVF if KEY_ENVF and (KEY_STEREO or not m.folder)] + \
    [SWELL] * KEY_SWELL + [SWELL_ST] * (KEY_SWELL and KEY_STEREO) + \
    [HORIZON] * KEY_HORIZON + [HORIZON_ST] * (KEY_HORIZON and KEY_STEREO) + \
    [ROCHESTER] * KEY_ROCHESTER + [ROCHESTER_ST] * (KEY_ROCHESTER and KEY_STEREO) + \
    [KINKY] * KEY_KINKY + [KINKY_ST] * (KEY_KINKY and KEY_STEREO) + \
    [STUDIO] * KEY_STUDIO + [STUDIO_ST] * (KEY_STUDIO and KEY_STEREO) + \
    [SQUEEZE] * KEY_SQUEEZE + [SQUEEZE_ST] * (KEY_SQUEEZE and KEY_STEREO) + \
    [BAND3] * KEY_3BAND + [BAND3_ST] * (KEY_3BAND and KEY_STEREO) + \
    [OPTO] * KEY_OPTO + [OPTO_ST] * (KEY_OPTO and KEY_STEREO) + \
    [TRANSIENT] * KEY_TRANSIENT + [TRANSIENT_ST] * (KEY_TRANSIENT and KEY_STEREO) + \
    [DUCKED] * KEY_DELAY + [DUCKED_ST] * (KEY_DELAY and KEY_STEREO) + \
    [FLANGER] * KEY_FLANGER + [FLANGER_ST] * (KEY_FLANGER and KEY_STEREO) + \
    [m for m in (ADRIATIC, ADRIATIC_ST, VINTAGE, VINTAGE_ST) if KEY_SWELL_DELAY and (KEY_STEREO or not m.folder)]     # the folders' order
for _m in MODELS:                              # NAM_KEY_NEW_IDS=1: numbers above stock's instead of a Legacy effect's (more_ids.py)
    _m.pid = more_ids.pid(_m.name, _m.pid)
    _m.display, _m.short, _m.title = map(key_words.shown, (_m.display, _m.short, _m.title))                  # NAM_KEY_SC_NAMES=1
    assert len(_m.short) <= 16 and len(_m.display) <= 25
LAYS = [LAY] + [Layout(KEY_FILTERS, KEY_LISTEN, KEY_LISTEN_OUT, m, KEY_PAIRS, KEY_CUT_OFF) for m in MODELS[1:]]
COST = LAY.cost
SLOT_MOVE = LAY.slot_move
N_STOCK_BLOBS = 863                            # Floor 3.80.0: blobs 0..862 (stage_model.N_MODELS)


# ---------------------------------------------------------------- Entry 2
def e2_payload(data):
    e = l6ia.parse(data)[E_DSP]
    return data[e['payload_off']: e['payload_off'] + e['payload_len']]


def check_stock_e2(pm, dm):
    for (lo, hi), crc in it.STOCK_CRC.items():
        got = zlib.crc32(b"".join(pm[a].to_bytes(6, 'little') for a in range(lo, hi))) & 0xffffffff
        assert got == crc, f"the code at {lo:#x}..{hi:#x} is not stock (another stage wrote it?)"
    for a, rec in it.STOCK_RECS.items():
        assert [dm.get(a + k) for k in range(8)] == rec, f"registry row {a:#x} is not stock"
    ids = [dm.get(0x200000 + 8 * k) for k in range(2256 // 8)]
    assert ids.count(it.TAP_ID) == 1 and ids.count(it.TAIL_ID) == 1


def pack48(addr, words):
    """A loader block of 48-bit instructions: the count is the true one and only the data is padded to an even number, as
    stock's two odd blocks. (patch_amp.pack_init_l48 counts the padding: KeyTap's 21 instructions became 22, and the zero
    fell on the first instruction of the next stock primitive, 0x46f, which 16 delays run. Fixed 2026-12-25.)"""
    words = [int(x) for x in words]
    raw = b"".join(x.to_bytes(6, 'little') for x in words + [0] * (len(words) & 1))
    return [5, len(words), addr, *struct.unpack('<%dI' % (len(raw) // 4), raw)]


def swapped_types(w):
    """{type: {blob index}} of the types that Entry 5's model blobs swap in for a graph member's own (a tree row's word 1):
    a primitive no graph names can still be in use, as 0x20f is by the wahs."""
    out = {}
    for k in range(1, w[2]):
        try:
            tree = mb.Blob.load(gl.blob(w, k)).tree
        except (AssertionError, IndexError):           # (stock has one that is no model: NO_ASSET)
            continue
        for t in tree:
            if t[1] != 0xffffffff:
                out.setdefault(t[1], set()).add(k)
    return out


def check_unused_types(data, listen):
    """No graph and no model blob of this file uses the types whose code or rows we take."""
    w = gl.e2_words(pa.get_entry_swapped(data, E_GL))
    b0, swaps = gl.blob(w, 0), swapped_types(w)
    assert {0x20f, 0x102} <= set(swaps) and len(swaps[0x20f]) == 20, "the wahs' filter is not where stock has it"
    ids = (it.TAP_ID, it.TAIL_ID) + ((kl.LW_ID, kl.LR_ID) if listen else ())
    assert not set(ids) & set(swaps), f"a model blob swaps in {[hex(x) for x in set(ids) & set(swaps)]}"
    assert not gl.users_of(b0, ids) and not other_graph_users(data, ids), "a graph uses a type we take"


def check_only_ours(old, new, code, rows):
    """Entry 2 before and after: nothing else than our instructions and registry rows changed."""
    (pm0, dm0), (pm1, dm1) = gl.ldr_view(gl.e2_words(old)), gl.ldr_view(gl.e2_words(new))
    mine = {r + k for r in rows for k in range(8)}
    other = [a for a in pm0.keys() | pm1.keys() if pm0.get(a) != pm1.get(a) and a not in code]
    other += [a for a in dm0.keys() | dm1.keys() if dm0.get(a) != dm1.get(a) and a not in mine]
    assert not other, f"Entry 2 changed outside our code and rows: {[hex(a) for a in sorted(other)[:6]]}"


def apply_e2(e2, lay=LAY):
    w = gl.e2_words(e2)
    pm, dm = gl.ldr_view(w)
    check_stock_e2(pm, dm)
    secs, syms, code, (na, nb) = lay.tap.assemble()
    ldr = []
    for s in secs:
        assert s.kind == "pm"
        ldr += pack48(s.addr, s.words)
    ours = dict(lay.tap.rows())
    for rec, row in ours.items():
        ldr += pa.pack_init_l32(rec, row)
    nl = 0
    if lay.listen:                                     # Key Listen: ListenWrite / ListenRead (Out) and their rows
        lb, lcode, lrows = lay.lx.e2_blocks(pm, dm, pack48, pa.pack_init_l32)
        ldr += lb
        nl = len(lcode)
        code, ours = {**code, **lcode}, {**ours, **lrows}
    w2 = gl.ldr_put(w, ldr)                            # (dead stock code and rows: in place, Entry 2 stays as long)
    new = struct.pack('<%dI' % len(w2), *w2)
    assert len(new) <= E2_MAX, f"Entry 2 {len(new):#x} > {E2_MAX:#x}"
    check_only_ours(e2, new, code, ours)
    return new, (na, nb, nl), len(e2), len(new)


def check_e2(e2, lay=LAY):
    """InputTap's code and row as built, and the simulator on this Entry 2. Returns the simulator's numbers."""
    pm, dm = gl.ldr_view(gl.e2_words(e2))
    _, _, code, _ = lay.tap.assemble()
    pad = {a for a in range(it.A_LO, it.A_HI) if a not in code} | {a for a in range(it.B_LO, it.B_HI) if a not in code}
    assert all(pm.get(a) == v for a, v in code.items()), "InputTap's code is not as built"
    rows = {it.TAIL_REC: it.STOCK_RECS[it.TAIL_REC], **lay.tap.rows()}      # (0x209's row: stock, or the right tap's)
    for rec, row in rows.items():
        assert [dm.get(rec + k) for k in range(8)] == row, f"registry row {rec:#x} is not as built"
    fails, n_max, n_self = lay.tap.simulate(pm, dm)
    assert not fails, "InputTap simulator: " + "; ".join(fails[:5]) + (f" (+{len(fails) - 5})" if len(fails) > 5 else "")
    if lay.listen:
        n_l, n_lmax = lay.lx.check_e2(pm, dm)
        return n_max, n_self, len(pad), (n_l, n_lmax)
    assert all([dm.get(a + k) for k in range(8)] == kl.STOCK_RECS[a] for a in (kl.LW_REC, kl.WAH_REC))
    return n_max, n_self, len(pad), None


# ---------------------------------------------------------------- Entry 5, Blob 0
def other_graph_users(data, ids):
    """InputTap's ids in the I/O pair graphs: Entry 7 (graphs in Entry 5's format) and Entry 6 (no such word at all)."""
    e7 = pa.get_entry_swapped(data, 7)
    w7 = gl.e2_words(e7)
    assert w7[0] == 0x28267e5e, "Entry 7 is not a graph library"
    hits = gl.users_of(gl.blob(w7, 0), ids)
    w6 = gl.e2_words(pa.get_entry_swapped(data, 6))
    hits += [("Entry 6", i) for i, x in enumerate(w6) if x in ids]
    return hits


def port_of(b0, r):
    """A member's enable, {2, list, 0} -> {2 * root port (+ 1: on while the port is 0), 0}: its first word."""
    assert r[1] == 3 and b0[r[2]] == 2 and b0[r[2] + 2] == 0 and b0[b0[r[2] + 1] + 1] == 0, "a member's enable list"
    return b0[b0[r[2] + 1]]


def check_stock_gate(b0, m=MONO):
    """The stock composite of model m as its spec says: header, member types / kinds, every member's buffers (mono:
    the self tap -> buffer 1 -> the core's key; stereo: the L + R sum -> buffer 2 -> both cores' keys)."""
    _, h = gl.header(b0, m.comp)
    assert h[:3] == [m.ports, m.n_buf, len(m.io)] and h[4] == m.delays, f"{m.src}'s header {h}"
    g = gl.table(b0, m.comp)
    assert [r[6] for r in g] == m.types and [r[4] for r in g] == m.kinds, f"{m.src}'s members"
    assert all(r[0] == r[5] == k and (r[1] == 0 or port_of(b0, r) < 2 * m.ports) for k, r in enumerate(g)), \
        "member indices / connections"
    assert [(gl.io(b0, r, 7), gl.io(b0, r, 9)) for r in g] == [(i, o) for _, _, i, o in m.io], f"{m.src}'s buffers"
    return h, g


def stereo_write_template(b0):
    """A stock stereo bus write of DSP1 (bus 2: member 23), 1 DM word; GK30 took DSP1's 201 (the same record)."""
    r = list(gl.table(b0, kl.DSP1)[23])
    assert r[6] == kl.ST_WRITE and r[4] == 0 and r[13:16] == [1, 0, 0] and r[11] == 1 and gl.init_list(b0, r) == [1, 2]
    return r


def biquad_template(b0):
    """The EQ "Low and High Cut" block's member 2: a stock biquad, buffer 1 -> 1, no init list."""
    tmpl = list(gl.table(b0, EQ)[2])
    assert tmpl[6] == BIQUAD and tmpl[13:16] == [9, 4, 0] and tmpl[11] == 0 and tmpl[4] == 0
    assert tmpl[7] == 1 and tmpl[9] == 1
    return tmpl


def add_composites(b0, lays=LAYS):
    """Blob 0 with one new composite per layout (mono first): the composite header table moved to the end once,
    with a slot per new composite, then each composite's block. -> (Blob 0, [composite ids])."""
    assert not gl.users_of(b0, (it.TAP_ID, it.TAIL_ID)), "InputTap's ids are already used in Blob 0"
    n, ctab = b0[0xf], b0[0x10]
    nb = list(b0)
    new_ctab = len(nb)
    nb += b0[ctab: ctab + 7 * n] + [0] * (7 * len(lays))
    comps = []
    for j, lay in enumerate(lays):
        hdr = add_block(b0, nb, lay)
        nb[new_ctab + 7 * (n + j): new_ctab + 7 * (n + j) + 7] = hdr
        comps.append(0x600000 + n + j)
    nb[0xf], nb[0x10] = n + len(lays), new_ctab
    return nb, comps


def add_composite(b0, lay=LAY):
    """One new composite (lay's model): add_composites with one layout. -> (Blob 0, composite id)."""
    nb, comps = add_composites(b0, [lay])
    return nb, comps[0]


def add_block(b0, nb, lay):
    """Append (to nb) the block of a new composite: the model's stock members, InputTap inserted as member 2 (and
    with the key filters, two biquads as members 3, 4; with Key Listen, ListenWrite before the output). The stock
    table and lists are copied as one relocated block (as patch_amp.clone_composite_in_blob0), the table longer,
    InputTap's init list [1, 0] after the lists. No existing composite changes. -> the composite's header."""
    if lay.pairs:
        return add_block_pairs(b0, nb, lay)
    h, g = check_stock_gate(b0, lay.model)
    fr = lay.model.front
    nf = len(lay.filters)
    nl = int(lay.listen)
    tab0, tab_end, src_end = h[3], h[3] + 20 * len(g), h[5] + 4 * h[4]
    for r in g:
        for col in (2, 8, 10, 12):
            assert tab_end <= r[col] <= src_end, "a list outside the composite's block"
    lists = list(b0[tab_end: src_end])
    # the filters take an empty init list and no enable from a stock member (mono: the self tap, member 1;
    # stereo: member 1 is the sum, whose init list holds its gains, so the first member with an empty one)
    e = next(k for k, r in enumerate(g) if k and r[1] == 0 and gl.init_list(b0, r) == [])
    dst = len(nb)
    lists_at = dst + 20 * len(lay.plan)
    rel = lambda ref: ref - tab_end + lists_at
    for r in g:
        if r[1]:                                       # an enable names its list by address: move that too
            at = r[2] - tab_end + 1
            assert tab_end <= lists[at] < src_end, "an enable list outside the composite's block"
            lists[at] = rel(lists[at])
    tap_init = lists_at + len(lists)
    extra = [1, 0]                                     # InputTap's init list
    ref = lambda words: (extra.extend(words), tap_init + len(extra) - len(words))[1]    # a new list -> its address
    out_ref, rewired, pre = rel(g[1][10]), {}, None    # member 1's output list: the key buffer
    if fr:                                             # the front: its member 1 from the gate, this model's buffers
        out_ref = ref(fr.key)
        _, gg = check_stock_gate(b0, fr.src)
        src = gg[1]
        pre = list(src)
        assert src[1] == 0 and gl.io(b0, src, 7) == lay.model.io[0][3], "the front member does not read the block's input"
        init = gl.init_list(b0, src)
        pre[8], pre[10] = ref(gl.io(b0, src, 7)), out_ref
        pre[2] = pre[12] = ref(init)
        rewired = {k: (ref(i), ref(o)) for k, (i, o) in fr.rewire.items()}
    lw = []
    if nl:                                             # ListenWrite (GK30's member): key buffer 1 -> bus 11, one DM
        tmpl = stereo_write_template(b0)               # word, enabled by root port 0 ({2 * port, 0}, as GK3's Peek)
        lw_init = ref([1, kl.LBUS])
        en = ref([2, ref([2 * lay.port, 0]), 0])
        r = list(tmpl)
        r[6] = kl.LW_ID
        r[1], r[2] = 3, en
        r[7], r[8] = 1, out_ref                        # in: the key buffer (member 1's out list)
        r[9], r[10] = 0, out_ref
        r[12] = lw_init
        lw = [r]
    end = tap_init + len(extra)
    tap = [TAP_MEMBER, 0, end, 0, 0, TAP_MEMBER, it.TAP_ID, 0, out_ref, 1, out_ref, 1, tap_init,
           it.DM_WORDS, 0, 0, 0, 0, 0, 0]              # (the link receive's shape: no inputs, one output, pid 1)
    filt = []
    if nf:                                             # GK11's biquads: buffer 1 -> 1, no enable, an empty init
        tmpl = biquad_template(b0)                     # list (the model blob sets the pids)
        for _ in lay.filters:
            r = list(tmpl)
            r[1], r[2] = 0, rel(g[e][2])
            r[8], r[10] = out_ref, out_ref
            r[12] = rel(g[e][12])
            filt.append(r)
    members, new = [], {"pre": [pre], "tap": [tap], "filter": filt, "lw": lw}
    for p in lay.plan:
        if isinstance(p, int):                         # a stock member: its lists moved with the block
            r = list(g[p])
            for col in (2, 8, 10, 12):
                r[col] = rel(r[col])
            if p in rewired:
                r[8], r[10] = rewired[p]
        else:
            r = new[p].pop(0)
        k = len(members)
        r[0] = r[5] = k
        members.append(r)
    nb += [x for r in members for x in r] + lists + extra
    assert len(nb) == end
    return [h[0] + nl, h[1], len(members), dst, h[4], end, h[6]]


def step_member(b0, lay, s):
    """A Step's record from its stock template, without its lists: (record, init list, the root port that turns it on, None = it always
    runs)."""
    if s.what == "cp":                                 # Hard Gate Mono's self copy
        return list(gl.table(b0, MONO.comp)[1]), [], None
    if s.what in ("mix", "lmix"):                      # Hard Gate Stereo's L + R sum: its init list holds the gains
        r = list(gl.table(b0, STEREO.comp)[1])
        assert r[6] == SUM and gl.init_list(b0, r) == [1, F(-6.0), 2, F(-6.0)]
        return r, [1, F(s.gain), 2, F(s.gain)], lay.port if s.what == "lmix" else None
    if s.what == "tap":                                # (the link receive's shape: no inputs, one output, pid 1)
        return [0, 0, 0, 0, 0, 0, kt.IDS[s.side], 0, 0, 1, 0, 1, 0, kt.DM_WORDS] + [0] * 6, [1, 0], None
    if s.what == "filter":
        return biquad_template(b0), [], lay.cut_ports[s.side] if lay.cut_ports else None
    if s.what == "twin":
        r = list(gl.table(b0, lay.model.comp)[s.side])
        assert r[1] == r[4] == r[19] == 0 and r[6] in TWIN_TYPES and r[7] == r[9] == 1, "a twin is a copy of a plain stock filter or gain"
        return r, gl.init_list(b0, r), None
    assert s.what == "lw"
    r = stereo_write_template(b0)
    r[6] = kl.LW_ID
    return r, [1, kl.LBUS], lay.port


def delay_records(b, h, g):
    """A composite's delay-line records (header words 4, 5) as one list, checked: numbered 1.., each named by members only
    through word 19."""
    out = b[h[5]: h[5] + 4 * h[4]]
    assert [r for r in out[0::4]] == list(range(1, h[4] + 1)) and not any(out[2::4]), f"delay records {out}"
    assert {r[19] for r in g} - {0} == set(range(1, h[4] + 1)), "a delay record no member names, or the other way round"
    return out


def add_block_pairs(b0, nb, lay):
    """add_block for Pairs: the stock block's lists copied as one relocated block, the new table before them, the new
    members' lists after them, then the stock delay-line records (they hold no address, and a member names one by
    its number). Every member gets its own in, out and init list; a rewired one new in and out lists."""
    m = lay.model
    h, g = check_stock_gate(b0, m)
    tab_end, src_end = h[3] + 20 * len(g), h[5]
    assert all(tab_end <= r[col] <= src_end for r in g for col in (2, 8, 10, 12)), "a list outside the composite's block"
    delays = delay_records(b0, h, g)
    dst = len(nb)
    words, at0 = list(b0[tab_end: src_end]), dst + 20 * len(lay.plan)
    for r in g:
        if r[1]:                                       # an enable names its list by address: move that too
            words[r[2] - tab_end + 1] += at0 - tab_end

    def ref(new):
        words.extend(new)
        return at0 + len(words) - len(new)
    members = []
    for k, p in enumerate(lay.plan):
        if isinstance(p, int):
            r = list(g[p])
            for col in (2, 8, 10, 12):
                r[col] += at0 - tab_end
            if p in m.pairs.rewire:
                r[8], r[10] = (ref(x) for x in m.pairs.rewire[p])
        else:
            r, init, port = step_member(b0, lay, p)
            r[7], r[8], r[9], r[10] = len(p.ins), ref(p.ins), len(p.outs), ref(p.outs)
            r[11], r[12] = len(init) // 2, ref(init)
            r[1], r[2] = (3, ref([2, ref([2 * port, 0]), 0])) if port is not None else (0, ref([]))
        r[0] = r[5] = k
        members.append(r)
    nb += [x for r in members for x in r] + words + delays
    return [h[0] + 1 + len(lay.cut_ports), m.pairs.n_buf, len(members), dst, h[4], len(nb) - len(delays), h[6]]


def walk(b0, comp, key=None, ports=()):
    """What a composite computes, as text: each member in order on its buffers. A member with an enable runs when its
    root port says so (ports: the ones that are 1). key: the taps' signal, or {"L": left tap's, "R": right tap's}
    (None = Self: the buffers stay). Two equal signals mix to that signal. -> ([outputs], what ListenWrite reads); a
    member that only reads (Horizon Gate's: the end of a level meter's chain; a delay line's write) adds what it reads to the
    outputs. A delay line's read is the line's name: what goes into it is its write's text."""
    key = key if isinstance(key, dict) else {"L": key, "R": key}
    buf, out, ends, heard = {}, None, [], None
    names = {ABS: "abs", MAX: "max", BIQUAD: "eq", SUM: "mix", COMP_CORE: "comp", LEVEL: "level"}
    side = {i: s for s, i in kt.IDS.items()}
    for r in gl.table(b0, comp):
        i, o = gl.io(b0, r, 7), gl.io(b0, r, 9)
        if r[1]:
            word = port_of(b0, r)
            if (word >> 1 in ports) == bool(word & 1):
                continue
        if r[4] == 4:
            buf.update(zip(o, "LR"))
        elif r[4] == 8:
            out = [buf[k] for k in i]
        elif r[4] == CLEAR:
            assert not i and not r[6]
            buf[o[0]] = "0"
        elif not o and r[6] == SINK:
            ends.append(buf[i[0]])
        elif r[6] in side:
            buf[o[0]] = key[side[r[6]]] or buf[o[0]]
        elif r[6] == kl.LW_ID:
            heard = buf[i[0]]
        elif not o:                                    # a level reading, a delay line's write
            ends.append(f"{hex(r[6])}{'#%d' % r[19] if r[19] else ''}({buf[i[0]]})")
        elif not i:                                    # a constant, a delay line's read
            buf[o[0]] = f"{hex(r[6])}{'#%d' % r[19] if r[19] else ''}()"
        else:
            a = [buf[k] for k in i]
            same = r[6] == SUM and len(set(a)) == 1
            assert r[6] or len(a) == 1
            buf[o[0]] = f"{names.get(r[6], hex(r[6]))}({','.join(a)})" if r[6] and not same else a[0]
    return out + ends, heard


def verify_pairs(b0, nb, comp, lay):
    """A Pairs composite: the stock members in order, unchanged but for their place and the rewired buffers; each new
    member its template on its Step's buffers; and with Key = Self the outputs are the stock block's, computed the
    same way (key filters aside), whatever the root ports say. NAM_KEY_CUT_OFF: with both cuts Off, exactly stock's."""
    m, pr = lay.model, lay.model.pairs
    old, new = gl.table(b0, m.comp), gl.table(nb, comp)
    ho, hn = gl.header(b0, m.comp)[1], gl.header(nb, comp)[1]
    assert [r[6] for r in new] == lay.types and all(r[0] == r[5] == k for k, r in enumerate(new))
    n_port = ho[0] + 1 + len(lay.cut_ports)
    assert hn[:3] == [n_port, pr.n_buf, len(new)] and lay.port == ho[0] and hn[4] == ho[4] == m.delays and \
        hn[6] == ho[6], hn
    assert delay_records(nb, hn, new) == delay_records(b0, ho, old), "the delay-line records"
    assert [p for p in lay.plan if isinstance(p, int) and p] == sorted(range(1, len(old))) and not lay.dropped, \
        "a stock member is missing or out of order"
    bufs = [x for r in new for k in (7, 9) for x in gl.io(nb, r, k)]
    for r in new:                                      # (a member finds its further buffers after its first one)
        for x in (gl.io(nb, r, 7), gl.io(nb, r, 9)):
            assert x == list(range(x[0], x[0] + len(x))) if x else True, f"member {r[0]}: buffers {x} not neighbours"
    assert max(bufs) + 1 == pr.n_buf >= m.n_buf, "the buffer count is not the highest buffer used + 1"
    add = [0, 0, 0]
    lists = (0, 1, 2, 5, 7, 8, 9, 10, 11, 12)          # (what the checks below compare)
    for p, r in zip(lay.plan, new):
        io = (gl.io(nb, r, 7), gl.io(nb, r, 9))
        if isinstance(p, int):
            a = old[p]
            init, want = gl.init_list(b0, a), pr.rewire.get(p) or (gl.io(b0, a, 7), gl.io(b0, a, 9))
            assert r[1] == a[1] and (not a[1] or port_of(nb, r) == port_of(b0, a)), f"member {p}'s enable"
        else:
            a, init, port = step_member(b0, lay, p)
            want = (p.ins, p.outs)
            add = [x + y for x, y in zip(add, a[13:16])]
            assert r[1] == (0 if port is None else 3) and (port is None or port_of(nb, r) == 2 * port), f"{p.what}'s enable"
        assert io == tuple(want) and gl.init_list(nb, r) == init, f"member {p}: buffers {io}, init list"
        assert [r[c] for c in range(20) if c not in lists] == [a[c] for c in range(20) if c not in lists], f"member {p}"
    assert sums(nb, comp) == [a + b for a, b in zip(sums(b0, m.comp), add)]
    for n in range(1 << n_port):
        ports = {k for k in range(n_port) if n >> k & 1}
        a, b = walk(b0, m.comp, ports=ports)[0], walk(nb, comp, ports=ports)[0]
        flat = [strip_eq(x) for x in b]
        assert flat == [strip_eq(x) for x in a], f"ports {ports}: Self gives {b}, stock {a}"
        assert not lay.cut_ports or ports & set(lay.cut_ports) or b == a, f"both cuts Off: Self gives {b}, stock {a}"


def strip_eq(s):
    """walk()'s text without its filters: eq(x) -> x."""
    while "eq(" in s:
        i = s.index("eq(")
        depth, j = 1, i + 3
        while depth:
            depth += {"(": 1, ")": -1}.get(s[j], 0)
            j += 1
        s = s[:i] + s[i + 3: j - 1] + s[j:]
    return s


def verify_composites(b0, nb, comps, cap, lays=LAYS):
    err = pa.sharc_blob0_check(nb, max_words=cap)
    assert err is None, f"the SHARC would refuse this Blob 0: {err}"
    assert nb[:len(b0)][:0xf] == b0[:0xf] and nb[0x11:len(b0)] == b0[0x11:], "Blob 0 changed before its end"
    n = b0[0xf]
    assert [gl.header(nb, 0x600000 + c)[1] for c in range(n)] == [gl.header(b0, 0x600000 + c)[1] for c in range(n)], \
        "an existing composite header changed"
    assert nb[0xf] == n + len(lays) and comps == [0x600000 + n + j for j in range(len(lays))]
    for comp, lay in zip(comps, lays):
        (verify_pairs if lay.pairs else verify_one)(b0, nb, comp, lay)
    assert gl.users_of(nb, (it.TAP_ID, it.TAIL_ID)) == [(c, p - 1) for c, x in zip(comps, lays) for p in sorted(x.tap_paths)]


def verify_composite(b0, nb, comp, cap, lay=LAY):
    verify_composites(b0, nb, [comp], cap, [lay])


def verify_one(b0, nb, comp, lay):
    m = lay.model
    old, new = gl.table(b0, m.comp), gl.table(nb, comp)
    nf, nl = len(lay.filters), int(lay.listen)
    key, fr = m.key, m.front
    assert key == (gl.io(nb, new[1], 9) if fr else gl.io(b0, old[1], 9))
    assert [r[6] for r in new] == lay.types
    assert all(r[0] == r[5] == k for k, r in enumerate(new))
    hn, ho = gl.header(nb, comp)[1], gl.header(b0, m.comp)[1]
    assert hn[0] == ho[0] + nl and hn[1] == ho[1] and hn[2] == len(new), f"header {hn}"
    assert [k for k, j in enumerate(lay.member_move) if j is None] == list(fr.drop if fr else ())
    for k, j in enumerate(lay.member_move):
        if j is None:
            continue
        a, b = old[k], new[j]
        assert [a[c] for c in range(20) if c not in (0, 2, 5, 8, 10, 12)] == \
            [b[c] for c in range(20) if c not in (0, 2, 5, 8, 10, 12)], f"member {k} changed"
        assert (gl.io(nb, b, 7), gl.io(nb, b, 9)) == \
            ((fr.rewire if fr else {}).get(k) or (gl.io(b0, a, 7), gl.io(b0, a, 9))), f"member {k}'s buffers"
        if a[1]:
            assert port_of(b0, a) == port_of(nb, b), f"member {k}'s enable"
        assert gl.init_list(b0, a) == gl.init_list(nb, b), f"member {k}'s init list"
    t = new[TAP_MEMBER]
    assert t[4] == 0 and t[1] == 0 and gl.io(nb, t, 7) == [] and gl.io(nb, t, 9) == key
    assert gl.init_list(nb, t) == [1, 0] and t[13:] == [it.DM_WORDS, 0, 0, 0, 0, 0, 0]
    extra = [it.DM_WORDS, 0, 0]
    if fr:                                             # the front's member 1 is the gate's, on this model's buffers
        a, b = gl.table(b0, fr.src.comp)[1], new[1]
        cols = [c for c in range(20) if c not in (0, 2, 5, 8, 10, 12)]
        assert [a[c] for c in cols] == [b[c] for c in cols] and gl.init_list(b0, a) == gl.init_list(nb, b)
        assert gl.io(nb, b, 7) == m.io[0][3]
        extra = [extra[i] + b[13 + i] - sum(old[k][13 + i] for k in fr.drop) for i in range(3)]
        rd = [k for k in range(1, len(old)) if k not in fr.drop and k in fr.rewire]
        assert rd and rd[0] == next(k for k in range(1, len(old)) if k not in fr.drop) and fr.rewire[rd[0]][0] == key, \
            "the first stock member kept does not read the key buffer"
    if nl:                                             # ListenWrite: key in, nothing out, bus 11, root port 0
        r, tw = new[lay.lw_member], stereo_write_template(b0)
        assert r[6] == kl.LW_ID and gl.io(nb, r, 7) == key and gl.io(nb, r, 9) == [] and gl.init_list(nb, r) == [1, kl.LBUS]
        assert port_of(nb, r) == 2 * lay.port and not any(x[1] and port_of(nb, x) >> 1 == lay.port for x in new if x is not r)
        assert r[3:5] == tw[3:5] and r[11] == tw[11] and r[13:] == tw[13:] == [1, 0, 0, 0, 0, 0, 0]
        assert lay.lw_member == (TAP_MEMBER + 1 + nf if fr else len(new) - 2) and new[-1][4] == 8, \
            "ListenWrite is not right before the output (with a front: right after the key filters)"
        extra = [extra[0] + 1] + extra[1:]
    if nf:
        tmpl = biquad_template(b0)
        for j in range(nf):
            r = new[TAP_MEMBER + 1 + j]
            assert r[1] == 0 and r[4] == 0 and r[6:8] == tmpl[6:8] and r[9] == tmpl[9] and r[11] == 0
            assert r[13:] == tmpl[13:] and gl.init_list(nb, r) == []
            assert gl.io(nb, r, 7) == gl.io(nb, r, 9) == key, "a key filter is not key buffer -> key buffer"
        extra = [extra[i] + nf * tmpl[13 + i] for i in range(3)]
    for k, x in enumerate(m.types):                    # every core still takes [audio, the key or its copy]
        if x == m.core:
            assert gl.io(nb, new[lay.member_move[k]], 7) == m.io[k][2], "a core's inputs changed"
    assert sums(nb, comp) == [a + b for a, b in zip(sums(b0, m.comp), extra)]


# ---------------------------------------------------------------- Entry 5, the model blob
def added_paths(lay):
    """The new members the model blob names: the taps, the filters, the twins."""
    return lay.tap_paths + [p for ps in zip(*lay.filter_paths) for p in ps] + [p for p, _ in lay.twins]


def key_blob(words, comp, lay=LAY):
    """The stock model's blob (Hard Gate Mono's, or Stereo's) on the new composite, with InputTap's entries and the
    Key input (and with the key filters: their tree / sub-list entries, init records and two float inputs writing
    their pid 2; with Key Listen, an int input writing root port 0). Pairs: the Key input writes both taps, and a cut
    knob every filter of its kind, as a stock stereo block's knob writes both cores."""
    SLOT_MOVE, m = lay.slot_move, lay.model
    x = mb.Blob.load(words)
    assert x.tree[0][:2] == [0, m.comp] and x.tree[0][3] == len(x.tree) - 1
    assert sorted(t[0] for t in x.tree[1:]) == m.tree and all(t[3] == 0 for t in x.tree[1:])
    assert {t[0]: t[1] for t in x.tree[1:] if t[1] != 0xffffffff} == m.swaps, "the types this model's blob swaps in"
    assert not lay.dropped & set(m.tree), "the blob names a member the new composite leaves out"
    x.tree[0][1] = comp
    for t in x.tree[1:]:
        t[0] = SLOT_MOVE.get(t[0], t[0])               # (paths before InputTap stay: the stereo sum, path 2)
    added = added_paths(lay)
    assert not {k + 1 for _, k in lay.twins} & set(m.swaps), "a twin of a member whose type the blob swaps"
    x.tree += [[p, 0xffffffff, 0, 0] for p in added]
    x.tree[0][3] = len(x.tree) - 1

    def remap(ref):
        v = x.value(ref)
        assert len(v) == 1 and v[0] not in lay.dropped
        return x.array([SLOT_MOVE.get(v[0], v[0])])
    pm = x.pm
    nodes, edges = gl.map_tables(pm)
    writers = [k for k, nd in enumerate(nodes) if nd[3] == WRITE_OP]
    readers = [k for k, nd in enumerate(nodes) if nd[3] == READ_OP]     # op 2: {1, path, ...}, the core's meter
    assert [x.value(pm[nodes[k][0] + 1]) for k in readers] == [[p] for p in m.meters], \
        "the op 2 node does not read the core"
    assert sorted(x.map_refs) == sorted([nodes[k][0] for k in writers] + [nodes[k][0] + 1 for k in readers]), \
        "a map ref that is neither a writer's path nor the op 2 node's"
    for k in x.map_refs:
        pm[k] = remap(pm[k])
    for r in x.pins:
        r[0] = remap(r[0])
    for s in x.sub:
        s[0] = remap(s[0])
    ords = sorted(x.value(s[1])[0] for s in x.sub)
    assert ords == list(range(1, len(x.sub) + 1)), f"sub list ordinals {ords}"
    for p in added:
        x.sub.append([x.array([p]), x.array([len(x.sub) + 1])])
    # the map: an int input on the Key slot -> a writer of InputTap's pid 1 (a member parameter, kind 1)
    assert gl.pmap_sizes(pm) == pm[12:18], "the map's sizes do not follow its tables"
    nA, nC, nD, nE = pm[18], pm[20], pm[21], pm[22]
    ct = [pm[pm[4] + 4 * k: pm[4] + 4 * k + 4] for k in range(nC)]
    dt = [pm[pm[6] + 4 * k: pm[6] + 4 * k + 4] for k in range(nD)]
    et = [pm[pm[8] + 4 * k: pm[8] + 4 * k + 4] for k in range(nE)]
    assert [r[1:3] for r in dt] == [[k, n] for k, n in enumerate(m.slots)], f"slot map is not slots {m.slots}"
    for r in dt:                                       # the hidden knobs make room for the Key's: their inputs, their defaults
        r[2] = lay.knob_move.get(r[2], r[2])
    for r in x.pins:
        if r[3] == 1 and x.value(r[0]) == [0]:
            r[1] = lay.knob_move.get(r[1], r[1])
    assert pm[23] == len(x.sub) - len(added) == len(m.tree), "map word 23 is not the gate's sub-list count"
    wtp = next(nodes[k] for k in writers if pm[nodes[k][0] + 2] == 1)

    for slot, path in m.links:                         # a link the stock map lacks: the knob -> input 0 of the member's gain node
        (src,) = [r[0] for r in dt if r[2] == slot]
        (wi,) = [i for i in writers if x.value(pm[nodes[i][0]]) == [SLOT_MOVE.get(path, path)]]
        (to,) = [r[0] for r in ct if r[1] == wi]
        assert [r[3] for r in ct if r[1] == to] == [1], "the stock map has this link"
        ct.insert(1 + max(j for j, r in enumerate(ct) if r[0] == src), [src, to, 0, 0])

    # a twin has its stock member's knobs: a writer of its own next to each of that member's, on the same source node (an
    # edge goes in after the source's last: the edges stay grouped by source, as in every stock blob)
    twin_pins = []
    for p, k in lay.twins:
        src = [SLOT_MOVE.get(k + 1, k + 1)]
        twin_pins += [[x.array([p]), r[1], x.value_array(x.value(r[2])), r[3]] for r in x.pins if x.value(r[0]) == src]
        for wi in [i for i in writers if x.value(pm[nodes[i][0]]) == src]:
            at, new = len(pm), len(nodes)
            pm.extend([x.array([p])] + pm[nodes[wi][0] + 1: nodes[wi][0] + 3])
            x.map_refs.append(at)
            x.reloc_order.append(("m", at))
            nodes.append([at, 0, new] + list(nodes[wi][3:]))
            for e in [r for r in ct if r[1] == wi]:
                ct.insert(1 + max(j for j, r in enumerate(ct) if r[0] == e[0]), [e[0], new] + e[2:])

    def knob_to(paths, pid, slot, node):
        """An input node (the words after its index) on a knob slot, and a writer of member parameter pid per path."""
        at = []
        for p in paths:
            at.append(len(pm))
            pm.extend([x.array([p]), pid, 1])          # writer data: {path, pid, a member parameter}
            x.map_refs.append(at[-1])
            x.reloc_order.append(("m", at[-1]))
        i = len(nodes)
        nodes.append([node[0], 0, i] + list(node[1:]))
        dt.append([i, len(et), slot, 0])
        et.append([i, len(et), len(et), 0])
        for a in at:
            wi = len(nodes)
            nodes.append([a, 0, wi] + list(wtp[3:]))
            ct.append([i, wi, 0, 0])
        return i

    def port_data(port):
        """A writer's data for a root port: {root, port, 0}, the port of the whole block (kind 0)."""
        at = len(pm)
        pm.extend([x.array([0]), port, 0])
        x.map_refs.append(at)
        x.reloc_order.append(("m", at))
        return at

    def off_to(i, tests, join, port):
        """The donor's way out at Off: input node i -> its comparisons -> join -> a writer of the root port."""
        data = [len(pm) + k for k in range(len(tests))]
        pm.extend(F(v) for _, v in tests)
        none = len(pm)                                 # (a node without data points at the next one's, as in the donor)
        at, k = port_data(port), len(nodes)
        for n, (op, _) in enumerate(tests):
            nodes.append([data[n], 0, k + n, op] + CMP_NODE)
        ct.extend([i, k + n, 0, 0] for n in range(len(tests)))
        j = k + len(tests)
        nodes.append([none, 0, j, join] + JOIN_NODE)
        ct.extend([k + n, j, 0, n] for n in range(len(tests)))
        nodes.append([at, 0, j + 1] + PORT_NODE)
        ct.append([j, j + 1, 0, 0])
    knob_to(lay.tap_paths, 1, lay.key_slot, [nodes[0][0], INT_INPUT_OP, 1, 2, 0, 0, 1, 0])   # (nam-lite build 3's Key input)
    if lay.filters:                                    # GK11's knob map: a float input per filter -> its pid 2
        fin = next(nd for nd in nodes if nd[3] == FLOAT_INPUT_OP)
        for j, (paths, (_, typ, hz, knob, *_)) in enumerate(zip(lay.filter_paths, lay.filters)):
            i = knob_to(paths, 2, knob, [fin[0]] + list(fin[3:]))    # (pid 2: the frequency, as the EQ's)
            if lay.cut_ports:
                off_to(i, *CUT_ON[j], lay.cut_ports[j])
    if lay.listen:                                     # GK30's Listen map: an int input on slot 9 -> root port 0
        root_ref = x.array([0])
        data = len(pm)
        pm += [root_ref, lay.port, 0]                  # writer data: {root, port 0, 0} (as GK3's Key writer)
        x.map_refs.append(data)
        x.reloc_order.append(("m", data))
        i, wi = len(nodes), len(nodes) + 1
        nodes.append([nodes[0][0], 0, i, INT_INPUT_OP, 1, 2, 0, 0, 1, 0])
        dt.append([i, len(et), lay.listen_slot, 0])
        et.append([i, len(et), len(et), 0])
        nodes.append([data, 0, wi, WRITE_OP, 0, 3, 3, 3, 0, 0])
        ct.append([i, wi, 0, 0])
    pm[0] = len(pm)
    pm += [w for nd in nodes for w in nd]
    pm[4] = len(pm)
    pm += [w for r in ct for w in r]
    dt.sort(key=lambda r: r[2])                        # (rows by slot, each with its place: as in all stock blobs)
    for k, r in enumerate(dt):
        r[1] = k
    pm[6] = len(pm)
    pm += [w for r in dt for w in r]
    pm[8] = len(pm)
    pm += [w for r in et for w in r]
    pm[18], pm[20], pm[21], pm[22] = len(nodes), len(ct), len(dt), len(et)
    gl.member_table(pm, len(x.sub))
    pm[12:18] = gl.pmap_sizes(pm)
    root = x.array([0])
    pins = [[root, lay.key_slot, x.value_array([0]), 1]]
    pins += [[x.array([p]), 1, x.value_array([0]), 1] for p in lay.tap_paths]
    for paths, (_, typ, hz, knob, *_) in zip(lay.filter_paths, lay.filters):     # (Key = Self, the taps' pid 1 = 0) the
        for p in map(lambda q: x.array([q]), paths):                             # filters' pids, Off
            pins += [[p, 1, x.value_array([typ]), 1], [p, 2, x.value_array([F(hz)]), 1],
                     [p, 3, x.value_array([0]), 1], [p, 4, x.value_array([F(Q)]), 1]]
    for path, typ, hz, knob, *_ in lay.filters:        # the knobs' root defaults
        pins.append([root, knob, x.value_array([F(hz)]), 1])
    if lay.listen:                                     # Key Listen = Off, root port 0 = 0 (GK30's defaults)
        pins += [[root, lay.listen_slot, x.value_array([0]), 1], [root, lay.port, x.value_array([0]), 2]]
    pins += [[root, port, x.value_array([0]), 2] for port in lay.cut_ports]      # (the cuts start at Off)
    pins += twin_pins
    for r in pins:
        x.reloc_order.append(("p", len(x.pins)))
        x.pins.append(r)
    return x.dump()


def writers_of(x):
    """[(path, pid, kind, [source node ops], [source slots])] of every writer node."""
    nodes, edges = gl.map_tables(x.pm)
    dts = [x.pm[x.pm[6] + 4 * k: x.pm[6] + 4 * k + 4] for k in range(x.pm[21])]
    out = []
    for k, nd in enumerate(nodes):
        if nd[3] == WRITE_OP:
            src = [f for f, t, _, _ in edges if t == k]
            out.append((x.value(x.pm[nd[0]]), x.pm[nd[0] + 1], x.pm[nd[0] + 2], [nodes[s][3] for s in src],
                        [r[2] for r in dts if r[0] in src]))
    return out


def added_writers(lay, stock=()):
    """The writers key_blob adds, as writers_of gives them: the twins' (as their stock members' in the stock model's writers,
    stock), the Key's (one per tap), the cuts', Key Listen's."""
    out = [([p],) + w[1:] for p, k in lay.twins for w in stock if w[0] == [k + 1]]
    out += [([p], 1, 1, [INT_INPUT_OP], [lay.key_slot]) for p in lay.tap_paths]
    for j, (ps, fl) in enumerate(zip(lay.filter_paths, lay.filters)):
        out += [([p], 2, 1, [FLOAT_INPUT_OP], [fl[3]]) for p in ps]
        if lay.cut_ports:
            out.append(([0], lay.cut_ports[j], 0, [CUT_ON[j][1]], []))
    return out + [([0], lay.port, 0, [INT_INPUT_OP], [lay.listen_slot])] * int(lay.listen)


def verify_cut_off(x, lay):
    """Each cut's port hangs on its own knob through the donor's nodes, and the map's edges stay grouped by their source,
    in order, as in all 862 stock blobs."""
    pm = x.pm
    nodes, edges = gl.map_tables(pm)
    slot = {r[0]: r[2] for r in (pm[pm[6] + 4 * k: pm[6] + 4 * k + 4] for k in range(pm[21]))}
    assert [e[0] for e in edges] == sorted(e[0] for e in edges) and [n[2] for n in nodes] == list(range(len(nodes)))
    for port, (tests, join), fl in zip(lay.cut_ports, CUT_ON, lay.filters):
        (w,) = [k for k, nd in enumerate(nodes) if nd[3] == WRITE_OP and pm[nd[0] + 1: nd[0] + 3] == [port, 0]
                and x.value(pm[nd[0]]) == [0]]
        (jn,) = [e[0] for e in edges if e[1] == w]
        src = sorted((e[3], e[0]) for e in edges if e[1] == jn)
        assert nodes[w][3:] == PORT_NODE and nodes[jn][3:] == [join] + JOIN_NODE and [a for a, _ in src] == list(range(len(tests)))
        assert [(nodes[s][3:], pm[nodes[s][0]]) for _, s in src] == [([op] + CMP_NODE, F(v)) for op, v in tests]
        assert all([slot.get(e[0]) for e in edges if e[1] == s] == [fl[3]] for _, s in src), "not the cut's knob"


def slots_of(lay):
    """The knobs' slots in the order of the list: the stock ones a page shows, the Key's, the hidden stock ones."""
    m = lay.model
    out = m.slots[:lay.n_top] + [lay.key_slot + k for k in range(lay.n_par - m.n_src)] + [lay.knob_move[k] for k in m.slots[lay.n_top:]]
    assert out == sorted(set(out))
    return out


def verify_links(old, new, lay):
    """Between the stock map's nodes: the stock links in their order, and Model.links, each from its knob to a node of the same op
    as on the other side, nothing else."""
    (no, eo), (nn, en) = gl.map_tables(old.pm), gl.map_tables(new.pm)
    assert [n[2:] for n in nn[:len(no)]] == [n[2:] for n in no], "a stock node changed"
    got = [e for e in en if e[0] < len(no) and e[1] < len(no)]
    more = [e for e in got if e not in eo]
    assert [e for e in got if e in eo] == eo and len(more) == len(lay.model.links), "the stock links"
    slot = {r[0]: r[2] for r in (old.pm[old.pm[6] + 4 * k: old.pm[6] + 4 * k + 4] for k in range(old.pm[21]))}
    ends = [(slot[a], old.value(old.pm[no[w][0]])[0]) for a, b, i, j in more for e, w in [q[:2] for q in eo if q[0] == b] if (i, j) == (0, 0)]
    assert sorted(ends) == sorted(lay.model.links), f"links {ends}"
    for a, b, _, _ in more:                            # (the knob's other link goes to the same kind of node, at the same input)
        assert [(no[e[1]][3:], e[2:]) for e in eo if e[0] == a] == [(no[b][3:], [0, 0])], "not as on the other side"


def verify_key_blob(old_words, new_words, nb0, comp, lay=LAY):
    SLOT_MOVE, m = lay.slot_move, lay.model
    added = added_paths(lay)
    old, new = mb.Blob.load(old_words), mb.Blob.load(new_words)
    assert new.dump() == new_words, "the new blob does not round-trip"
    assert not mb.stock_rules(new), f"the blob breaks the stock array rules: {mb.stock_rules(new)}"
    types = [r[6] for r in gl.table(nb0, comp)]
    assert types == lay.types
    assert new.tree[0][1] == comp and sorted(t[0] for t in new.tree[1:]) == \
        sorted([SLOT_MOVE.get(p, p) for p in m.tree] + added)
    assert {t[0]: t[1] for t in new.tree[1:] if t[1] != 0xffffffff} == {SLOT_MOVE.get(p, p): y for p, y in m.swaps.items()}
    wo, wn = writers_of(old), writers_of(new)
    nl = int(lay.listen)
    knob = lambda sl: [lay.knob_move.get(k, k) for k in sl]
    wo = [w[:4] + (knob(w[4]),) for w in wo]           # (the hidden knobs at their new slots)
    for (po, pid, kd, so, sl), (pn, qid, kn, sn, sm) in zip(wo, wn):
        assert (pid, kd, so, sl) == (qid, kn, sn, sm) and pn == [SLOT_MOVE.get(po[0], po[0])]
        if po != [0]:
            assert types[pn[0] - 1] == m.types[po[0] - 1], f"writer {po} -> {pn} now hits another type"
    assert wn[len(wo):] == added_writers(lay, wo), wn[len(wo):]
    src = [e[0] for e in gl.map_tables(new.pm)[1]]
    assert src == sorted(src), "the map's edges are not grouped by their source"
    verify_links(old, new, lay)
    for p, k in lay.twins:                             # a twin and its stock member: the same type
        assert types[p - 1] == m.types[k] and types[p - 1] in TWIN_TYPES
    assert [types[p - 1] for p in lay.tap_paths] == [it.TAP_ID, it.TAIL_ID][:len(lay.tap_paths)]
    assert all(types[p - 1] == BIQUAD for ps in lay.filter_paths for p in ps)
    if nl:
        assert not any(p == [0] and pid == lay.port and kd == 0 for p, pid, kd, _, _ in wo), "Key Listen's port is taken"
    if lay.cut_ports:
        assert not any(p == [0] and pid in lay.cut_ports and kd == 0 for p, pid, kd, _, _ in wo), "a cut's port is taken"
        verify_cut_off(new, lay)
    v = new.value
    pins_o = [(old.value(r[0]), lay.knob_move.get(r[1], r[1]) if r[3] == 1 and old.value(r[0]) == [0] else r[1], old.value(r[2]), r[3])
              for r in old.pins]
    pins_n = [(v(r[0]), r[1], v(r[2]), r[3]) for r in new.pins]
    assert pins_n[:len(pins_o)] == [([SLOT_MOVE.get(p[0], p[0])], pid, val, k) for p, pid, val, k in pins_o]
    want = [([0], lay.key_slot, [0], 1)] + [([p], 1, [0], 1) for p in lay.tap_paths]
    for paths, (_, typ, hz, knob, *_) in zip(lay.filter_paths, lay.filters):
        for p in paths:
            want += [([p], 1, [typ], 1), ([p], 2, [F(hz)], 1), ([p], 3, [0], 1), ([p], 4, [F(Q)], 1)]
    want += [([0], knob, [F(hz)], 1) for path, typ, hz, knob, *_ in lay.filters]
    if nl:
        want += [([0], lay.listen_slot, [0], 1), ([0], lay.port, [0], 2)]
    want += [([0], port, [0], 2) for port in lay.cut_ports]
    want += [([p],) + r[1:] for p, k in lay.twins for r in pins_o if r[0] == [k + 1]]
    assert pins_n[len(pins_o):] == want
    ns0 = len(old.sub)
    assert [(v(a), v(b)) for a, b in new.sub] == \
        [([SLOT_MOVE.get(old.value(a)[0], old.value(a)[0])], old.value(b)) for a, b in old.sub] + \
        [([p], [ns0 + 1 + j]) for j, p in enumerate(added)]
    rd = [(v(new.pm[nd[0] + 1])) for nd in gl.map_tables(new.pm)[0] if nd[3] == READ_OP]
    assert rd == [[SLOT_MOVE.get(p, p)] for p in m.meters], "the op 2 node (gain-reduction meter) does not read the core"
    pm = new.pm
    D = [pm[pm[6] + 4 * k: pm[6] + 4 * k + 4] for k in range(pm[21])]
    assert [r[1:] for r in D] == [[k, n, 0] for k, n in enumerate(slots_of(lay))], "slot map"
    E = [pm[pm[8] + 4 * k: pm[8] + 4 * k + 4] for k in range(pm[22])]
    assert E == [[r[0], k, k, 0] for k, r in enumerate(E)] and sorted(r[0] for r in E) == sorted(r[0] for r in D), "state map"
    ns = len(new.sub)
    assert pm[23] == ns == len(m.tree) + len(added) and pm[10] == pm[8] + 4 * pm[22] and len(pm) == pm[10] + 8 * ns \
        and not any(pm[pm[10]:]), "the member table is not an empty table of 8 x word 23 after the E table"


def append_blob(w, words):
    """Entry 5 words with one more blob at the end. The directory already sits at the tail (stage_model's
    add_model_entry4 moved it there with Blob 0 and the NAM blobs after it): the tail is rebuilt as that does."""
    nblobs, dir_off = w[2], w[3]
    pairs = gl.directory(w)
    assert dir_off > 6 and pairs[0][1] == dir_off + 2 * nblobs, "the directory is not at the tail (run stage_model first)"
    assert all(off + ln <= dir_off for ln, off in pairs[1:N_STOCK_BLOBS]), "a stock blob after the directory"
    tail = [list(w[off: off + ln]) for ln, off in pairs[N_STOCK_BLOBS:]] + [list(words)]
    out = list(w[:dir_off])
    cur = dir_off + 2 * (nblobs + 1)
    new_pairs = [(pairs[0][0], cur)]
    cur += pairs[0][0]
    new_pairs += pairs[1:N_STOCK_BLOBS]
    for b in tail:
        new_pairs.append((len(b), cur))
        cur += len(b)
    for ln, off in new_pairs:
        out += [ln, off]
    out += list(w[pairs[0][1]: pairs[0][1] + pairs[0][0]])
    for b in tail:
        out += b
    out[2], out[3], out[4], out[5] = nblobs + 1, dir_off, new_pairs[0][1], len(out)
    assert len(out) == cur
    return out, nblobs


def apply_e5(data, e5, src_blobs, lays=LAYS):
    """Blob 0 with the new composites, a new model blob per layout (in layout order). src_blobs: the stock models'
    blob indexes. -> (Entry 5, [composite], [blob index], (Blob 0 words before, after))."""
    from stage_model import BLOB0_CAP
    w = gl.e2_words(e5)
    b0 = gl.blob(w, 0)
    check_unused_types(data, lays[0].listen)
    if any(lay.cut_ports for lay in lays):
        db = pa.parse_entry3_full(pa.get_entry_swapped(data, 4))
        verify_donor_off(gl.blob(w, pa.find_model(db, EQ_DONOR)['blob_index']))
    assert len({lay.listen for lay in lays}) == 1 and len({lay.model.name for lay in lays}) == len(lays)
    nb0, comps = add_composites(b0, lays)
    verify_composites(b0, nb0, comps, BLOB0_CAP, lays)
    out = gl.replace_blob(w, 0, nb0)
    ks = []
    for comp, lay, src_blob in zip(comps, lays, src_blobs):
        old = gl.blob(w, src_blob)
        assert old[old[2] + 1] == lay.model.comp, f"blob {src_blob} is not {lay.model.src}'s"
        kb = key_blob(old, comp, lay)
        verify_key_blob(old, kb, nb0, comp, lay)
        out, k = append_blob(out, kb)
        ks.append((k, kb))
    for j, (ln, off) in enumerate(gl.directory(w)):
        if j:
            assert gl.blob(out, j) == w[off: off + ln], f"blob {j} changed"
    assert gl.blob(out, 0) == nb0 and len(gl.directory(out)) == len(gl.directory(w)) + len(lays)
    assert all(gl.blob(out, k) == kb for k, kb in ks)
    return struct.pack('<%dI' % len(out), *out), comps, [k for k, _ in ks], (len(b0), len(nb0))


# ---------------------------------------------------------------- Entry 4 (the model database)
def add_model_with_room(room):
    """stage_model's Floor copy of patch_amp.add_model_entry3, with `room` bytes free after the strings, before the
    model table: Key Listen Output adds two strings there later. The table sits on a 512-byte edge, so a build whose
    strings had that room already comes out the same."""
    import inspect
    from stage_model import N_MODELS
    src = inspect.getsource(pa.add_model_entry3).replace("864", str(N_MODELS))
    a = "_align(new_str_off + len(section), 0x200)"
    assert src.count(a) == 1
    ns = {}
    exec(compile(src.replace(a, f"_align(new_str_off + len(section) + {room}, 0x200)"), "<add_model_entry3 + room>", "exec"),
         pa.__dict__, ns)
    return ns["add_model_entry3"]


SLOT_META = ("coupledIndex", "toggleSelectIndex")     # what a knob says about another one by its slot (tempo sync; a string)
SHOWN_META = "displayParamCount"                      # the model's number of shown knobs, where it has hidden ones (a string)


def moved_meta(lay, meta):
    """[(name, type, value)] of a stock knob, with the slots it names as they are here (Layout.knob_move)."""
    return [(a, t, str(lay.knob_move.get(int(v), int(v))) if a in SLOT_META and lay.knob_move else v) for a, t, v in meta]


def cut_meta(lay, j, meta):
    """The donor's description of cut j, with the model's own labels if it has some (a block with cuts of its own)."""
    if not lay.model.cuts:
        return meta
    name, short = lay.model.cuts[j]
    return [(a, t, v) for a, t, v in meta if a not in ("displayName", "displayNameShort")] + [
        ("displayName", 7, name), ("displayNameShort", 7, short)]


def model_meta(lay, meta):
    """[(name, type, value)] of the stock model -> ours: its display name, and its number of shown knobs with the Key's."""
    m = lay.model
    shown = [v for a, _, v in meta if a == SHOWN_META]
    assert shown == [str(lay.n_top)] * bool(m.hidden), f"{m.src} shows {shown} knobs"
    return [(a, t, m.display if a == "displayName" else str(lay.n_par - m.hidden) if a == SHOWN_META else v) for a, t, v in meta]


def apply_e4(e4, blob_index, lay=LAY):
    add_model_entry3 = add_model_with_room(klo.STR_ROOM if lay.out else 0)
    db = pa.parse_entry3_full(e4)
    S = db['strings']
    mod, ns = lay.model, lay.model.n_src
    m = pa.find_model(db, mod.src)
    assert m['name'] == mod.src and not any(x['name'] == mod.name for x in db['models'])
    d = m['words']
    assert (d[6], d[7]) == (ns, ns) and [p['slot'] for p in m['params']] == mod.slots
    states = [struct.unpack_from('<5I', e4, d[10] + 20 * k) for k in range(ns)]
    assert len({s[1] for s in states}) == 1 and [s[4] for s in states] == list(range(ns))
    assert "KeyState" in S and "displayType" in S and "list" in S
    params = []
    for p in m['params']:
        raw = list(struct.unpack_from('<5I3I', e4, p['off']))
        meta = [(S[a], t, S[v] if t == 7 else v) for a, t, v in
                (struct.unpack_from('<3I', e4, raw[1] + 12 * k) for k in range(raw[0]))]
        st = next(S[s[2]] for s in states if S[s[2]] == p['name'] + 'State')
        raw[4] = lay.knob_move.get(raw[4], raw[4])
        params.append({'name': p['name'], 'type': p['type'], 'raw': raw, 'meta': moved_meta(lay, meta), 'state': st})
    params, last = params[:lay.n_top], params[lay.n_top:]      # (the hidden knobs stay last)
    key_meta = key_words.knob_meta() + [("displayType", 7, "list")] + [(str(k), 7, s) for k, s in enumerate(lay.tap.KEYS)]
    params.append({'name': KEY_NAME, 'type': 2, 'raw': [0, 0, 0, 2, lay.key_slot, 0, lay.tap.N_IDX - 1, 0],
                   'meta': key_meta, 'state': 'KeyState'})
    if lay.filters:
        dn = {p['name']: p for p in pa.find_model(db, EQ_DONOR)['params']}
    for j, (path, typ, hz, knob, name, src) in enumerate(lay.filters):
        d = dn[src]
        raw = list(struct.unpack_from('<5I3I', e4, d['off']))
        meta = [(S[a], t, S[v] if t == 7 else v) for a, t, v in
                (struct.unpack_from('<3I', e4, raw[1] + 12 * k) for k in range(raw[0]))]
        raw[4] = knob
        params.append({'name': name, 'type': d['type'], 'raw': raw, 'meta': cut_meta(lay, j, meta), 'state': name + 'State'})
    if lay.listen:
        params.append(kl.param(lay.listen_slot))
        assert len(params) - 1 == lay.listen_index
    params += last
    assert [p['raw'][4] for p in params] == slots_of(lay)
    new, model_id, groups = add_model_entry3(e4, m, mod.name, mod.display, blob_index, params)
    # states as the gate's (its own word 1, one per map input in E-table order), the Key's after them
    db2 = pa.parse_entry3_full(new)
    S2 = db2['strings']
    nm = pa.find_model(db2, mod.name)
    e = bytearray(new)
    st_new = b"".join(struct.pack('<5I', *s) for s in states) + \
        struct.pack('<5I', 0, states[0][1], S2.index("KeyState"), 2, ns)
    for j, fl in enumerate(lay.filters):              # (map inputs in E-table order: the gate's, Key, the filters)
        st_new += struct.pack('<5I', 0, states[0][1], S2.index(fl[4] + "State"), 3, ns + 1 + j)
    if lay.listen:                                    # then Key Listen (an int list, as Key)
        st_new += struct.pack('<5I', 0, states[0][1], S2.index(kl.NAME + "State"), 2, lay.n_par - 1)
    assert nm['words'][6] == lay.n_par
    e[nm['words'][10]: nm['words'][10] + len(st_new)] = st_new
    if mod.hidden:                                    # (add_model_entry3 renames only: the number of shown knobs)
        for k in range(nm['words'][0]):
            a, t, v = struct.unpack_from('<3I', e, nm['words'][1] + 12 * k)
            if S2[a] == SHOWN_META:
                assert t == 7
                struct.pack_into('<I', e, nm['words'][1] + 12 * k + 8, S2.index(str(lay.n_par - mod.hidden)))
    h = list(struct.unpack_from('<10I', e, 0))
    assert h[2] == len(e)
    return bytes(e), model_id, groups, nm['words'][2]


def verify_e4(old, new, blob_index, lay=LAY):
    a, b = pa.parse_entry3_full(old), pa.parse_entry3_full(new)
    assert [(x['name'], x['model_id'], x['blob_index']) for x in a['models']] == \
        [(x['name'], x['model_id'], x['blob_index']) for x in b['models'][:len(a['models'])]], "a model changed"
    noff = lambda ps: repr([{x: q[x] for x in q if x != 'off'} for q in ps])      # (NaN-safe; added models' records move)
    for ma, mbb in zip(a['models'], b['models']):
        assert noff(ma['params']) == noff(mbb['params']), ma['name']
    assert b['strings'][:len(a['strings'])] == a['strings']
    mod, ns = lay.model, lay.model.n_src
    g, k = pa.find_model(b, mod.src), pa.find_model(b, mod.name)
    assert k['name'] == mod.name and k['blob_index'] == blob_index and len(b['models']) == len(a['models']) + 1
    nt, n_new = lay.n_top, lay.n_par - ns
    own = k['params'][nt:nt + n_new]                   # the Key's knobs: after the stock ones a page shows
    stock = k['params'][:nt] + k['params'][nt + n_new:]
    assert [p['name'] for p in stock] == [p['name'] for p in g['params']] and [p['slot'] for p in k['params']] == slots_of(lay)
    assert [p['name'] for p in own] == [KEY_NAME] + [fl[4] for fl in lay.filters] + [kl.NAME] * int(lay.listen)
    if lay.listen:
        q = own[-1]
        assert k['params'][lay.listen_index] is q
        assert q['slot'] == lay.listen_slot and q['type'] == 2 and q['meta'] == {
            'displayName': kl.DISPLAY, 'displayNameShort': kl.SHORT, 'displayType': 'list', '0': 'Off', '1': 'On'}
        assert struct.unpack('<3I', struct.pack('<3f', q['min'], q['max'], q['default'])) == (0, 1, 0)
    for p, q in zip(g['params'], stock):
        want = {x: p[x] for x in p if x != 'off'}
        want['slot'] = lay.knob_move.get(p['slot'], p['slot'])
        want['meta'] = {a: v for a, _, v in moved_meta(lay, [(a, 7, v) for a, v in p['meta'].items()])}
        assert want == {x: q[x] for x in q if x != 'off'}, p['name']
    if mod.hidden:                                     # (every slot a knob names is the slot of the same knob as in stock)
        nms = lambda x: [(p['name'], a, next(q['name'] for q in x['params'] if q['slot'] == int(p['meta'][a])))
                         for p in x['params'] for a in SLOT_META if a in p['meta']]
        assert nms(k) == nms(g), "tempo sync"
        # (the Floor finds the two by name, 0x28124218, for the knob with "sync". 70 stock models name the slots too, as Ducked Delay; 84
        # don't, as Dynamix Flanger)
        assert mod.hidden == 2 and {q['name'] for q in g['params'][nt:]} == {"TempoSync1", "SyncSelect1"}
        timed = [[p['name'] for p in x['params'][:nt] if p['meta'].get('sync') == '1'] for x in (k, g)]
        assert timed[0] == timed[1] != [], "no knob with tempo sync"
    dn = {p['name']: p for p in pa.find_model(b, EQ_DONOR)['params']}
    for j, (q, (path, typ, hz, knob, name, src)) in enumerate(zip(own[1:], lay.filters)):
        d = dn[src]
        assert q['slot'] == knob and (q['type'], q['min'], q['max'], q['default']) == \
            (d['type'], d['min'], d['max'], d['default']), name
        assert q['meta'] == {a: v for a, _, v in cut_meta(lay, j, [(a, 7, v) for a, v in d['meta'].items()])}, q['meta']
        assert struct.unpack('<f', struct.pack('<f', hz))[0] == d['default']
    kp = own[0]
    assert kp['slot'] == lay.key_slot and kp['type'] == 2 and kp['meta'] == \
        {**{a: v for a, _, v in key_words.knob_meta()}, 'displayType': 'list', **{str(j): s for j, s in enumerate(lay.tap.KEYS)}}
    assert struct.unpack('<3I', struct.pack('<3f', kp['min'], kp['max'], kp['default'])) == (0, lay.tap.N_IDX - 1, 0)
    S = b['strings']
    gw, kw = g['words'], k['words']
    meta = lambda e, dd: [(S[x], t, S[v] if t == 7 else v) for x, t, v in
                          (struct.unpack_from('<3I', e, dd[1] + 12 * j) for j in range(dd[0]))]
    assert meta(new, kw) == model_meta(lay, meta(new, gw))
    st = lambda dd: [struct.unpack_from('<5I', new, dd[10] + 20 * j) for j in range(dd[6])]
    assert st(kw)[:ns] == st(gw) and st(kw)[ns] == (0, st(gw)[0][1], S.index("KeyState"), 2, ns)
    assert st(kw)[ns + 1:] == [(0, st(gw)[0][1], S.index(fl[4] + "State"), 3, ns + 1 + j)
                                      for j, fl in enumerate(lay.filters)] + \
        ([(0, st(gw)[0][1], S.index(kl.NAME + "State"), 2, lay.n_par - 1)] if lay.listen else [])
    return k


# ---------------------------------------------------------------- Entry 0 (from stage_main.tables)
# A list shows 16 characters of a name. None of stock's 1065 items has more; a longer one runs into the category's name ("Noise Gate Stereo Dynam",
# seen on the unit 2026-12-25). "Stereo" gets shorter first, then the name.
ITEM_MAX = 16
BRIEF = {"Rochester Comp": "Rochester", "LA Studio Comp": "LA Studio", "Ampeg Opto Comp": "Ampeg Opto", "Transient Shaper": "Trans Shaper",
         "Dynamix Flanger": "Dynamix Flngr", "Mystery Filter": "Mystery Filt", "TC 2290 Ducked": "TC 2290 Duck",
         "Adriatic Swell": "Adriatic Swl"}


def list_name(name, stereo):
    """The name in the folder: the block's, and for the stereo one " Stereo", or " St" where that is too long."""
    if not stereo:
        return name
    for x in (name + " Stereo", name + " St", BRIEF.get(name, name) + " St"):
        if len(x) <= ITEM_MAX:
            return x
    return name[:ITEM_MAX - 3].rstrip() + " St"        # (a long name of the user's own, docs/CUSTOM_NAMES.md)


def item_name(mod):
    """The folder item's (picker's) name: Model.picker, shortened, with NAM_KEY_TITLE=1 (HGT1), else its display name."""
    return list_name(mod.picker.removesuffix(" Stereo"), mod.folder) if KEY_TITLE else mod.display


def folders(lays=LAYS):
    """[(browser category, its layouts)], in the order the categories first come. Each category's 4th folder, free in
    stock, gets FOLDER's name."""
    cats = list(dict.fromkeys(x.model.cat for x in lays))
    return [(c, [x for x in lays if x.model.cat == c]) for c in cats]


def extra_table_bytes(lays=LAYS):
    """The room the models after the first six (src_pid) take in the tables (Table 1 12, Table 2 44, item 48 bytes each,
    less the Table 1 row of the stock model whose id each takes): with them the tables need NAM_TABLES_SDRAM=1."""
    return sum(104 - 12 * (x.model.pid in RECLAIM or x.model.pid in HIDDEN) for x in lays if x.model.src_pid)


def names_in(im, smain, mod):
    """(item name, short name, title) of a model in this image. When the stock model's menu item has another name than
    stock ("Mu-Tron III" for Mutant Filter), ours follow it. (A build with NAM_NAMES has Line 6's names here: real_names.)"""
    if mod.src_pid is None or not mod.listed:          # (a hidden model has no menu item to follow)
        return item_name(mod), mod.short, mod.title
    idx, stock = 4 * mod.cat + mod.folder, mod.title.removesuffix(" " + key_words.WORD)
    lp, lc = im.u32(smain.BLIST_PTR_TAB + 4 * idx), im.u32(smain.BLIST_CNT_TAB + 4 * idx)
    (it_,) = [x for x in (im.rd(lp + 48 * k, 48) for k in range(lc)) if struct.unpack_from('<H', x, 12)[0] == mod.src_pid]
    real = it_[14:40].split(b'\0')[0].decode('latin1').split(" (")[0]      # (less NAM_COST_LABELS' " (3%)")
    return (item_name(mod), mod.short, mod.title) if real == stock else names_like(mod, real)


def names_like(mod, real):
    """names_in for a stock model called `real`."""
    word = " " + key_words.WORD
    stock = mod.title.removesuffix(word)
    assert mod.display.startswith(stock)
    item = list_name(real, mod.folder) if KEY_TITLE else real + mod.display[len(stock):]
    trim, st = real.removesuffix(" Comp").removesuffix(" Ducked"), " St" * mod.folder
    # 16 characters under the block: "Xotic SP Key St" for Xotic SP Comp, "TC 2290 Key"; last without "St" (the title's icon says stereo)
    short = next((x for x in (real + word + st, trim + word + st, real + word, trim + word) if len(x) <= 16), trim + word)
    assert len(short) <= 16 and len(item) <= 25, f"'{real}' leaves no room for{word}"
    return item, short, real + word


def real_names(db, names, lays=LAYS):
    """The blocks' second set of names (model_names.py: the Floor's setting Model Names chooses) for {name index of a stock
    model: its real name} -> ([(name index, real, short, item)] as model_names.records gives them, {preset id: title}). The
    module has one real name for the list and for under the block: the list's, which tells mono and stereo apart."""
    import model_names
    recs, titles = [], {}
    for lay in lays:
        mod = lay.model
        real = names.get(pa.find_model(db, mod.src)['words'][2])
        if real is None or mod.src_pid is None or not mod.listed:      # (as names_in)
            continue
        item, short, title = names_like(mod, real.split(" (")[0])      # ("Dyna Comp (new)": less its note)
        recs.append((pa.find_model(db, mod.name)['words'][2], model_names.field(item if len(item) <= ITEM_MAX else short, 16),
                     model_names.field(mod.short, 16), model_names.field(item_name(mod)[:25], 26)))
        titles[mod.pid] = title
    return recs, titles


def gone_ids(lays=LAYS):
    """The preset ids whose stock models a build with these layouts gives up: RECLAIM's (Legacy) and HIDDEN's that the layouts
    take."""
    return [lay.model.pid for lay in lays if lay.model.pid in RECLAIM or lay.model.pid in HIDDEN]


def reclaimed(im, smain, db, rows, lays=LAYS):
    """The preset ids of RECLAIM and HIDDEN that these layouts give up (gone_ids), each checked: stock 3.80.0's Table 1 gives it to
    the model they name, and only a Legacy folder shows RECLAIM's, no folder HIDDEN's. Their items leave those browser lists, in place (the
    list keeps its address: no room is needed), before stage_main.tables() copies any list."""
    use = gone_ids(lays)
    if not use:
        return []
    nis, unseen = set(), set()
    for pid in use:
        name = RECLAIM.get(pid) or HIDDEN[pid]
        ni = pa.find_model(db, name)['words'][2]
        assert [r[0] for r in rows if r[1] == pid] == [ni], f"preset id {pid} is not {name}'s"
        (nis if pid in RECLAIM else unseen).add(ni)
    found = set()
    for idx in range(pa.E0_BLIST_SLOTS):
        lp, lc = im.u32(smain.BLIST_PTR_TAB + 4 * idx), im.u32(smain.BLIST_CNT_TAB + 4 * idx)
        items = [im.rd(lp + 48 * k, 48) for k in range(lc if lp else 0)]
        assert not unseen & {struct.unpack_from('<I', x, 4)[0] for x in items}, "a model of HIDDEN is in a menu"
        keep = [x for x in items if struct.unpack_from('<I', x, 4)[0] not in nis]
        if len(keep) == len(items):
            continue
        name = im.rd(smain.SUBCAT_NAMES + 104 * (idx // 4) + 26 * (idx % 4), 26).split(b'\0')[0]
        assert name == b"Legacy" and keep, f"list ({idx // 4},{idx % 4}) {name} shows a model of RECLAIM"
        found |= {struct.unpack_from('<I', x, 4)[0] for x in items if x not in keep}
        im.wr(lp, b"".join(keep).ljust(48 * lc, b'\0'))
        im.wr(smain.BLIST_CNT_TAB + 4 * idx, struct.pack('<I', len(keep)))
    assert found == nis, "a model of RECLAIM is in no Legacy folder"
    return use


def e0_rows(im, smain, db, free, taken, lays=LAYS):
    """The Sidechain/Key models' Table 1 and Table 2 rows (in layout order) and the new folders holding their items, one
    per category: (t1 rows, t2 rows, [(list index, count, items)], [(category, folder index, name bytes)], log). Each row and item
    is a copy of its stock model's (Table 2's keeps the stereo bit, word 20 bit 16). Called by stage_main.tables()
    when NAM_SIDECHAIN=1."""
    tab1 = im.u32(smain.TAB1_BASE_PTRS[0])
    rows = [struct.unpack('<IHHI', im.rd(tab1 + 12 * i, 12)) for i in range(823)]
    tab2 = im.u32(smain.TAB2_BASE_PTR)
    fname = FOLDER[1]
    t1, t2, items, log = b"", b"", {}, []
    pids = [lay.model.pid for lay in lays]
    assert len(set(pids)) == len(pids)
    for lay in lays:
        mod = lay.model
        cat, (iname, short, _) = mod.cat, names_in(im, smain, mod)
        g_ni = pa.find_model(db, mod.src)['words'][2]
        k = pa.find_model(db, mod.name)
        assert k['name'] == mod.name, "run stage_sidechain first"
        ni, n_par = k['words'][2], len(k['params'])
        assert n_par == lay.n_par, f"{mod.display} has {n_par} parameters, the layout {lay.n_par} (NAM_KEY_FILTERS?)"
        pid = mod.pid
        assert pid in free and pid not in taken, f"preset id {pid} is not free (free: {free})"
        (g1,) = [r for r in rows if r[0] == g_ni]
        assert g1[3] == mod.src_cost, f"{mod.src}'s DSP cost is {g1[3]}"
        t1 += struct.pack('<IHHI', ni, pid, 0, lay.cost)
        (row,) = [bytearray(im.rd(tab2 + 44 * i, 44)) for i in range(823) if im.u32(tab2 + 44 * i) == g_ni]
        assert struct.unpack_from('<3I', row, 24) == (lay.n_top, mod.n_src, mod.n_src)     # (shown, all, all)
        struct.pack_into('<I', row, 0, ni)
        row[4:20] = short.encode('latin1')[:16].ljust(16, b'\0')
        struct.pack_into('<3I', row, 24, n_par - mod.hidden, n_par, n_par)
        t2 += bytes(row)
        idx = 4 * cat + mod.folder                     # the stock model's folder: its browser item
        lp, lc = im.u32(smain.BLIST_PTR_TAB + 4 * idx), im.u32(smain.BLIST_CNT_TAB + 4 * idx)
        stock = [bytearray(im.rd(lp + 48 * j, 48)) for j in range(lc)]
        own = [x for x in stock if struct.unpack_from('<I', x, 4)[0] == g_ni]
        assert len(own) == int(mod.listed)
        item = own[0] if own else bytearray(stock[0])  # (a hidden model has none: the folder's first one's form)
        bt, _, ci, u12 = struct.unpack_from('<IIiH', item, 0)
        assert (bt, ci) == (8 if mod.delays and cat == 6 else 1, -1) and (not own or u12 == g1[1]) and struct.unpack_from('<2I', item, 40) == (1, 0)
        struct.pack_into('<IIiH', item, 0, bt, ni, ci, pid)
        item[14:40] = iname.encode('latin1')[:25].ljust(26, b'\0')
        items[cat] = items.get(cat, b"") + bytes(item)
        log.append(f"sidechain: Table 1 row: {mod.display} preset id {pid}, DSP cost {lay.cost} ({mod.src} "
                   f"{mod.src_cost}); Table 2 row ({n_par} parameters) '{short}', word 20 {struct.unpack_from('<I', row, 20)[0]:#x}")
    fb = fname.encode('latin1')[:25].ljust(26, b'\0')
    lists, subs = [], []
    for cat, own in folders(lays):
        nsub = im.u32(smain.SUBCAT_CNT + 4 * cat)
        assert nsub == 3 and not im.u32(smain.BLIST_PTR_TAB + 4 * (4 * cat + nsub)), f"category {cat}'s 4th folder is taken"
        assert not any(im.rd(smain.SUBCAT_NAMES + 104 * cat + 26 * nsub, 26))
        n = len(own)
        log[-1] += f"; new folder '{fname}' = subcategory {nsub} of category {cat}, {n} item{'s' if n > 1 else ''}"
        lists.append((4 * cat + nsub, n, items[cat]))
        subs.append((cat, nsub, fb))
    return t1, t2, lists, subs, log


def check_e0(im, smain, nis, lays=LAYS):
    """The finished Entry 0: each model's rows, the folder and its items in layout order. nis: the models' name
    indexes (or one, for one layout)."""
    nis = [nis] if isinstance(nis, int) else list(nis)
    assert len(nis) == len(lays)
    fname = FOLDER[1]
    tab1 = im.u32(smain.TAB1_BASE_PTRS[0])
    n1 = smain.pa._decode_thumb_movw(im.rd(smain.TAB1_CNT_INSN, 4))[1]
    rows = [struct.unpack('<IHHI', im.rd(tab1 + 12 * i, 12)) for i in range(n1)]
    tab2 = im.u32(smain.TAB2_BASE_PTR)
    n2 = smain.pa._decode_thumb_movw(im.rd(smain.TAB2_CNT_INSN, 4))[1]
    t2 = [im.u32(tab2 + 44 * i) for i in range(n2)]
    for ni, lay in zip(nis, lays):
        pid = lay.model.pid
        assert [r for r in rows if r[0] == ni] == [(ni, pid, 0, lay.cost)] and [r[1] for r in rows].count(pid) == 1
        assert t2.count(ni) == 1
        row = im.rd(tab2 + 44 * t2.index(ni), 44)
        assert row[4:20].split(b'\0')[0] == names_in(im, smain, lay.model)[1].encode()
    pid_of = {r[0]: r[1] for r in rows}
    for idx in range(pa.E0_BLIST_SLOTS):               # every menu item's model has its Table 1 row (RECLAIM's have none)
        lp, lc = im.u32(smain.BLIST_PTR_TAB + 4 * idx), im.u32(smain.BLIST_CNT_TAB + 4 * idx)
        for k in range(lc if lp else 0):
            _, ni, ci, u12 = struct.unpack_from('<IIiH', im.rd(lp + 48 * k, 48))
            assert ni in pid_of and (ci != -1 or pid_of[ni] == u12), f"list ({idx // 4},{idx % 4}) item {k}: model {ni:#x}"
    ni_of = dict(zip((x.model.name for x in lays), nis))
    for cat, own in folders(lays):
        assert im.u32(smain.SUBCAT_CNT + 4 * cat) == 4
        assert im.rd(smain.SUBCAT_NAMES + 104 * cat + 26 * 3, 26).split(b'\0')[0] == fname.encode()
        lp, lc = im.u32(smain.BLIST_PTR_TAB + 4 * (4 * cat + 3)), im.u32(smain.BLIST_CNT_TAB + 4 * (4 * cat + 3))
        assert lc == len(own)
        assert [struct.unpack_from('<IIiH', im.rd(lp + 48 * j, 48), 0)[1:] for j in range(lc)] == \
            [(ni_of[x.model.name], -1, x.model.pid) for x in own]
        got = [im.rd(lp + 48 * j + 14, 26).split(b'\0')[0].decode('latin1').split(" (")[0] for j in range(lc)]     # (less
        assert got == [names_in(im, smain, x.model)[0] for x in own] and len(set(got)) == lc     # NAM_COST_LABELS' " (3%)")
        assert not KEY_TITLE or max(map(len, got)) <= ITEM_MAX, f"too long for the list: {got}"


# ---------------------------------------------------------------- the stage
def apply(data, lays=LAYS):
    lay = lays[0]                                      # (the layouts differ only in their model)
    e2 = e2_payload(data)
    new2, (na, nb, nl), n_old, n_new = apply_e2(e2, lay)
    n_max, n_self, _, lsim = check_e2(new2, lay)
    e4 = pa.get_entry_swapped(data, E_DB)
    e5 = pa.get_entry_swapped(data, E_GL)
    db = pa.parse_entry3_full(e4)
    src_blobs = [pa.find_model(db, x.model.src)['blob_index'] for x in lays]
    new5, comps, ks, (l0, l1) = apply_e5(data, e5, src_blobs, lays)
    tap = lay.tap
    log = [f"sidechain: KeyTap {it.TAP_ID:#x} / {it.TAIL_ID:#x} (left / right) at {it.A_LO:#x} ({na} instructions) + "
           f"{it.B_LO:#x} ({nb}); {tap.N_IDX} keys: {', '.join(tap.KEYS)}; Entry 2 {n_old:#x} -> {n_new:#x} bytes",
           f"sidechain: simulator PASS (both taps, every key + out-of-range, both DSPs, 4 cycles; at most {n_max} "
           f"instructions a call, Self {n_self})"] if lay.pairs else [
           f"sidechain: InputTap {it.TAP_ID:#x} at {it.A_LO:#x} ({na} instructions) + {it.B_LO:#x} ({nb}); registry row "
           f"{it.TAP_REC:#x} -> {[hex(x) for x in it.NEW_REC]}; Entry 2 {n_old:#x} -> {n_new:#x} bytes ({E2_MAX - n_new} spare)",
           f"sidechain: simulator PASS ({it.N_IDX} keys + out-of-range, both DSPs, 4 cycles; at most {n_max} "
           f"instructions a call, Self {n_self})"]
    new4, e4_max = e4, pa.E3_MAX
    if DB_PACK:                                        # (the names leave the end below; until then it may be longer than its partition)
        pa.E3_MAX = 2 * e4_max
    for x, comp, k, src_blob in zip(lays, comps, ks, src_blobs):
        m = x.model
        old4 = new4
        new4, model_id, groups, ni = apply_e4(old4, k, x)
        verify_e4(old4, new4, k, x)
        where = f"KeyTaps as members {' and '.join(str(p - 1) for p in x.tap_paths)} (" if x.pairs else \
            f"InputTap as member {TAP_MEMBER} (key buffer {m.key[0]}; "
        log += [f"sidechain: composite {comp:#x} = {m.src} ({m.comp:#x}) with {where}{len(x.types)} members, DSP cost {x.cost})"
                + (f"; Blob 0 {l0:#x} -> {l1:#x} words" if x is lays[-1] else ""),
                f"sidechain: model blob {k} ({m.src}'s blob {src_blob}, renumbered; Key slot {x.key_slot} -> InputTap pid 1)",
                f"sidechain: model DB '{m.display}' ({m.name}) = model {model_id} on blob {k}, name index {ni}, groups {groups}"]
    pa.E3_MAX = e4_max
    if DB_PACK:
        import db_pack
        long4, new4 = new4, db_pack.pack(new4)
        assert len(new4) <= e4_max, f"the model database would be {len(new4):#x} bytes; its partition holds {e4_max:#x}"
        log.append(f"sidechain: model DB packed (NAM_DB_PACK): names back at {db_pack.FRONT:#x}, {len(long4):#x} -> {len(new4):#x} bytes")
    if lay.filters and not lay.pairs:
        log.append(f"sidechain: key filters (NAM_KEY_FILTERS): members 3 high-pass, 4 low-pass ({BIQUAD:#x}, buffer 1 -> 1), "
                   f"core / Level / output -> 5 / 6 / {lay.slot_move[5]}; knobs {', '.join(fl[4] for fl in lay.filters)} (the EQ's labels) on slots "
                   f"{', '.join(str(fl[3]) for fl in lay.filters)} -> pid 2; DSP cost {lay.cost}")
    if lay.out:
        log.append(f"sidechain: key listen output (NAM_KEY_LISTEN_OUT): ListenWrite {kl.LW_ID:#x} / ListenOut "
                   f"{klo.LO_ID:#x} + its control ({nl} instructions at {kl.AREA_W[0]:#x} and {kl.AREA_R[0]:#x}, "
                   f"0x20f's and 0x104's code stock); rows {kl.LW_REC:#x}, {klo.LO_REC:#x} (1 DM word); Key Listen Output in "
                   f"{klo.LOUT_A:#x} (mono bus 11); simulator PASS (every output read x Listen Output value x flags, the "
                   f"phones' hand-over of DSP0's feed from the frame, two blocks, control; M / L registers dirty; at "
                   f"most {lsim[1]} instructions a call)")
    elif lay.listen:
        log.append(f"sidechain: key listen (NAM_KEY_LISTEN): ListenWrite {kl.LW_ID:#x} / ListenRead {kl.LR_ID:#x} "
                   f"({nl} instructions at {kl.AREA_W[0]:#x} and {kl.AREA_R[0]:#x}, 0x20f's and 0x104's code stock); rows "
                   f"{kl.LW_REC:#x}, {kl.LR_REC:#x}; simulator PASS (blocks on either DSP, DSP0's feed from the frame, "
                   f"flags at the 0.5 edge, dirty L / M registers; at most {lsim[1]} instructions a call)")
    if lay.listen:
        log.append(f"sidechain: key listen: ListenWrite = member {lay.lw_member} (output -> {lay.lw_member + 1}), root port "
                   f"{lay.port}; slot {lay.listen_slot} '{kl.DISPLAY}' (Off / On) -> root port {lay.port}; DSP cost {lay.cost}; "
                   f"system graphs: stage_sidechain.py --graphs")
    return {E_DSP: new2, E_DB: new4, E_GL: new5}, log


def members_of_id(b0, ids):
    """[(composite, member)] of every member of a type in ids (an int or a tuple)."""
    ids = (ids,) if isinstance(ids, int) else ids
    return gl.users_of(b0, ids)


def apply_graphs_image(data, lay=LAY):
    """--graphs (NAM_KEY_LISTEN): DSP0 member 85 reads bus 11, DSP1's headphone read becomes ListenRead. Runs after
    Headphones Monitor's stage (which checks the stock headphone group); finds the read wherever it is.
    NAM_KEY_LISTEN_OUT also: DSP1's output reads of buses 2..5 -> ListenOut, and HD2_AppDSP1's blob 2 gets slot 55
    writing their pid 2 (key_listen_out.py). -> (Entry 5, {"hp": member, "sw": {bus: member}, "blob2": ...})."""
    w = gl.e2_words(pa.get_entry_swapped(data, E_GL))
    b0 = gl.blob(w, 0)
    hits = other_graph_users(data, (kl.LW_ID, kl.LR_ID))
    assert not hits, f"ListenWrite / ListenRead's ids are used by the I/O pair graphs: {hits[:4]}"
    nb, k = kl.apply_graphs(b0, gl.table, gl.header, gl.init_list)
    from stage_model import BLOB0_CAP
    err = pa.sharc_blob0_check(nb, max_words=BLOB0_CAP)
    assert err is None, f"the SHARC would refuse this Blob 0: {err}"
    k2 = kl.check_graphs(b0, nb, gl.table, gl.header, gl.init_list, members_of_id)
    assert k2 == k
    info = {"hp": k}
    if lay.out:
        nb2, sw = klo.apply_out_reads(nb)
        klo.check_out_reads(nb, nb2, sw, k)
        err = pa.sharc_blob0_check(nb2, max_words=BLOB0_CAP)
        assert err is None, f"the SHARC would refuse this Blob 0: {err}"
        nb, info["sw"] = nb2, sw
    check_listen_users(nb, LAYS)
    out = gl.replace_blob(w, 0, nb)
    changed = {0}
    if lay.out:
        db = pa.parse_entry3_full(pa.get_entry_swapped(data, E_DB))
        kb = pa.find_model(db, klo.APP)['blob_index']
        blob = gl.blob(out, kb)
        nblob, i_in, ws = klo.apply_blob2(blob, info["sw"])
        klo.verify_blob2(blob, nblob, i_in, ws)
        out = gl.replace_blob(out, kb, nblob)
        assert gl.blob(out, kb) == nblob
        info["blob2"] = (kb, len(blob), len(nblob), i_in, ws)
        changed.add(kb)
    for j, (ln, off) in enumerate(gl.directory(w)):
        if j not in changed:
            assert gl.blob(out, j) == w[off: off + ln], f"blob {j} changed"
    assert gl.blob(out, 0) == nb
    return struct.pack('<%dI' % len(out), *out), info


def check_listen_users(b0, lays=LAYS):
    """ListenWrite only in the Sidechain/Key composites, one each (the member the layout says), ListenRead only in
    DSP1 (the headphone read; with Listen Output also the four output reads), bus 11 read only by DSP0 85 /
    ListenRead and written only by ListenWrite; 0x104 used by no Blob 0 graph; with Listen Output, mono bus 11 used
    by none."""
    lays = [lays] if isinstance(lays, Layout) else lays
    lay = lays[0]
    taps = [c for c, _ in members_of_id(b0, it.TAP_ID)]           # one per Sidechain/Key model, in layout order
    assert len(taps) == len(lays), taps
    lw = members_of_id(b0, kl.LW_ID)
    assert lw == [(c, x.lw_member) for c, x in zip(taps, lays)], lw
    assert [c for c, _ in members_of_id(b0, kl.LR_ID)] == [kl.DSP1] * (1 + len(klo.OUT_BUSES) * int(lay.out))
    if lay.out:
        klo.check_mono_bus(b0)
    assert not members_of_id(b0, 0x104), "0x104 is used in Blob 0"
    users = []
    for c in range(0x600000, 0x600000 + b0[0xf]):
        try:
            tt = gl.table(b0, c)
        except Exception:
            continue
        for k, r in enumerate(tt):
            if r[4] == 0 and r[6] in (kl.ST_READ, kl.ST_WRITE) and gl.init_list(b0, r)[1:] == [kl.LBUS]:
                users.append((c, k, r[6]))
    assert users == [(kl.DSP0, kl.D0_RD, kl.ST_READ)], f"bus 11 users: {users}"


def check_image(path, lays=LAYS):
    """The finished image (after DSP_OPT and everything else): InputTap as built and simulated again, each model,
    its composite and blob, the Entry 0 rows."""
    import stage_main as smain
    lays = [lays] if isinstance(lays, Layout) else lays
    lay = lays[0]
    data, _ = pa.load_l6ia_from_any(path)
    n_max, n_self, _, lsim = check_e2(e2_payload(data), lay)
    db = pa.parse_entry3_full(pa.get_entry_swapped(data, E_DB))
    w = gl.e2_words(pa.get_entry_swapped(data, E_GL))
    b0 = gl.blob(w, 0)
    nl = int(lay.listen)
    ks, comps = [], []
    for x_lay in lays:
        k = pa.find_model(db, x_lay.model.name)
        assert k['name'] == x_lay.model.name
        kb = gl.blob(w, k['blob_index'])
        comp = kb[kb[2] + 1]
        assert [r[6] for r in gl.table(b0, comp)] == x_lay.types
        assert len(k['params']) == x_lay.n_par
        x = mb.Blob.load(kb)
        wr = writers_of(x)
        want = added_writers(x_lay, writers_of(mb.Blob.load(gl.blob(w, pa.find_model(db, x_lay.model.src)['blob_index'])))
                             if x_lay.twins else ())
        assert not mb.stock_rules(x) and wr[-len(want):] == want
        ks.append(k)
        comps.append(comp)
    assert gl.users_of(b0, (it.TAP_ID, it.TAIL_ID)) == [(c, p - 1) for c, x in zip(comps, lays) for p in sorted(x.tap_paths)]
    if nl:
        check_listen_users(b0, lays)
        d0 = gl.table(b0, kl.DSP0)[kl.D0_RD]
        assert d0[6] == kl.ST_READ and gl.init_list(b0, d0) == [1, kl.LBUS], "DSP0 member 85 does not read bus 11"
        hk = kl.hp_read(b0, gl.table, gl.init_list)
        assert gl.table(b0, kl.DSP1)[hk][6] == kl.LR_ID, "DSP1's headphone read is not ListenRead (--graphs not run?)"
        sw = klo.out_reads(b0)
        d1 = gl.table(b0, kl.DSP1)
        app = pa.find_model(db, klo.APP)
        if lay.out:                                   # Listen Output: the four reads, blob 2, Entry 4, hooks W / B / L / F
            assert all(d1[m][6] == klo.LO_ID for m in sw.values()), "an output read is not ListenOut"
            klo.check_blob2(gl.blob(w, app['blob_index']), sw)
            name_idx = klo.check_e4(pa.get_entry_swapped(data, E_DB), pa)
            klo.check_e0(smain.Image(pa.get_entry_swapped(data, E_MAIN)), name_idx)
        else:
            assert all(d1[m][6] == kl.ST_READ for m in sw.values()) and len(app['params']) == klo.N_APP
    else:
        assert not members_of_id(b0, (kl.LW_ID, kl.LR_ID))
    check_e0(smain.Image(pa.get_entry_swapped(data, E_MAIN)), smain, [k['words'][2] for k in ks], lays)
    models = "; ".join(f"'{x.model.display}' on composite {c:#x}, blob {k['blob_index']}, preset id {x.model.pid}"
                       for x, c, k in zip(lays, comps, ks))
    return (f"sidechain check: {os.path.basename(path)}: InputTap code, row and simulator PASS (at most {n_max} "
            f"instructions a call); {models}, "
            f"folder '{FOLDER[1]}'" + (", key filters" if lay.filters else "")
            + (f", key listen (ListenRead DSP1 member {hk}, simulator PASS, at most {lsim[1]} instructions a call)"
               if nl and not lay.out else "")
            + (f", key listen output (ListenOut DSP1 members {hk} and {', '.join(str(m) for m in sw.values())}; "
               f"HD2_AppDSP1 slot {klo.SLOT} {klo.NAME} = string {name_idx}, hooks W / B; simulator PASS, at "
               f"most {lsim[1]} instructions a call)" if lay.out else ""))


def main():
    assert ENABLED or not KEY_FILTERS, "NAM_KEY_FILTERS=1 needs NAM_SIDECHAIN=1"
    assert ENABLED or not KEY_STEREO, "NAM_KEY_STEREO=1 needs NAM_SIDECHAIN=1"
    assert ENABLED or not KEY_NOISE, "NAM_KEY_NOISE=1 needs NAM_SIDECHAIN=1"
    assert KEY_FILTERS or not KEY_LISTEN, "NAM_KEY_LISTEN=1 needs NAM_KEY_FILTERS=1"
    assert KEY_LISTEN or not KEY_LISTEN_OUT, "NAM_KEY_LISTEN_OUT=1 needs NAM_KEY_LISTEN=1"
    assert KEY_LISTEN or not KEY_PAIRS, "NAM_KEY_PAIRS=1 needs NAM_KEY_LISTEN=1"
    assert KEY_PAIRS or not KEY_CUT_OFF, "NAM_KEY_CUT_OFF=1 needs NAM_KEY_PAIRS=1"
    assert KEY_PAIRS or not (KEY_ENVF or KEY_SWELL or KEY_HORIZON or KEY_ROCHESTER or KEY_KINKY or KEY_STUDIO or
                         KEY_SQUEEZE or KEY_3BAND or KEY_OPTO or KEY_TRANSIENT or KEY_DELAY or KEY_FLANGER or KEY_SWELL_DELAY), \
        "NAM_KEY_ENVF, _SWELL, _HORIZON, _ROCHESTER, _KINKY, _STUDIO, _SQUEEZE, _3BAND, _OPTO, _TRANSIENT, _DELAY, _FLANGER and _SWELL_DELAY need NAM_KEY_PAIRS=1"
    assert ENABLED or not DB_PACK, "NAM_DB_PACK=1 needs NAM_SIDECHAIN=1"
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--check" in sys.argv:
        print(check_image(args[0]))
        return
    if "--graphs" in sys.argv:                         # NAM_KEY_LISTEN: the system graphs, after Headphones Monitor
        assert KEY_LISTEN, "--graphs is NAM_KEY_LISTEN's"
        src, dst = args
        data, _ = pa.load_l6ia_from_any(src)
        new5, info = apply_graphs_image(data)
        k = info["hp"]
        new = {E_GL: new5}
        if LAY.out:                                   # Listen Output: HD2_AppDSP1's parameter, hook W's string index
            import stage_main as smain
            e4, e0 = pa.get_entry_swapped(data, E_DB), pa.get_entry_swapped(data, E_MAIN)
            new4, name_idx = klo.apply_e4(e4, pa)
            klo.verify_e4(e4, new4, name_idx, pa)
            new0, strid_va = klo.apply_e0(e0, name_idx, smain)
            new.update({E_DB: new4, E_MAIN: new0})
        img, _, _ = l6ia.rebuild_archive(data, new)
        for j in range(16):
            if j in new:
                continue
            try:
                a, b = pa.get_entry_swapped(img, j), pa.get_entry_swapped(data, j)
            except IndexError:
                break
            assert a == b, f"Entry {j} changed"
        assert pa.get_entry_swapped(img, E_GL) == new5
        if LAY.out:
            assert pa.get_entry_swapped(img, E_DB) == new4
            e0n = pa.get_entry_swapped(img, E_MAIN)        # (repacking refreshes Entry 0's internal CRCs)
            assert len(e0n) == len(e0) and sum(x != y for x, y in zip(e0n, e0)) <= 4 + 16, "Entry 0 changed elsewhere"
            klo.check_e0(smain.Image(e0n), name_idx)
        open(dst, "wb").write(img)
        print(f"sidechain --graphs: DSP0 member {kl.D0_RD} reads bus {kl.LBUS} (-> link {kl.LINK_L} / {kl.LINK_R}); DSP1 "
              f"member {k} (the headphone bus {kl.HBUS} read) -> {'ListenOut' if LAY.out else 'ListenRead'} "
              f"{kl.LR_ID:#x}; DSP1 members unchanged in number")
        if LAY.out:
            kb, l_old, l_new, i_in, ws = info["blob2"]
            print(f"sidechain --graphs: Listen Output: DSP1 output reads "
                  f"{', '.join(f'{m} (bus {b})' for b, m in info['sw'].items())} -> ListenOut (type only); {klo.APP} blob "
                  f"{kb} {l_old} -> {l_new} words, slot {klo.SLOT} input node {i_in} -> pid {klo.PID} of "
                  f"{', '.join(f'{m} (node {n})' for m, n in ws.items())}; Entry 4 {klo.NAME} (string {name_idx}) int "
                  f"{klo.MIN}..{klo.MAX} default {klo.DEFAULT}; hook W's string index at {strid_va:#x}")
        print(f"wrote {dst}")
        return
    src, dst = args
    data, _ = pa.load_l6ia_from_any(src)
    new, log = apply(data)
    img, _, _ = l6ia.rebuild_archive(data, {E_DSP: l6ia.swap32(new[E_DSP]), E_DB: new[E_DB], E_GL: new[E_GL]})
    for j in range(16):
        if j in new:
            continue
        try:
            a, b = pa.get_entry_swapped(img, j), pa.get_entry_swapped(data, j)
        except IndexError:
            break
        assert a == b, f"Entry {j} changed"
    assert e2_payload(img) == new[E_DSP] and pa.get_entry_swapped(img, E_GL) == new[E_GL] and \
        pa.get_entry_swapped(img, E_DB) == new[E_DB]
    open(dst, "wb").write(img)
    for line in log:
        print(line)
    print(f"wrote {dst}")


if __name__ == "__main__":
    main()
