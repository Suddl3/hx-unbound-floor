# Testing the Version knob: build and install

The test build: the `SMNLFIV` mix with NAM violet and the Version knob on. Every step is offline; the only file
you need that is not in the repo is Line 6's stock `Helix_Floor_v3.80.0_0x7d01f5efb.hxf` (MD5
`805caa03e8a30fd6ff7892f32ed5a9f4`). You need Python 3.10 or later and git.

## Build on Windows (PowerShell)

```powershell
git clone --branch feat/version-knob https://github.com/Suddl3/hx-unbound-floor.git
cd hx-unbound-floor
python -m pip install capstone pillow numpy
$env:PYTHONUTF8 = "1"; $env:NAM_AMP_LIST = "1"; $env:NAM_FULL_NOTE = "1"; $env:NAM_VIOLET = "1"; $env:NAM_VERSION_KNOB = "1"
python helix-floor/floor/build_floor2.py C:\path\to\Helix_Floor_v3.80.0_0x7d01f5efb.hxf --mix SMNLFIV -o Helix_Floor_v3.80.0_UNBOUND_SMNLFIV_NAMVIOLET_VERSIONKNOB.hxf
(Get-FileHash -Algorithm MD5 Helix_Floor_v3.80.0_UNBOUND_SMNLFIV_NAMVIOLET_VERSIONKNOB.hxf).Hash
```

## Build on Mac or Linux

```bash
git clone --branch feat/version-knob https://github.com/Suddl3/hx-unbound-floor.git
cd hx-unbound-floor
python3 -m pip install capstone pillow numpy
PYTHONUTF8=1 NAM_AMP_LIST=1 NAM_FULL_NOTE=1 NAM_VIOLET=1 NAM_VERSION_KNOB=1 \
  python3 helix-floor/floor/build_floor2.py /path/to/Helix_Floor_v3.80.0_0x7d01f5efb.hxf --mix SMNLFIV \
  -o Helix_Floor_v3.80.0_UNBOUND_SMNLFIV_NAMVIOLET_VERSIONKNOB.hxf
md5sum Helix_Floor_v3.80.0_UNBOUND_SMNLFIV_NAMVIOLET_VERSIONKNOB.hxf    # on a Mac: md5 -r
```

The build takes a few minutes and also writes `.hxf.live.json`,
`.hxf.fn2.json` and `.hxf.fn6c.json` beside the `.hxf` (the files the live tools read; keep them with it).

## The MD5 you should get

`24f48767c46a17c967276c0d1bd23631`

A different MD5 means a different build: check the stock file's MD5, that you are on the branch's latest commit
(`git log -1`), and that the five settings above were set in the same shell. Do not install a build whose MD5
differs; ask first.

## Install

Install with Line 6 Updater: Offline Mode, choose the built `.hxf`. The Updater's last page may show a web error;
the install is done once it reports success or the Floor restarts. **The install resets Global Settings** (and the
Floor starts on a factory setlist): back up first with HX Edit if you want them back. Presets survive.

Leave the Floor on a preset without a NAM block before installing. To go back: hold footswitches **6 + 12** while
powering on (update mode), then install the stock 3.80.0 file or your previous build.
