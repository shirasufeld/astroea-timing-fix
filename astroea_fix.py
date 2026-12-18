#!/usr/bin/env python3
"""Offline timing fix for one Steam build of AstroEA.exe. See README.md."""

import argparse
import hashlib
import os
from pathlib import Path
import stat
import sys
import tempfile

VERSION = "1.0.1"
SIZE = 119396536
ORIGINAL = "c03e2089d985c9720d8f2dab06dd42a1914d61f12c2a31cf197c00fda3481aef"
PATCHED = "2a9489d332a528aa15d60a326214880c46f236edc25fc15e80c5adf2687f6aff"
RELATIVE = Path("AstroEA/AstroEA/Binaries/Win64/AstroEA.exe")

# x86-64, RVA 0x14D2270. All exits join the existing epilogue at +45.
TIMING = bytes.fromhex(
    "488b4320 "        # mov rax, [rbx+32]     raw query result
    "837b2c02 7523 "   # cmp dword [rbx+44], 2 / jne done
    "488b0d471e9d05 "  # mov rcx, [rip+...]    frequency in Hz
    "ba40420f00 "      # mov edx, 1000000
    "48f7e2 "          # mul rdx               full product in rdx:rax
    "4839ca 7305 "     # cmp rdx, rcx / jae invalid (zero or quotient overflow)
    "48f7f1 eb0a "     # div rcx / jmp done
    "31c0 4531c0 "     # invalid: clear result and query success flag
    "0f1f440000"       # padding
)
# Both edits are build-specific. The first is the precomputed PE checksum.
EDITS = ((0x208, bytes.fromhex("d11f1e07")), (0x14D1870, TIMING))


class Refusal(Exception):
    """A check failed. Never try to guess another build or offset."""


def locate(path):
    path = path.expanduser().absolute()
    if path.is_dir():
        path = path / RELATIVE
    if path.name.lower() != "astroea.exe":
        raise Refusal("Provide the ASTRONEER folder or the full path to AstroEA.exe.")
    return path


def backup_for(path):
    return path.with_name(path.name + ".original-" + ORIGINAL[:8] + ".bak")


def digest(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or path.is_symlink():
        raise Refusal(f"Expected a regular file, not a link or directory: {path}")
    if info.st_size != SIZE:
        raise Refusal(f"Unexpected file size for {path}. Only one build is supported.")
    sha = hashlib.sha256()
    with path.open("rb") as src:
        for chunk in iter(lambda: src.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()


def verify(path, expected):
    if digest(path) != expected:
        raise Refusal(f"SHA-256 mismatch for {path}. Check the game files.")


def copy_synced(source, out, patch=False):
    with source.open("rb") as src:
        for chunk in iter(lambda: src.read(1024 * 1024), b""):
            out.write(chunk)
    if patch:
        for offset, data in EDITS:
            out.seek(offset)
            out.write(data)
    out.flush()
    os.fsync(out.fileno())


def create_backup(target, backup):
    # Exclusive creation prevents overwriting even a broken link.
    out = backup.open("xb")
    try:
        with out:
            copy_synced(target, out)
        verify(backup, ORIGINAL)
    except BaseException:
        # A partial backup would make every later run refuse to continue.
        backup.unlink(missing_ok=True)
        raise


def install(target, backup, current, desired):
    applying = desired == PATCHED
    source = target if applying else backup
    mode = target.stat().st_mode & 0o777
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, prefix=".astroea-",
                                         suffix=".tmp", delete=False) as out:
            temp = Path(out.name)
            copy_synced(source, out, patch=applying)
        verify(temp, desired)
        temp.chmod(mode)
        verify(backup, ORIGINAL)
        verify(target, current)
        os.replace(temp, target)
        temp = None
        verify(target, desired)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def run(action, path):
    target = locate(path)
    backup = backup_for(target)
    current = digest(target)
    print(f"File: {target}\nSHA-256: {current}")
    if current not in (ORIGINAL, PATCHED):
        raise Refusal("Unknown build or modified executable. No compatible patch.")
    original = current == ORIGINAL
    print("State:", "original" if original else "patched")
    try:
        backup.lstat()
    except FileNotFoundError:
        if not original:
            raise Refusal(f"Original backup missing: {backup}. Use Steam verification to recover.")
        if action == "apply":
            create_backup(target, backup)
        else:
            print("Backup: absent (created on apply)")
    else:
        verify(backup, ORIGINAL)
    if backup.exists():
        print(f"Verified backup: {backup}")
    if action == "status":
        return
    desired = PATCHED if action == "apply" else ORIGINAL
    if current == desired:
        print("Already in the requested state. No changes.")
        return
    install(target, backup, current, desired)
    print("Applied and verified." if desired == PATCHED else "Restored and verified.")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Check, patch or restore AstroEA.exe. Close the game before writing.",
        epilog="Applying this unofficial fix invalidates the original digital signature.",
    )
    parser.add_argument("--version", action="version", version=VERSION)
    parser.add_argument("action", choices=("status", "apply", "restore"))
    parser.add_argument("path", type=Path, help="ASTRONEER install folder or AstroEA.exe")
    args = parser.parse_args(argv)
    try:
        run(args.action, args.path)
    except (OSError, Refusal) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
