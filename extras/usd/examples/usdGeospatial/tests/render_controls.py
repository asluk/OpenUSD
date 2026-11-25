# Copyright 2026 NVIDIA CORPORATION & AFFILIATES
# Licensed under the terms of the OpenUSD LICENSE.txt file.
import math, os
import numpy as np
from pxr import Usd, UsdGeom, Gf
from fixtures import PARIS
from native import run
from reader.placement import scene_point


def verify(folder, probe):
    origin = np.fromstring((folder / "origin.txt").read_text(), sep=" ")
    mesh = (folder / "mesh.txt").read_text()
    env = {**os.environ, "USD_GEOSPATIAL_ECEF_ORIGIN": " ".join(map(str, origin))}
    records = []
    for name in ("paris", "paris-east"):
        file = folder / (name + ".usda")
        response = run([str(probe), str(file), "/Model", mesh, "--read"], env=env)
        native = np.array(list(map(float, response.stdout.strip().split(",")[1:4])))
        s = Usd.Stage.Open(str(file))
        p = s.GetPrimAtPath(mesh)
        v = UsdGeom.Mesh(p).GetPointsAttr().Get()[0]
        python = scene_point(p, v, origin)
        assert np.linalg.norm(native - python) < 0.001
        records.append(
            {"stage": name, "native_m": native.tolist(), "python_m": python.tolist()}
        )
    longitude = math.radians(PARIS[0])
    expected = 80 * np.array([-math.sin(longitude), math.cos(longitude), 0])
    shift = np.subtract(records[1]["native_m"], records[0]["native_m"])
    error = float(np.linalg.norm(shift - expected))
    assert error < 0.001
    return {
        "measurements": records,
        "expected_displacement_ecef_m": expected.tolist(),
        "measured_displacement_ecef_m": shift.tolist(),
        "displacement_error_m": error,
    }
