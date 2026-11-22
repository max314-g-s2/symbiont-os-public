"""Inside a VM, as root: the stack's files compared or written (phase 07; the T06 plan, 6.2).

Phase 07 runs ``sudo -n python3 -I -c <stacks.BOOT>`` over SSH and sends this module's source and
its data as one JSON object on standard input, so the command line holds no value. The data names
the directories and the files with their modes, owners and contents (the env files carry the
engine's key and the session secret). The script prints one JSON object, path to ``same``,
``differs``, ``written`` or ``error: <what>``, and never a content.

Standard library only; it runs under the VM's Python 3.12 and must not import the installer.
"""

from __future__ import annotations

import json
import os
import stat
import sys
import tempfile


def _state(path: str, want: dict) -> str:
    """``same`` when the file is a regular file with the wanted content, mode and owner."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return "differs"
    if not stat.S_ISREG(st.st_mode):
        return "differs"
    if stat.S_IMODE(st.st_mode) != want["mode"]:
        return "differs"
    if (st.st_uid, st.st_gid) != (want["uid"], want["gid"]):
        return "differs"
    with open(path, encoding="utf-8", errors="replace") as f:
        return "same" if f.read() == want["text"] else "differs"


def _write(path: str, want: dict) -> None:
    directory = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".symbiont.", suffix=".tmp")
    try:
        os.fchmod(fd, want["mode"])
        os.fchown(fd, want["uid"], want["gid"])
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(want["text"])
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    dir_fd = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


def _directory(want: dict, write: bool) -> str:
    path = want["path"]
    try:
        st = os.lstat(path)
        exists = stat.S_ISDIR(st.st_mode)
    except FileNotFoundError:
        exists, st = False, None
    if exists and stat.S_IMODE(st.st_mode) == want["mode"] and st.st_uid == want["uid"]:
        return "same"
    if not write:
        return "differs"
    os.makedirs(path, mode=want["mode"], exist_ok=True)
    os.chmod(path, want["mode"])
    os.chown(path, want["uid"], want["gid"])
    return "written"


def main(data: dict, out=None) -> int:
    out = out or sys.stdout
    write = data.get("mode") == "write"
    results: dict[str, str] = {}
    ok = True
    for want in data.get("dirs", []):
        try:
            results[want["path"]] = _directory(want, write)
        except OSError as exc:
            results[want["path"]] = f"error: {type(exc).__name__}"
            ok = False
    for want in data.get("files", []):
        path = want["path"]
        try:
            state = _state(path, want)
            if state == "differs" and write:
                _write(path, want)
                state = "written"
            results[path] = state
        except OSError as exc:
            results[path] = f"error: {type(exc).__name__}"
            ok = False
    out.write(json.dumps(results, sort_keys=True) + "\n")
    return 0 if ok else 1
