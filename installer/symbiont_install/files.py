"""Files that phases render and install on the box (Plan Section 6, rule 2; G17).

A phase renders a template in memory, compares it with the file on disk for ``check()``, and
installs it atomically with an explicit mode. Paths are absolute paths of the box, resolved under
``Host.fs_root`` so that tests work in a scratch tree.
"""

from __future__ import annotations

import os
import stat
from pathlib import Path

from symbiont_install.hw import Host
from symbiont_install.state import atomic_write_text

DIR_MODE = 0o755


def read(host: Host, path: str) -> str | None:
    try:
        return host.path(path).read_text(encoding="utf-8")
    except (FileNotFoundError, NotADirectoryError, IsADirectoryError):
        return None


def same(host: Host, path: str, text: str, mode: int | None = None) -> bool:
    """True if ``path`` is a regular file (not a symlink) with exactly ``text`` (and ``mode``)."""
    target = host.path(path)
    try:
        st = target.lstat()
    except FileNotFoundError:
        return False
    if not stat.S_ISREG(st.st_mode):
        return False
    if mode is not None and stat.S_IMODE(st.st_mode) != mode:
        return False
    return read(host, path) == text


def install(host: Host, path: str, text: str, mode: int) -> bool:
    """Write ``text`` to ``path`` with ``mode`` unless it is already there. Returns True if changed.

    A symlink at ``path`` is replaced by the regular file (``/etc/resolv.conf`` is one on a fresh
    Ubuntu). Missing parent directories are created with mode 0755.
    """
    if same(host, path, text, mode):
        return False
    target = host.path(path)
    target.parent.mkdir(parents=True, exist_ok=True, mode=DIR_MODE)
    if target.is_symlink():
        target.unlink()
    atomic_write_text(target, text, mode)
    return True


def remove(host: Host, path: str) -> bool:
    target = host.path(path)
    if target.is_symlink() or target.exists():
        target.unlink()
        return True
    return False


def move_to_backup(host: Host, path: str, backup_dir: str) -> Path:
    """Move ``path`` into ``backup_dir`` (mode 0700). An identical backup is kept as it is; a
    different one is not overwritten, the new copy gets a numbered name."""
    source = host.path(path)
    backup = host.path(backup_dir)
    backup.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(backup, 0o700)
    dest = backup / source.name
    number = 0
    while dest.exists():
        if dest.read_bytes() == source.read_bytes():
            source.unlink()
            return dest
        number += 1
        dest = backup / f"{source.name}.{number}"
    os.replace(source, dest)
    return dest
