"""Settings read from the environment.

The app was called Draftworks until 10 December 2026. A setting made under the old
name (DRAFTWORKS_BLENDER, DRAFTWORKS_PROJECTS, DRAFTWORKS_PORT) still works; the new
name wins when both are set.
"""
import os


def env(name):
    """Return (value, variable name used) for SHEETZERO_<name>, else DRAFTWORKS_<name>, else ("", "")."""
    for prefix in ("SHEETZERO_", "DRAFTWORKS_"):
        value = (os.environ.get(prefix + name) or "").strip().strip('"')
        if value:
            return value, prefix + name
    return "", ""
