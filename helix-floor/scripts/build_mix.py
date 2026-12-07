"""The browser builder's pipeline (floor-web/floor-worker.js at 6e7b23e) on the PC, for one mix, optionally with extra env.
usage: build_mix.py REPO STOCK.hxf OUT.hxf MIX [KEY=VALUE ...]"""
import hashlib, json, os, shutil, subprocess, sys, tempfile

repo, stock, out, mix = sys.argv[1:5]
extra = dict(a.split("=", 1) for a in sys.argv[5:])
BASE = dict(NAM_KERNEL="nam_floor5", NAM_MAX_BLOCKS="16", NAM_DIAG="1", NAM_PAIR="1", NAM_NOSENT="1", NAM_LB_B0="2",
            NAM_DSP_COST="3250", NAM_SCREEN_MIRROR="1", NAM_CLK_STOP="1")
TOGGLE = {"P": dict(NAM_PEDAL="1", NAM_LAYERS="1"), "M": dict(NAM_DSP_METER="1", NAM_FOCUS_VIEW="1", NAM_EMMC_ART="1")}
assert hashlib.md5(open(stock, "rb").read()).hexdigest() == "805caa03e8a30fd6ff7892f32ed5a9f4", "not stock 3.80.0"
w = tempfile.mkdtemp(prefix="mix-")
env = dict(BASE)
for c in mix:
    env.update(TOGGLE.get(c, {}))
if "N" in mix:
    shutil.copy(os.path.join(repo, "helix-floor/names/real_names.csv"), os.path.join(w, "names.csv"))
    env["NAM_NAMES"] = os.path.join(w, "names.csv")
env.update(extra)
clean = {k: v for k, v in os.environ.items() if not k.startswith("NAM_")}
E = {**clean, **env, "PYTHONUTF8": "1"}
F = os.path.join(repo, "helix-floor/floor")


def run(*argv):
    r = subprocess.run([sys.executable, *argv], cwd=repo, env=E, capture_output=True, text=True)
    sys.stdout.write(r.stdout[-4000:])
    if r.returncode:
        sys.exit(r.stdout[-3000:] + r.stderr[-3000:])
    return r.stdout


k = 0
cur = os.path.join(w, "s0.l6ia")
run("tools/hxf.py", "unpack", stock, cur)


def stage(*argv):
    global cur, k
    k += 1
    nxt = os.path.join(w, f"s{k}.l6ia")
    run(*[a.replace("{in}", cur).replace("{out}", nxt) for a in argv])
    cur = nxt


stage(f"{F}/stage_slots2.py", "{in}", "{out}")
stage(f"{F}/stage_model.py", "{in}", "{out}")
stage(f"{F}/stage_kernel.py", "{in}", "{out}")
stage(f"{F}/stage_main.py", "{in}", "{out}")
live = None
if os.path.exists(cur + ".live.json"):
    live = json.load(open(cur + ".live.json"))
    shutil.copy(cur + ".live.json", os.path.join(w, "live.json"))
v = run("tools/l6ia_verify.py", cur)
assert "ALL OK" in v, v
stage(f"{F}/stage_dsp_opt.py", "{in}", "{out}", f"{F}/dsp_opt_floor.json")
if "S" in mix:
    stage(f"{F}/stage_splash.py", "{in}", "{out}", f"{F}/splash/unbound_boot.png")
if "L" in mix:
    stage(f"{F}/stage_look.py", "--l6ia", "{in}", "{out}", "--live", os.path.join(w, "live.json"))
run(f"{F}/floor_hxf.py", "pack", cur, out, "--donor", stock)
md5 = hashlib.md5(open(out, "rb").read()).hexdigest()
if live:
    live["hxf_md5"] = md5
    json.dump(live, open(out + ".live.json", "w"), indent=1)
shutil.rmtree(w, ignore_errors=True)
print("ENV", json.dumps(env, sort_keys=True))
print("MD5", md5)
