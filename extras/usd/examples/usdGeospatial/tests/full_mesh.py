# Copyright 2026 NVIDIA CORPORATION & AFFILIATES
# Licensed under the terms of the OpenUSD LICENSE.txt file.
import os
import numpy as np
from pxr import Usd, UsdGeom
from native import run
from reader.placement import scene_point


def compare(folder, probe):
    mesh = (folder / "mesh.txt").read_text()
    origin = np.fromstring((folder / "origin.txt").read_text(), sep=" ")
    env = {**os.environ, "USD_GEOSPATIAL_ECEF_ORIGIN": " ".join(map(str, origin))}
    result = []
    for name in ("paris", "paris-east"):
        stage = Usd.Stage.Open(str(folder / (name + ".usda")))
        dump = folder / (name + ".vertices")
        run(
            [
                str(probe),
                str(folder / (name + ".usda")),
                "/Model",
                mesh,
                "--vertices",
                str(dump),
            ],
            env=env,
        )
        total = 0
        worst = 0.0
        meshes = 0
        with dump.open("rb") as stream:
            while line := stream.readline():
                path, count = line.decode().split()
                count = int(count)
                actual = np.frombuffer(stream.read(count * 24), dtype="=f8").reshape(
                    -1, 3
                )
                prim = stage.GetPrimAtPath(path)
                local = np.array(UsdGeom.Mesh(prim).GetPointsAttr().Get(), dtype=float)
                assert len(local) == count
                # Exact affine family of this fixture. Evaluate the entire mesh against a separately
                # derived centred affine map, retaining sub-metre detail on every vertex.
                zero = scene_point(prim, (0, 0, 0), origin)
                basis = np.stack(
                    [scene_point(prim, axis, origin) - zero for axis in np.eye(3)]
                )
                expected = local @ basis + zero
                worst = max(
                    worst, float(np.max(np.linalg.norm(actual - expected, axis=1)))
                )
                total += count
                meshes += 1
        assert total > 0 and worst < 0.001
        result.append(
            dict(stage=name, meshes=meshes, vertices=total, worst_residual_m=worst)
        )
    return result
