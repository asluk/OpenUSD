# Copyright 2026 NVIDIA Corporation
# Licensed under the terms in LICENSE.txt at https://openusd.org/license.

"""Finite model queries on a composed stage. Arrays of row vectors."""

from decimal import Decimal
from functools import lru_cache
import math
import re
import warnings

import numpy as np
from pxr import Usd, UsdGeom, UsdProfiles
from pyproj import CRS, Transformer

BIND = "GeospatialCRSBindingAPI"
CAP = "usd.geospatial.crsResolution.v1"
PROFILE = "usd.geospatial.publication.v1"
DEFAULT = Usd.TimeCode.Default()


def normal(text):
    """Preserve quoted strings and decimal values in WKT2 from the writers."""

    def replace(match):
        token = match.group()
        if token.startswith('"'):
            return token
        if token.isspace():
            return ""
        if token[0].isalpha():
            return (
                token.upper()
                if text[match.end() :].lstrip().startswith(("[", "("))
                else token
            )
        if token in "()":
            return "[" if token == "(" else "]"
        n = Decimal(token)
        value = format(n, "f")
        if "." in value:
            value = value.rstrip("0").rstrip(".")
        return value if n else "0"

    return re.sub(
        r'"(?:[^"]|"")*"|\s+|[A-Za-z_]\w*|[()]|[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?',
        replace,
        text,
    )


def definition(p):
    token = p.GetAttribute("crs:wkt").Get()
    if not token or token.upper().startswith("COORDINATEMETADATA"):
        raise ValueError("No supported definition")
    crs = CRS.from_wkt(token)
    if token != normal(token):
        warnings.warn("Non-normal WKT spelling")
    axes = tuple(a.direction for a in crs.axis_info)
    if axes not in (
        ("north", "east", "up"),
        ("east", "north", "up"),
        ("geocentricX", "geocentricY", "geocentricZ"),
        ("north", "east"),
        ("east", "north"),
    ):
        raise ValueError("Unsupported axes")
    return crs


@lru_cache(maxsize=128)
def operation(source, target):
    return Transformer.from_crs(
        source, target, always_xy=True, allow_ballpark=False, only_best=True
    )


def convert(source, target, points):
    points = np.atleast_2d(np.asarray(points, dtype=float))
    if not np.isfinite(points).all():
        raise ValueError("Non-finite coordinates")
    return np.column_stack(
        operation(source, target).transform(*points.T, errcheck=True)
    )


def quaternion(angles):
    h, p, r = np.radians(angles) * 0.5

    def mul(a, b):
        return np.r_[
            a[0] * b[0] - a[1:] @ b[1:],
            a[0] * b[1:] + b[0] * a[1:] + np.cross(a[1:], b[1:]),
        ]

    return mul(
        mul(
            np.array([math.cos(h), 0, 0, -math.sin(h)]),
            np.array([math.cos(p), math.sin(p), 0, 0]),
        ),
        np.array([math.cos(r), 0, math.sin(r), 0]),
    )


def attitude(attr, time):
    def at(t):
        a = attr.Get(t)
        if a is None or not np.isfinite(a).all():
            raise ValueError("Unavailable orientation")
        return quaternion(a)

    stage = attr.GetPrim().GetStage()
    if time.IsDefault() or stage.GetInterpolationType() == Usd.InterpolationTypeHeld:
        return at(time)
    bracket = attr.GetBracketingTimeSamples(time.GetValue())
    if not bracket or bracket[0] == bracket[1]:
        return at(time)
    a, b = bracket
    q, r = at(a), at(b)
    dot = q @ r
    if abs(dot) < 1e-12:
        raise ValueError("Ambiguous half turn within 1e-12 quaternion dot")
    if dot < 0:
        r = -r
    if abs(dot) >= 1.0:
        return q
    angle = math.acos(abs(dot))
    phase = angle * (time.GetValue() - a) / (b - a)
    return (q * math.sin(angle - phase) + r * math.sin(phase)) / math.sin(angle)


def basis(lon, lat):
    if abs(lat) > 90:
        raise ValueError("Invalid latitude")
    l, b = np.radians([lon, lat])
    east = np.array([-np.sin(l), np.cos(l), 0])
    up = np.array([np.cos(b) * np.cos(l), np.cos(b) * np.sin(l), np.sin(b)])
    return np.array([east, np.cross(up, east), up])


def height_info(crs):
    """Computed model result only. A 2D measurement stays two-dimensional."""
    crs = CRS(crs)
    source = "declared"
    if crs.is_geocentric:
        # The table defines heightUnit as the unit of component three.
        # No vertical reference exists. This absence needs explicit wording.
        kind, ref, unit = "none", None, crs.axis_info[2].unit_name
    elif len(crs.axis_info) == 2:
        source, kind, ref = "assumed", "gravityRelated", "EPSG:3855"
        unit = "metre" if crs.is_geographic else crs.axis_info[0].unit_name
    elif crs.is_compound:
        kind, ref = "gravityRelated", crs.sub_crs_list[-1].name
        unit = crs.axis_info[2].unit_name
    else:
        kind, ref = "ellipsoidal", crs.ellipsoid.name
        unit = crs.axis_info[2].unit_name
    return dict(
        heightModel=kind,
        heightReference=ref,
        heightUnit=unit,
        heightReferenceSource=source,
    )


def model_crs(crs):
    if len(crs.axis_info) == 3:
        return crs
    from pyproj.crs import CompoundCRS

    warnings.warn("Assuming EPSG:3855 for model height")
    if not crs.is_geographic and crs.axis_info[0].unit_conversion_factor != 1:
        raise ValueError("Unsupported default vertical units")
    return CompoundCRS("Effective model CRS", components=[crs, CRS(3855)])


def frame(source, position):
    """Construct the source ellipsoid frame without presuming WGS 84."""
    if len(source.axis_info) != 3 or np.shape(position) != (3,):
        raise ValueError("A complete 3D position is required")
    if source.is_geocentric and position[0] == position[1] == 0:
        raise ValueError("No pole meridian")
    geographic = source.geodetic_crs.to_3d()
    if source.is_geocentric:
        if source.to_epsg() != 4978:
            raise ValueError("Unsupported geocentric datum")
        geographic = CRS(4979)
    lon, lat, height = convert(source, geographic, position)[0]
    unit = geographic.axis_info[2].unit_conversion_factor
    e = geographic.ellipsoid
    a, b = e.semi_major_metre, e.semi_minor_metre
    if geographic.prime_meridian.longitude != 0:
        raise ValueError("Non-Greenwich frame unsupported")
    tangent = basis(lon, lat)
    up = tangent[-1]
    radii = np.square([a, a, b])
    center = up * radii / np.linalg.norm(up * np.sqrt(radii)) + up * height * unit
    return geographic, center, tangent


def to_geographic(geo, xyz):
    e = geo.ellipsoid
    a, b = e.semi_major_metre, e.semi_minor_metre
    x, y, z = xyz.T
    radial = np.hypot(x, y)
    beta = np.arctan2(a * z, b * radial)
    lat = np.arctan2(
        z + (a * a / b - b) * np.sin(beta) ** 3,
        radial - (a - b * b / a) * np.cos(beta) ** 3,
    )
    h = (
        radial * np.cos(lat)
        + z * np.sin(lat)
        - np.hypot(a * np.cos(lat), b * np.sin(lat))
    )
    return np.column_stack(
        [
            np.degrees(np.arctan2(y, x)),
            np.degrees(lat),
            h / geo.axis_info[2].unit_conversion_factor,
        ]
    )


def stage_axes(stage):
    m = UsdGeom.GetStageMetersPerUnit(stage)
    if not math.isfinite(m) or m <= 0:
        raise ValueError("Invalid stage units")
    return m * (
        np.eye(3)
        if UsdGeom.GetStageUpAxis(stage) == "Z"
        else np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]])
    )


def apply(points, matrix):
    return points @ matrix[:3, :3] + matrix[3, :3]


def binding(prim):
    while prim and not prim.IsPseudoRoot():
        if prim.HasAPI(BIND):
            return prim
        for name in ("crs:position", "crs:orientation"):
            if prim.GetAttribute(name).HasAuthoredValueOpinion():
                raise ValueError("Placement without direct binding")
        prim = prim.GetParent()
    return None


def resolve(prim, points, target=None, time=DEFAULT):
    stage = prim.GetStage()
    anchor = binding(prim)
    if not anchor or anchor.GetTypeName() == "GeospatialDataSource":
        raise ValueError("Expected model binding")
    if target is None:
        default = stage.GetDefaultPrim()
        if not default or not default.HasAPI(BIND):
            raise ValueError("No Target CRS")
        target = model_crs(definition(default))
    source = model_crs(definition(anchor))
    outer = binding(anchor.GetParent())
    working = model_crs(definition(outer)) if outer else source
    pos = anchor.GetAttribute("crs:position").Get(time)
    geo, origin, enu = frame(source, pos)
    axes = stage_axes(stage)
    local = np.atleast_2d(np.asarray(points, dtype=float))
    reset = False
    while prim != anchor:
        xf = UsdGeom.Xformable(prim)
        if xf:
            local = apply(local, np.array(xf.GetLocalTransformation(time)))
            if xf.GetResetXformStack():
                reset = True
                break
        prim = prim.GetParent()
    q = attitude(anchor.GetAttribute("crs:orientation"), time)
    v = local @ axes
    v += 2 * np.cross(q[1:], np.cross(q[1:], v) + q[0] * v)
    xyz = origin + v @ enu
    adjust = (
        np.eye(4)
        if reset
        else np.array(UsdGeom.Xformable(anchor).GetLocalTransformation(time))
    )
    if working.is_geographic and not working.is_compound:
        if not geo.equals(working, ignore_axis_order=True):
            raise ValueError("Different geographic chart unsupported")
        adjusted = apply(v @ np.linalg.inv(axes), adjust) @ axes
        xyz = origin + adjusted @ enu
        if geo.to_epsg() == 4979 and CRS(target).to_epsg() == 4978:
            return xyz
        return convert(geo, target, to_geographic(geo, xyz))
    if working.is_geographic:
        if np.array_equal(adjust, np.eye(4)):
            return convert(geo, target, to_geographic(geo, xyz))
        raise ValueError("Geographic compound adjustment unavailable")
    w = convert(geo, working, to_geographic(geo, xyz))
    pivot = convert(source, working, pos)[0]
    scale = np.array([a.unit_conversion_factor for a in working.axis_info])
    offsets = (w - pivot) * scale @ np.linalg.inv(axes)
    return convert(working, target, pivot + apply(offsets, adjust) @ axes / scale)


def dependency(root):
    claims = UsdProfiles.ClaimsAPI(root)
    if not claims:
        return "unknown"
    info = claims.GetProfilesInfo()
    if claims.GetCapabilityUsages().get(CAP) == "hard":
        return "required"
    if "capabilityUsages" in info and claims.IsCompatibleWith(PROFILE):
        return "none"
    return "unknown"
