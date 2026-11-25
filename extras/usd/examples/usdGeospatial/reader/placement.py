# Copyright 2026 NVIDIA CORPORATION & AFFILIATES
# Licensed under the terms of the OpenUSD LICENSE.txt file.
"""Finite point resolution in source, working and target coordinate systems."""
from functools import lru_cache
import math
import numpy as np
from pyproj import CRS, Transformer
from pyproj.crs import CompoundCRS
import warnings
from pxr import Gf, Usd, UsdGeom

GEO = CRS.from_epsg(4979)
ECEF = CRS.from_epsg(4978)
BINDING = "GeospatialCRSBindingAPI"


@lru_cache(maxsize=128)
def operation(source, target):
    return Transformer.from_crs(
        source, target, always_xy=True, allow_ballpark=False, only_best=True
    )


def convert(source, target, coord):
    result = np.array(operation(source, target).transform(*coord, errcheck=True))
    if not np.isfinite(result).all():
        raise ValueError("Coordinate operation produced a nonfinite result")
    return result


def coordinate_system(prim):
    token = prim.GetAttribute("crs:wkt").Get()
    if not token or token.lstrip().upper().startswith("COORDINATEMETADATA"):
        raise ValueError("Expected a CRS WKT definition without a coordinate epoch")
    return CRS.from_wkt(token)


def direct_bindings(prim):
    while prim and not prim.IsPseudoRoot():
        if BINDING in prim.GetAppliedSchemas():
            yield prim
        prim = prim.GetParent()


def get_vector(attr, time):
    value = attr.Get(time)
    if value is None or not np.isfinite(value).all():
        raise ValueError("Unavailable placement vector: " + str(attr.GetPath()))
    return tuple(value)


def quaternion(v):
    rotations = [
        (Gf.Vec3d.ZAxis(), -v[0]),
        (Gf.Vec3d.XAxis(), v[1]),
        (Gf.Vec3d.YAxis(), v[2]),
    ]
    a, b, c = [Gf.Rotation(axis, angle).GetQuat() for axis, angle in rotations]
    return a * b * c


def attitude(prim, time):
    attr = prim.GetAttribute("crs:orientation")
    if time.IsDefault() or not attr.GetNumTimeSamples():
        return quaternion(get_vector(attr, time))
    a, b = attr.GetBracketingTimeSamples(time.GetValue())
    left = quaternion(get_vector(attr, a))
    if a == b or prim.GetStage().GetInterpolationType() == Usd.InterpolationTypeHeld:
        return left
    right = quaternion(get_vector(attr, b))
    if abs(Gf.Dot(left, right)) < 1e-14:
        raise ValueError("Ambiguous orientation arc within 1e-14 quaternion dot")
    return Gf.Slerp((time.GetValue() - a) / (b - a), left, right)


def height_model(crs):
    axes = crs.axis_info
    if len(axes) == 2:
        return {
            "heightModel": "gravityRelated",
            "heightReference": "EPSG:3855",
            "heightUnit": "metre" if crs.is_geographic else axes[0].unit_name,
            "heightReferenceSource": "assumed",
        }
    if crs.is_geocentric:
        return {
            "heightModel": "none",
            "heightReference": None,
            "heightUnit": None,
            "heightReferenceSource": "declared",
        }
    vertical = next((sub for sub in crs.sub_crs_list if sub.is_vertical), None)
    return {
        "heightModel": "gravityRelated" if vertical else "ellipsoidal",
        "heightReference": vertical.name if vertical else crs.ellipsoid.name,
        "heightUnit": axes[-1].unit_name,
        "heightReferenceSource": "declared",
    }


@lru_cache(maxsize=64)
def datum_charts(crs):
    horizontal = crs.sub_crs_list[0] if crs.is_compound else crs
    base = horizontal.geodetic_crs
    if base is None:
        raise ValueError("No geodetic datum available")
    # Retain the source datum, ellipsoid and prime meridian. Replace only
    # the coordinate system with geographic degrees/metres or geocentric metres.
    data = base.to_json_dict()
    for key in ("id", "area", "bbox", "scope", "remarks"):
        data.pop(key, None)
    charts = []
    for template in (GEO, ECEF):
        d = template.to_json_dict()
        data.update(type=d["type"], coordinate_system=d["coordinate_system"])
        charts.append(CRS.from_json_dict(data))
    return tuple(charts)


def tangent(lon, lat):
    l, p = np.radians([lon, lat])
    return np.array(
        [
            [-np.sin(l), np.cos(l), 0],
            [-np.sin(p) * np.cos(l), -np.sin(p) * np.sin(l), np.cos(p)],
            [np.cos(p) * np.cos(l), np.cos(p) * np.sin(l), np.sin(p)],
        ]
    )


def resolve(prim, point, target=None, time=Usd.TimeCode.Default()):
    """Resolve a finite point using the source datum and fixed working chart."""
    chain = list(direct_bindings(prim))
    if not chain:
        raise ValueError("No model binding")
    anchor = chain[0]
    if anchor.GetTypeName() == "GeospatialDataSource":
        raise ValueError("A measurement requires its external domain")
    source = coordinate_system(anchor)
    working = coordinate_system(chain[1]) if len(chain) > 1 else source
    stage = prim.GetStage()
    unit = UsdGeom.GetStageMetersPerUnit(stage)
    if not math.isfinite(unit) or unit <= 0:
        raise ValueError("Invalid stage length unit")
    axes = (
        np.eye(3)
        if UsdGeom.GetStageUpAxis(stage) == "Z"
        else np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]])
    )
    pos = np.array(get_vector(anchor.GetAttribute("crs:position"), time))
    if target is None:
        default = stage.GetDefaultPrim()
        if not default or (
            BINDING not in default.GetAppliedSchemas()
            and default.GetTypeName() != "CoordinateReferenceSystem"
        ):
            raise ValueError("No Target CRS selected or supplied by the default prim")
        target = coordinate_system(default)
    if len(source.axis_info) == 2:
        if not (source.is_projected or source.is_geographic):
            raise ValueError("Unsupported horizontal axes")
        warnings.warn("Using EGM2008 height (EPSG:3855)", UserWarning)
        factor = (
            1 if source.is_geographic else source.axis_info[0].unit_conversion_factor
        )
        pos[2] *= factor
        effective = CompoundCRS(
            "Horizontal CRS with EGM2008 height", [source, CRS.from_epsg(3855)]
        )
        if working == source:
            working = effective
        source = effective
    if len(source.axis_info) != 3:
        raise ValueError("Unsupported source dimension")
    geo, cart = datum_charts(source)
    if source.is_geocentric and not np.any(pos[:2]):
        raise ValueError("Undefined geocentric polar meridian")
    llh = convert(source, geo, pos)
    basis = tangent(*llh[:2])
    centre = convert(source, cart, pos)
    local = np.array(point, dtype=float)
    node = prim
    reset = False
    while node != anchor:
        if any(
            node.GetAttribute(n).HasAuthoredValueOpinion()
            for n in ("crs:position", "crs:orientation")
            if node.GetAttribute(n)
        ):
            raise ValueError("Placement authored on inherited-only prim")
        xf = UsdGeom.Xformable(node)
        if xf:
            local = np.array(
                xf.GetLocalTransformation(time).Transform(Gf.Vec3d(*local))
            )
            if xf.GetResetXformStack():
                reset = True
                break
        node = node.GetParent()
    enu = np.array(attitude(anchor, time).Transform(Gf.Vec3d(*(local @ axes * unit))))
    world = centre + enu @ basis
    adjustment = UsdGeom.Xformable(anchor).GetLocalTransformation(time)
    if not reset and adjustment != Gf.Matrix4d(1):
        origin = convert(source, working, pos)
        if working.is_geographic:
            if not working.equals(geo, ignore_axis_order=True):
                raise ValueError("Geographic working chart requires supported datum")
            chart = (world - centre) @ basis.T
        else:
            if len(working.axis_info) != 3:
                raise ValueError("Three dimensional Cartesian working chart required")
            units = np.array([a.unit_conversion_factor for a in working.axis_info])
            chart = (convert(cart, working, world) - origin) * units
        adjusted = (
            np.array(adjustment.Transform(Gf.Vec3d(*(chart @ axes.T / unit))))
            @ axes
            * unit
        )
        world = (
            centre + adjusted @ basis
            if working.is_geographic
            else convert(working, cart, origin + adjusted / units)
        )
    return convert(cart, target, world)


def scene_point(prim, point, origin, time=Usd.TimeCode.Default()):
    ecef = resolve(prim, point, ECEF, time) - origin
    if UsdGeom.GetStageUpAxis(prim.GetStage()) == "Y":
        ecef = ecef[[0, 2, 1]] * [1, 1, -1]
    return ecef / UsdGeom.GetStageMetersPerUnit(prim.GetStage())
