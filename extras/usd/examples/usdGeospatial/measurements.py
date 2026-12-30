# Copyright 2026 NVIDIA Corporation
# Licensed under the terms in LICENSE.txt at https://openusd.org/license.

"""Selected native association profiles. Fail closed on unsupported domains."""

import json
from pathlib import Path

import numpy as np
from pyproj import CRS
from pxr import UsdGeom
from reader import BIND, definition


def association(prim):
    if prim.GetTypeName() != "GeospatialDataSource" or not prim.HasAPI(BIND):
        raise ValueError("Missing carrier or direct CRS binding")
    for key in ("crs:position", "crs:orientation"):
        if prim.GetAttribute(key).HasAuthoredValueOpinion():
            raise ValueError("Placement on measurement")
    if not np.array_equal(UsdGeom.Xformable(prim).GetLocalTransformation(), np.eye(4)):
        raise ValueError("Adjusted domains unsupported")
    asset, fmt, field, domain = [
        prim.GetAttribute("data:" + key).Get()
        for key in ["asset", "format", "field", "coordinateDomain"]
    ]
    if not asset or not asset.resolvedPath or not domain or field is None:
        raise ValueError("Incomplete association")
    return Path(asset.resolvedPath), fmt, field, domain, definition(prim)


def geometry(prim):
    path, fmt, field, domain, crs = association(prim)
    doc = json.loads(path.read_bytes())
    if (
        fmt != "GeoJSON"
        or domain != "geometry"
        or "crs" in doc
        or doc["type"] != "FeatureCollection"
    ):
        raise ValueError("Expected RFC 7946 features")

    def walk(value, idx):
        if not value:
            raise ValueError("Empty geometry")
        if isinstance(value[0], list):
            for i, element in enumerate(value):
                yield from walk(element, idx + (i,))
        else:
            code = {2: 4326, 3: 4979}.get(len(value))
            if not code or not crs.equals(CRS(code), ignore_axis_order=True):
                raise ValueError("Conflicting coordinate reference")
            if not np.isfinite(value).all() or abs(value[1]) > 90:
                raise ValueError("Invalid coordinate")
            yield idx, value

    for i, f in enumerate(doc["features"]):
        g = f["geometry"]
        if g["type"] not in ("LineString", "MultiLineString", "MultiPolygon"):
            raise ValueError("Unsupported geometry")
        for index, coordinate in walk(g["coordinates"], (i,)):
            yield index, coordinate, f["properties"][field] if field else None


def temperature(prim):
    import netCDF4

    path, fmt, field, domain, crs = association(prim)
    if fmt != "CF" or not field:
        raise ValueError("Expected CF variable")
    with netCDF4.Dataset(path) as src:
        var = src[field]
        if getattr(var, "grid_mapping", None) != domain:
            raise ValueError("No declared grid mapping")
        mapping = src[domain]
        if mapping.grid_mapping_name != "latitude_longitude" or not crs.equals(
            CRS.from_wkt(mapping.crs_wkt), ignore_axis_order=True
        ):
            raise ValueError("Unsupported CF mapping")
        roles = {}
        for axis, dim in enumerate(var.dimensions):
            c = src[dim]
            role = (c.standard_name, c.units)
            if c.dimensions != (dim,) or role in roles:
                raise ValueError("Ambiguous coordinates")
            shape = [1] * var.ndim
            shape[axis] = len(c)
            roles[role] = np.broadcast_to(c[:].reshape(shape), var.shape)
        if var.ndim != 2 or len(crs.axis_info) != 2:
            raise ValueError("Expected a horizontal grid")
        return (
            roles["longitude", "degrees_east"],
            roles["latitude", "degrees_north"],
            var[:],
        )


def raster(prim):
    import tifffile

    path, fmt, field, domain, crs = association(prim)
    if (fmt, field, domain) != ("GeoTIFF", "1", "0"):
        raise ValueError("Expected first band and image")
    with tifffile.TiffFile(path) as tif:
        page = tif.pages[0]
        keys = page.geotiff_tags
        if (
            not crs.equals(CRS(int(keys["ProjectedCSTypeGeoKey"])))
            or len(crs.axis_info) != 2
            or page.samplesperpixel != 1
        ):
            raise ValueError("Unsupported raster CRS or bands")
        shift = {1: 0.5, 2: 0}[int(keys["GTRasterTypeGeoKey"])]
        i, j, _, x, y, _ = keys["ModelTiepoint"]
        sx, sy, _ = keys["ModelPixelScale"]
        r, c = np.indices(page.shape)
        return x + (c + shift - i) * sx, y - (r + shift - j) * sy, page.asarray()
