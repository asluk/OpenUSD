# Copyright 2026 NVIDIA CORPORATION & AFFILIATES
# Licensed under the terms of the OpenUSD LICENSE.txt file.
"""Verify the contributed inventory and notices; raw third-party assets stay external."""
from pathlib import Path
import json, re, subprocess

ROOT = Path(__file__).resolve().parents[1]


def files():
    result = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "--", "."],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return [Path(p) for p in sorted(set(result.stdout.splitlines()))]


def check():
    items = files()
    forbidden = {
        ".usdz",
        ".usdc",
        ".geojson",
        ".nc",
        ".csv",
        ".ifc",
        ".tif",
        ".kml",
        ".dll",
        ".exe",
    }
    for path in items:
        if (
            path.suffix.lower() in forbidden
            or "node_modules" in path.parts
            or "deck-build" in path.parts
        ):
            raise AssertionError(
                "Unexpected binary, third-party original or build product: " + str(path)
            )
        if path.suffix in {".py", ".cpp", ".h", ".mjs"} or path.name in (
            "CMakeLists.txt",
            "schema.usda",
        ):
            header = (ROOT / path).read_text(encoding="utf-8-sig")[:1200]
            assert "Copyright" in header and (
                "LICENSE.txt" in header or "openusd.org/license" in header
            ), path
    assert (ROOT / "licenses/Trimble-NOTICE.txt").is_file()
    assert (ROOT / "licenses/Trimble-Apache-2.0.txt").is_file()
    assert all((ROOT / f).is_file() for f in items)
    return len(items)


if __name__ == "__main__":
    print("Contribution inventory:", check(), "files; external originals excluded")
