# Copyright 2026 NVIDIA Corporation
# Licensed under the terms in LICENSE.txt at https://openusd.org/license.

"""Reproduce the controls first, then run the optional data cases."""

import argparse
import ctypes
import json
import os
from pathlib import Path
import subprocess
import sys

if os.name == "nt":
    ctypes.windll.kernel32.SetErrorMode(3)  # Inherit silent DLL failure in children.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
from pxr import Usd
import pyproj
from reader import resolve
from author import project, mesh


def expect_failure(call, reason):
    try:
        call()
    except ValueError as e:
        assert reason in str(e), str(e)
        return
    raise AssertionError("Resolved invalid request")


def native(case, origin, *args, reject=False):
    dest = case.with_suffix(".csv")
    env = dict(os.environ, USD_GEOSPATIAL_ORIGIN=" ".join(map(str, origin)))
    result = subprocess.run(
        [config.build / "readScene", case, dest, *args],
        env=env,
        capture_output=True,
        text=True,
        timeout=90,
    )
    if reject:
        assert result.returncode == 6, (result.returncode, result.stderr)
        return
    if result.returncode:
        raise RuntimeError((result.returncode, result.stderr))
    states, changes = {}, {}
    for line in dest.read_text().splitlines():
        fields = line.split(",")
        if len(fields) == 2:
            changes[fields[0]] = int(fields[1])
        else:
            states.setdefault(int(fields[0]), {}).setdefault(fields[1], []).append(
                [float(x) for x in fields[2:]]
            )
    assert states and all(changes.values()), (states.keys(), changes)
    return states, changes


def check_control(out):
    s, p = project((0.0, 0.0, 0.0))
    tri = [[0, 10, 0], [1, 10, 0], [0, 10, 1]]
    prim = mesh(s, "/Site/Needle", tri, [[0, 1, 2]]).GetPrim()
    op = p.GetAttribute("crs:orientation")
    op.Set((0, 0, 0))
    case = out / "control.usda"
    s.GetRootLayer().Export(str(case))
    origin = np.array([6378137.0, 0.0, 0.0])
    states, changes = native(case, origin, "/Site")
    points = []
    for i, answer in enumerate([[0, 0, 10], [0, 10, 0], [0, 30, 0]]):
        if i == 1:
            op.Set((90, 0, 0))
        if i == 2:
            p.GetAttribute("xformOp:translate").Set((20, 0, 0))
        actual = resolve(prim, tri, 4978)[0] - origin
        downstream = states[i]["/Site/Needle"][0]
        for value in (downstream, actual):
            assert np.linalg.norm(np.array(value) - answer) < 0.001, (value, answer)
        points.append(dict(expected=answer, hydra=downstream, query=actual.tolist()))
    assert changes.keys() == {"heading", "translation"}
    p.GetAttribute("xformOp:translate").Set((0, 0, 0))
    op.Set((350, 0, 0), 1)
    op.Set((10, 0, 0), 3)
    mid = Usd.TimeCode(2)
    assert (
        np.linalg.norm(resolve(prim, tri, 4978, mid)[0] - origin - [0, 0, 10]) < 0.001
    )
    s.GetRootLayer().Export(str(out / "motion.usda"))
    sample, _ = native(out / "motion.usda", origin, "/Site", "2")
    assert np.linalg.norm(np.array(sample[1]["/Site/Needle"][0]) - [0, 0, 10]) < 0.001
    op.Set((170, 0, 0), 3)
    expect_failure(lambda: resolve(prim, tri, 4978, mid), "Ambiguous")
    s.SetInterpolationType(Usd.InterpolationTypeHeld)
    assert np.allclose(
        resolve(prim, tri, 4978, mid), resolve(prim, tri, 4978, Usd.TimeCode(1))
    )
    op.Block()
    expect_failure(lambda: resolve(prim, tri, 4978), "orientation")
    s.GetRootLayer().Export(str(out / "blocked.usda"))
    native(out / "blocked.usda", origin, reject=True)
    return dict(points=points, notifications=changes)


def inventory(config):
    """Separate the original files used by tests from other available samples."""
    import hashlib

    files = {
        key: getattr(config, key)
        for key in ("city", "tracks", "edges", "climate", "tower")
    }
    for site, numbers in (("France", range(1, 5)), ("Colorado", range(1, 4))):
        for number in numbers:
            for suffix in ("WKT2.txt", "Coordinates.csv"):
                (path,) = (config.originals / site).glob(f"{number:02}_*{suffix}")
                files[site + "/" + path.name] = path
    for grid in (
        "fr_ign_RAF20.tif",
        "nl_nsgi_rdtrans2018.tif",
        "nl_nsgi_nlgeo2018.tif",
        "us_nga_egm08_25.tif",
        "us_noaa_g2018u0.tif",
    ):
        files["grids/" + grid] = config.grids / grid
    return {
        name: hashlib.sha256(path.read_bytes()).hexdigest()
        for name, path in files.items()
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for key in (
        "build",
        "out",
        "grids",
        "originals",
        "city",
        "tracks",
        "edges",
        "climate",
        "tower",
    ):
        parser.add_argument("--" + key, type=Path, required=key in ("build", "out"))
    parser.add_argument(
        "--assessment",
        action="store_true",
        help="Require all inputs for a published proposal assessment",
    )
    config = parser.parse_args()
    if config.assessment:
        required = ("grids", "originals", "city", "tracks", "edges", "climate", "tower")
        missing = [f"--{key}" for key in required if not getattr(config, key)]
        if missing:
            parser.error("Incomplete assessment. Missing " + ", ".join(missing))
        if not __debug__:
            parser.error("Assessment requires Python assertions")
    config.out.mkdir(parents=True, exist_ok=True)
    if config.grids:
        pyproj.datadir.append_data_dir(str(config.grids))
    report = {"control": check_control(config.out)}

    def table(source, target, values, key):
        import io

        paths = []
        for suffix, text in [("in", source), ("out", target)]:
            path = config.out / (key + suffix + ".wkt")
            path.write_bytes(text.encode("utf8"))
            paths.append(path)
        stream = io.StringIO()
        np.savetxt(stream, values, fmt="%.17g")
        process = subprocess.run(
            [config.build / "convert", *paths],
            input=stream.getvalue(),
            text=True,
            capture_output=True,
        )
        if process.returncode:
            raise RuntimeError((key, process.returncode, process.stderr[-800:]))
        pipeline = process.stderr.strip().splitlines()[-1]
        report.setdefault("native_last_operation", {})[key] = pipeline
        if key.startswith("Colorado"):
            assert "us_noaa_g2018u0.tif" in pipeline
        if key in ("France1", "France2"):
            assert "fr_ign_RAF20.tif" in pipeline
        if key == "dutch":
            from utrecht import GRIDS

            assert all(name in pipeline for name in GRIDS), pipeline
        return np.loadtxt(io.StringIO(process.stdout), ndmin=2)

    import domains, semantics

    report["semantics"] = semantics.checks(config.out, native)
    report["measurements"] = domains.check(config)
    if config.tower:
        report["tower"] = semantics.tower(config, native)
    if config.originals:
        report["heights"] = semantics.heights()
        import sites

        report["survey"] = sites.run(config.originals, table)
    if config.city:
        import city

        report["utrecht"] = city.run(config, native, table)
    if config.assessment:
        report["assessment"] = {"inputs": inventory(config)}
    print("Completed", list(report))
    (config.out / "results.json").write_bytes(
        (json.dumps(report, indent=2) + "\n").encode()
    )
