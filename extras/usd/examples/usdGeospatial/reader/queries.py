# Copyright 2026 NVIDIA CORPORATION & AFFILIATES
# Licensed under the terms of the OpenUSD LICENSE.txt file.
import numpy as np
from pxr import Gf, Usd, UsdGeom, Vt
from reader.placement import ECEF, GEO, coordinate_system, direct_bindings, resolve


def affine_chart(prim, time):
    """Exact for a geographic WGS 84 source and geographic working chart."""
    bindings = list(direct_bindings(prim))
    if not bindings or any(
        not coordinate_system(p).equals(GEO, ignore_axis_order=True) for p in bindings
    ):
        raise ValueError(
            "No exact affine geocentric model map established for this chart"
        )
    zero = resolve(prim, (0, 0, 0), ECEF, time)
    basis = np.stack([resolve(prim, np.eye(3)[i], ECEF, time) - zero for i in range(3)])
    matrix = Gf.Matrix4d(1)
    for i, row in enumerate(basis):
        matrix.SetRow3(i, Gf.Vec3d(*row))
    matrix.SetTranslateOnly(Gf.Vec3d(*zero))
    return matrix


def relative_origins(first, second, target, time=Usd.TimeCode.Default()):
    a, b = [resolve(p, (0, 0, 0), target, time) for p in (first, second)]
    return a, b, a - b


def independent_instance(instancer, index, bound_prim, point, time):
    """Transport a directly bound prototype through the occurrence's local matrix.

    Only accepts a directly bound prototype root and geographic working chart.
    """
    ids = instancer.GetProtoIndicesAttr().Get(time)
    targets = instancer.GetPrototypesRel().GetTargets()
    if targets[ids[index]] != bound_prim.GetPath():
        raise ValueError("Expected a directly bound prototype root")
    mask = instancer.ComputeMaskAtTime(time)
    if mask and not mask[index]:
        raise ValueError("Masked instance")
    transforms = instancer.ComputeInstanceTransformsAtTime(
        time,
        time,
        UsdGeom.PointInstancer.ExcludeProtoXform,
        UsdGeom.PointInstancer.IgnoreMask,
    )
    matrix = transforms[index]
    if len(list(direct_bindings(bound_prim))) != 1:
        raise ValueError(
            "Occurrence with nested or storage bindings needs explicit context"
        )
    placed = Gf.Vec3d(*resolve(bound_prim, point, ECEF, time))
    if matrix == Gf.Matrix4d(1):
        return placed
    context = affine_chart(instancer.GetPrim(), time)
    if abs(context.GetDeterminant()) < 1e-12:
        raise ValueError("Noninvertible instancer context")
    return context.Transform(matrix.Transform(context.GetInverse().Transform(placed)))
