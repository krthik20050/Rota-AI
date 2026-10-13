"""Ensure bundled desktop modules match current source, ignoring build file paths."""

from __future__ import annotations

import argparse
import json
import subprocess
import types
from pathlib import Path

from PyInstaller.archive.readers import CArchiveReader


def fingerprint(code):
    if not isinstance(code, types.CodeType):
        return code
    return (
        code.co_name,
        code.co_argcount,
        code.co_kwonlyargcount,
        code.co_flags,
        code.co_code,
        code.co_names,
        code.co_varnames,
        code.co_freevars,
        code.co_cellvars,
        tuple(fingerprint(item) for item in code.co_consts),
    )


def verify(executable):
    archive = CArchiveReader(str(executable))
    embedded = next(name for name, entry in archive.toc.items() if entry[-1] == "z")
    pyz = archive.open_embedded_archive(embedded)
    changed = subprocess.check_output(["git", "ls-files", "desktop"], text=True).splitlines()
    untracked = subprocess.check_output(
        ["git", "ls-files", "--others", "--exclude-standard", "desktop"], text=True
    ).splitlines()
    matched, missing, mismatched = [], [], []
    for name in sorted(set(changed + untracked)):
        path = Path(name)
        if path.suffix != ".py" or not path.exists() or "tests" in path.parts:
            continue
        module = ".".join(path.with_suffix("").parts[1:])
        if module.endswith(".__init__"):
            module = module.removesuffix(".__init__")
        if module not in pyz.toc:
            missing.append(module)
            continue
        bundled = pyz.extract(module)
        live = compile(
            path.read_text(encoding="utf-8-sig"),
            str(path.resolve()),
            "exec",
            optimize=0,
            dont_inherit=True,
        )
        (matched if fingerprint(live) == fingerprint(bundled) else mismatched).append(module)
    result = {
        "matched_module_count": len(matched),
        "mismatched": mismatched,
        "not_in_this_platform_bundle": missing,
    }
    print(json.dumps(result, indent=2))
    if mismatched or not matched:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("executable", type=Path)
    verify(parser.parse_args().executable)
