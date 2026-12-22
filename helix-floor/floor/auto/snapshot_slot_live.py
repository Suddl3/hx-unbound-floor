"""Session 2 of the snapshot keep (firmware-tests\\snapshot-keep-20261220\\KEEP-DESIGN.md): write ONE non-active
snapshot's stored value straight into the UI's snapshot store (snapshot_store.py) and see whether the Floor plays it
when that snapshot is recalled. No module, no hook: two plain RAM writes (floor_poke.write, a few bytes each) into
records of snapshots that are not playing. A restart, or reloading the preset without saving, drops them; `off` puts
the saved bytes back. Dry run by default: without --go it opens no connection and prints the reads and writes.

  snapshot_slot_live.py plan  IMAGE.hxf                  (default) what it would read and write, no connection
  snapshot_slot_live.py state IMAGE.hxf --go             the reads: active snapshot, the block's snapshot rows,
                                                         the eight records' entries for them
  snapshot_slot_live.py on    IMAGE.hxf --go [--save F]  the reads and checks, then snapshot 2's Input = INPUT_NEW and
                                                         snapshot 3's Model = MODEL_NEW, each read back; the old bytes
                                                         saved to F (default snapshot_slot_saved.json here)
  snapshot_slot_live.py off   IMAGE.hxf --go [--save F]  the saved bytes back (only where the trial's value is still
                                                         there), read back

The set-up it expects (refuses anything else, nothing written): Blank Preset, the NAM block first in the chain
(table block word 1), Model on snapshot control in controller-table row 0 and Input in row 1 (the order they were
made in), snapshot 1 active (SNAP_NOW 0). HX Edit closed (or the link bridge), nothing saved afterwards.
"""
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import snapshot_store as ss  # noqa: E402

BLOCK = 1                                   # the table's block word for the first block (session 1, the v7 trial)
ROW_MODEL, ROW_INPUT = 0, 1
SNAP_INPUT, SNAP_MODEL = 1, 2               # 0-based: snapshot 2's Input, snapshot 3's Model
INPUT_NEW, MODEL_NEW = 0.44, 12             # 4.4 on the dial; amp 12 (distinct from 9 / 10 / 11 and the defaults)
WRITES = ((SNAP_INPUT, ROW_INPUT, 3, INPUT_NEW), (SNAP_MODEL, ROW_MODEL, 2, MODEL_NEW))
SAVE = "snapshot_slot_saved.json"


def reads():
    return [(ss.SNAP_NOW, 2, "active snapshot (0-based) and the one before"),
            (ss.TABLE, ss.ROW * ss.NROW, "controller table"),
            (ss.REC0, ss.SPAN, "the eight snapshot records")]


def plan_lines():
    out = ["READS (floor_peek):"] + [f"  {a:#x} {n:#x} B  {w}" for a, n, w in reads()]
    out.append("CHECKS: active snapshot 0; table rows of block 1 = {0: Model (slot 0), 1: Input (slot 1)}, both 0x13;")
    out.append("        snapshot 2 entry 1 = (row 1, float), snapshot 3 entry 0 = (row 0, int 1..127)")
    out.append("WRITES (floor_poke.write, then read back):")
    for k, j, t, v in WRITES:
        out.append(f"  {ss.value_addr(k, j):#x} 4 B  snapshot {k + 1} row {j}: {ss.encode_value(t, v).hex()} ({v})")
    out.append(f"OFF: the saved 4 bytes back at each address (from {SAVE}), only where the trial's bytes still are")
    return out


def check(now, table, recs):
    """-> [] when the unit is as the trial expects, else the reasons."""
    bad = []
    if now[0] != 0:
        bad.append(f"active snapshot is {now[0] + 1}, not 1")
    rows = ss.snap_rows(table, BLOCK)
    if rows != {ROW_MODEL: 0, ROW_INPUT: 1}:
        bad.append(f"block {BLOCK}'s snapshot rows are {rows}, not {{0: 0, 1: 1}}")
    e = ss.entries(recs)
    for k, j, t, _ in WRITES:
        got = e[k].get(j)
        if got is None or got[0] != j or got[1] != t:
            bad.append(f"snapshot {k + 1} entry {j} is {got}, not (row {j}, type {t}, ..)")
        elif t == 2 and not 1 <= got[2] <= 127:
            bad.append(f"snapshot {k + 1} Model {got[2]} outside 1..127")
    return bad


def state_lines(now, table, recs):
    e = ss.entries(recs)
    out = [f"active snapshot {now[0] + 1} (before it {now[1] + 1}); block {BLOCK}'s snapshot rows "
           f"{ss.snap_rows(table, BLOCK)}"]
    for k in range(ss.NSNAP):
        out.append(f"  {ss.name(recs, k)}: " + " ".join(f"row {j}: {r:#x} t{t} {v:.3f}" if t == 3 else
                                                         f"row {j}: {r:#x} t{t} {v}" for j, (r, t, v) in e[k].items()))
    return out


def main():
    a = sys.argv[1:]
    go = "--go" in a
    a = [x for x in a if x != "--go"]
    save = SAVE
    if "--save" in a:
        i = a.index("--save")
        save = a[i + 1]
        del a[i:i + 2]
    if len(a) == 1:
        a = ["plan"] + a
    if len(a) != 2 or a[0] not in ("plan", "state", "on", "off"):
        sys.exit(__doc__)
    cmd, hxf = a
    print("\n".join(plan_lines()))
    if cmd == "plan" or not go:
        print(f"\ndry run: nothing connected, nothing written (`{cmd}` needs --go)")
        return
    os.environ.setdefault("HX_LIVE_JSON", hxf + ".live.json")
    import floor_poke
    import floor_peek
    with floor_poke.Poke() as poke:
        pk = floor_peek.Peek(poke.ctl)
        try:
            rd = pk.read
            now, table, recs = (rd(x, n) for x, n, _ in reads())
            print("\n".join(state_lines(now, table, recs)))
            if cmd == "state":
                return
            if cmd == "on":
                bad = check(now, table, recs)
                if bad:
                    sys.exit("not as expected, nothing written:\n  " + "\n  ".join(bad))
                old = {hex(ss.value_addr(k, j)): rd(ss.value_addr(k, j), 4).hex() for k, j, _, _ in WRITES}
                json.dump({"old": old, "new": {hex(ss.value_addr(k, j)): ss.encode_value(t, v).hex()
                                               for k, j, t, v in WRITES}}, open(save, "w"), indent=1)
                for k, j, t, v in WRITES:
                    at, b = ss.value_addr(k, j), ss.encode_value(t, v)
                    poke.write(at, b)
                    back = rd(at, 4)
                    print(f"  {at:#x} snapshot {k + 1} row {j}: wrote {b.hex()}, read {back.hex()} "
                          f"{'ok' if back == b else 'DIFFERS'}")
            else:
                saved = json.load(open(save))
                for at, ob in saved["old"].items():
                    at, ob, nb = int(at, 16), bytes.fromhex(ob), bytes.fromhex(saved["new"][at])
                    now_b = rd(at, 4)
                    if now_b != nb:
                        print(f"  {at:#x}: {now_b.hex()}, not the trial's {nb.hex()}: left alone")
                        continue
                    poke.write(at, ob)
                    print(f"  {at:#x}: back to {ob.hex()}, read {rd(at, 4).hex()}")
        finally:
            pk.close()


if __name__ == "__main__":
    main()
