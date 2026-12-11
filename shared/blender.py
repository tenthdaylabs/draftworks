"""Find Blender on Windows, macOS and Linux. Pure Python; it never imports bpy.

Order: SHEETZERO_BLENDER environment variable, "blender" in config.json, the usual install folders,
the PATH, and last the bpy Python module in the Python that runs this code.
"""
import glob
import importlib.util
import os
import re
import shutil
import sys

from . import settings

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD_PY = os.path.join(ROOT, "engine", "build.py")
NOT_FOUND = ("Blender was not found. Install Blender 5.2 LTS from blender.org, or put the full path to the "
             "Blender program in config.json under \"blender\", or set SHEETZERO_BLENDER.")


def _version_key(path):
    m = re.findall(r"(\d+)\.(\d+)", path)
    return tuple(int(x) for x in m[-1]) if m else (0, 0)


def install_folders():
    """Usual places Blender is installed, newest version first within each place."""
    out = []
    if sys.platform.startswith("win"):
        bases = [os.environ.get(k) for k in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)")]
        bases = [b for b in dict.fromkeys(bases) if b]
        for b in bases:
            out += sorted(glob.glob(os.path.join(b, "Blender Foundation", "*", "blender.exe")), key=_version_key, reverse=True)
        la = os.environ.get("LOCALAPPDATA")
        if la:
            out += sorted(glob.glob(os.path.join(la, "Programs", "Blender Foundation", "*", "blender.exe")), key=_version_key, reverse=True)
        for b in bases:
            out.append(os.path.join(b, "Steam", "steamapps", "common", "Blender", "blender.exe"))
    elif sys.platform == "darwin":
        for base in ("/Applications", os.path.expanduser("~/Applications")):
            out.append(os.path.join(base, "Blender.app", "Contents", "MacOS", "Blender"))
            out += sorted(glob.glob(os.path.join(base, "Blender*.app", "Contents", "MacOS", "Blender")), key=_version_key, reverse=True)
    else:
        home = os.path.expanduser("~")
        for pat in ("/opt/blender*/blender", home + "/blender*/blender", home + "/Applications/blender*/blender",
                    home + "/.local/share/blender*/blender"):
            out += sorted(glob.glob(pat), key=_version_key, reverse=True)
        out += ["/snap/bin/blender", "/usr/local/bin/blender", "/usr/bin/blender",
                "/var/lib/flatpak/exports/bin/org.blender.Blender", home + "/.local/share/flatpak/exports/bin/org.blender.Blender"]
    return list(dict.fromkeys(out))


def find(cfg=None, python=None):
    """Returns {"ok", "cmd", "label", "how", "notes"}. cmd + [build.py, "--", args...] runs a build."""
    cfg = cfg or {}
    notes = []
    tried = []
    env, env_name = settings.env("BLENDER")
    if env:
        tried.append((env_name, env))
    conf = str(cfg.get("blender") or "").strip().strip('"')
    if conf:
        tried.append(("config.json", os.path.expanduser(conf)))
    for p in install_folders():
        tried.append(("install folder", p))
    w = shutil.which("blender")
    if w:
        tried.append(("PATH", w))
    for how, path in tried:
        if os.path.isfile(path):
            return {"ok": True, "cmd": [path, "-b", "--factory-startup", "-P"], "label": path, "how": how, "notes": notes}
        if how in ("config.json", "SHEETZERO_BLENDER", "DRAFTWORKS_BLENDER"):
            notes.append("%s points at %s, which does not exist." % (how, path))
    py = python or sys.executable
    try:
        if python is None and importlib.util.find_spec("bpy"):
            return {"ok": True, "cmd": [py], "label": "Python bpy module (%s)" % py, "how": "bpy module", "notes": notes}
    except (ImportError, ValueError):
        pass
    return {"ok": False, "cmd": None, "label": NOT_FOUND, "how": None, "notes": notes}


def build_command(found, spec_path, out_dir, quality="draft", outputs=("stills", "glb"), gpu=True, ffmpeg="ffmpeg"):
    args = found["cmd"] + [BUILD_PY, "--", spec_path, out_dir, "--quality", quality, "--outputs", ",".join(outputs),
                           "--ffmpeg", ffmpeg]
    if not gpu:
        args.append("--no-gpu")
    return args
