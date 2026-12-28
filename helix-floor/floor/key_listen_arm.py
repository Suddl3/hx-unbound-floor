"""Key Listen, main-program part (NAM_KEY_LISTEN=1, docs/SIDECHAIN.md): every guard nam-lite's GK30 had (passed on the
unit 2026-12-01), on the Sidechain/Key models instead of the stock Hard Gate. stage_main places the code after
segment 1 (local SRAM bank 2), behind the modules already there: the seg0 cave has no room left in the browser mixes.

One table, many hooks (each module's docstring has the details; the nam-lite test build that brought it in brackets):
  listen_table_arm   the Listen-model table: FIND (body -> row) and ZERO (Listen's value bytes = Off) [GK25]
  save_guard_arm     A preset pack 0x280fffee, B block copy 0x28138500 (user default, Favorites): saved Off [GK15]
  load_guard_arm     C block body unpack 0x28101220: loaded Off [GK16]
  flow_guard_arm     D whole-flow fill 0x28138010 (preset save images), E whole-flow load 0x28137f68 [GK20, GK21]
  clip_guard_arm     F block clipboard 0x28139514 / 0x281395ae: copy / paste Off [GK22]
  notify_guard_arm   H change notify 0x2813ba7c: exclusive Listen (one block at a time) [GK24]
  assign_guard_arm   S public set call 0x2813abdc: snapshots, controllers and the editor can only turn it Off [GK26]
  clear_listen_arm   I + J Action panel page 2 "Clear Listen" (every panel, GK29) and its press [GK27, GK28]
  listen_warn_arm    K "Key Listen On" every ~5 s while any Listen is On [GK30]
Every site's stock bytes are checked before it is written; the hooks only ever turn Listen Off or read it.

NAM_KEY_LISTEN_OUT=1 (key_listen_out.py) adds, behind them, the routing of Global Settings > Ins/Outs "Key Listen
Output" (key_listen_settings.py: the settings framework shows and stores it) [GK33]:
  listen_store_arm   W the store write sends the value to HD2_AppDSP1 keyListenOutput, B once at boot
"""
import os

import assign_guard_arm
import clear_listen_arm
import clip_guard_arm
import flow_guard_arm
import listen_table_arm
import listen_warn_arm
import listen_store_arm
import load_guard_arm
import notify_guard_arm
import save_guard_arm

ENABLED = os.environ.get("NAM_KEY_LISTEN") == "1"
OUT = os.environ.get("NAM_KEY_LISTEN_OUT") == "1"      # (key_listen_out.ENABLED)
TESTS = ("test_save_guard.py", "test_excl_guard.py", "test_load_guard.py", "test_flow_guard.py", "test_clip_guard.py",
         "test_notify_guard.py", "test_listen_table.py", "test_assign_guard.py", "test_clear_listen.py",
         "test_listen_warn.py")                       # build_floor2 runs them (capstone's Thumb interpreter)
TESTS_OUT = ("test_listen_store_arm.py",)    # with NAM_KEY_LISTEN_OUT


def apply(im, put, log):
    """`put(code)` -> its word-aligned address. Returns what verify() takes."""
    table = listen_table_arm.apply(im, put, log)
    find, zero = table[0], table[1]
    maxidx = max(i for _, i in listen_table_arm.rows_of())
    tbl = {"zero": zero}
    out = {"table": table,
           "save": save_guard_arm.apply(im, put, log, **tbl),
           "load": load_guard_arm.apply(im, put, log, **tbl),
           "flow": flow_guard_arm.apply(im, put, log, load=True, **tbl),
           "clip": clip_guard_arm.apply(im, put, log, **tbl),
           "notify": notify_guard_arm.apply(im, put, log, find=find, maxidx=maxidx),
           "assign": assign_guard_arm.apply(im, put, log, find, maxidx),
           "clear": clear_listen_arm.apply(im, put, log, find)}
    clear_listen_arm.apply_all_panels(im, log)
    out["warn"] = listen_warn_arm.apply(im, put, log, find)
    if OUT:
        out["store"] = listen_store_arm.apply(im, put, log, boot=True)
    return out


def verify(im, a):
    listen_table_arm.verify(im, *a["table"])
    save_guard_arm.verify(im, *a["save"])
    load_guard_arm.verify(im, *a["load"])
    flow_guard_arm.verify(im, *a["flow"])
    clip_guard_arm.verify(im, *a["clip"])
    notify_guard_arm.verify(im, *a["notify"])
    assign_guard_arm.verify(im, *a["assign"])
    clear_listen_arm.verify(im, *a["clear"])
    clear_listen_arm.verify_all_panels(im)
    listen_warn_arm.verify(im, *a["warn"])
    assert a["load"][2:4] == (False, False) and a["save"][3:5] == (False, False), "no probes or markers"
    assert a["flow"][2] is not None, "hook E (the stored preset images) is in"
    if OUT:
        assert listen_store_arm.verify(im, *a["store"]), "hook B is in"
    else:
        assert "store" not in a
