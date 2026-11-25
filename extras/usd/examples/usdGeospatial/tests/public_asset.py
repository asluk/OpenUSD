# Copyright 2026 NVIDIA CORPORATION & AFFILIATES
# Licensed under the terms of the OpenUSD LICENSE.txt file.
"""Author an asymmetric elevated water tank for the redistributable placement exercise."""
import math
from pxr import Usd, UsdGeom, Gf
from fixtures import mesh


def water_tank(file):
    s = Usd.Stage.CreateNew(str(file))
    root = UsdGeom.Xform.Define(s, "/Tank")
    s.SetDefaultPrim(root.GetPrim())
    UsdGeom.SetStageMetersPerUnit(s, 1)
    UsdGeom.SetStageUpAxis(s, "Y")

    def cylinder(name, start, end, radius, colour, sides=20):
        a, b = Gf.Vec3d(*start), Gf.Vec3d(*end)
        axis = (b - a).GetNormalized()
        seed = Gf.Vec3d.XAxis() if abs(axis[0]) < 0.85 else Gf.Vec3d.ZAxis()
        u = Gf.Cross(axis, seed).GetNormalized() * radius
        v = Gf.Cross(axis, u)
        ring = [
            math.cos(i * 2 * math.pi / sides) * u
            + math.sin(i * 2 * math.pi / sides) * v
            for i in range(sides)
        ]
        vertices = [Gf.Vec3f(base + d) for base in (a, b) for d in ring]
        faces = [
            [i, (i + 1) % sides, (i + 1) % sides + sides, i + sides]
            for i in range(sides)
        ]
        faces.extend([list(reversed(range(sides))), list(range(sides, 2 * sides))])
        item = mesh(s, "/Tank/" + name, vertices, faces)
        item.CreateDisplayColorAttr([colour])

    for i, (x, z) in enumerate([(-25, -25), (25, -25), (25, 25), (-25, 25)]):
        cylinder("Column" + str(i), (x, 0, z), (x, 140, z), 3, (0.30, 0.48, 0.54))
    for i in range(2):
        for j, z in enumerate([-25, 25]):
            cylinder(
                f"Brace{i}_{j}",
                (-25, 18 + 55 * i, z),
                (25, 70 + 55 * i, z),
                1.5,
                (0.62, 0.72, 0.71),
            )
            cylinder(
                f"Cross{i}_{j}",
                (25, 18 + 55 * i, z),
                (-25, 70 + 55 * i, z),
                1.5,
                (0.62, 0.72, 0.71),
            )
    cylinder("Vessel", (0, 135, 0), (0, 221, 0), 42, (0.18, 0.45, 0.54), 48)
    cylinder("Rim", (0, 215, 0), (0, 219, 0), 43, (0.91, 0.66, 0.23), 48)
    cylinder("Outlet", (0, 142, 0), (57, 142, 0), 5, (0.86, 0.51, 0.21))
    cylinder("Downpipe", (57, 142, 0), (57, 3, 0), 5, (0.86, 0.51, 0.21))
    s.GetRootLayer().Save()
