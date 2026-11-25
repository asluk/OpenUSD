# Copyright 2026 NVIDIA CORPORATION & AFFILIATES
# Licensed under the terms of the OpenUSD LICENSE.txt file.
"""Association readers. Sample indexing follows declared dimensions."""
from itertools import product
from pathlib import Path
import json
import netCDF4
import numpy as np
from pyproj import CRS
from reader.placement import coordinate_system


def association(carrier):
    if (
        carrier.GetTypeName() != "GeospatialDataSource"
        or "GeospatialCRSBindingAPI" not in carrier.GetAppliedSchemas()
    ):
        raise ValueError("Expected directly bound data carrier")
    for name in ("crs:position", "crs:orientation"):
        if carrier.GetAttribute(name).HasAuthoredValueOpinion():
            raise ValueError("Absolute data may not carry a second model placement")
    asset = carrier.GetAttribute("data:asset").Get()
    if not asset or not asset.resolvedPath:
        raise ValueError("Unresolved external asset")
    fields = [
        carrier.GetAttribute("data:" + n).Get()
        for n in ("format", "field", "coordinateDomain")
    ]
    if any(v is None for v in fields):
        raise ValueError("Missing domain association")
    return Path(asset.resolvedPath), *fields, coordinate_system(carrier)


def cf_samples(carrier):
    path, fmt, field, domain, crs = association(carrier)
    with netCDF4.Dataset(path) as dataset:
        var = dataset.variables[field]
        if fmt != "CF" or not domain or getattr(var, "grid_mapping", None) != domain:
            raise ValueError("Missing or unsupported CF grid mapping association")
        mapping = dataset.variables[domain]
        native = CRS.from_cf({k: mapping.getncattr(k) for k in mapping.ncattrs()})
        if not native.equals(crs, ignore_axis_order=True):
            raise ValueError("Conflicting embedded and bound CRS")
        coords = {}
        names = set(var.dimensions) | set(getattr(var, "coordinates", "").split())
        for name in names.intersection(dataset.variables):
            coord = dataset.variables[name]
            role = getattr(coord, "standard_name", "")
            if role in ("longitude", "latitude", "time"):
                if role in coords or not set(coord.dimensions) <= set(var.dimensions):
                    raise ValueError("Ambiguous coordinate dimensions")
                coords[role] = coord
        if not {"longitude", "latitude"} <= coords.keys():
            raise ValueError("Geographic coordinates not identified")
        for role, allowed in [
            ("longitude", {"degrees_east", "degree_east"}),
            ("latitude", {"degrees_north", "degree_north"}),
        ]:
            if getattr(coords[role], "units", "") not in allowed:
                raise ValueError("Unsupported geographic sample unit")
        values = var[:]
        arrays = {role: c[:] for role, c in coords.items()}
        for idx in np.ndindex(var.shape):
            index = dict(zip(var.dimensions, idx))
            row = {
                role: float(arrays[role][tuple(index[d] for d in c.dimensions)])
                for role, c in coords.items()
            }
            value = values[idx]
            yield tuple(idx), row, None if np.ma.is_masked(value) else float(value)


def railway_vertices(carrier):
    path, fmt, field, domain, crs = association(carrier)
    doc = json.loads(path.read_text(encoding="utf-8-sig"))
    if (
        fmt != "GeoJSON"
        or domain != "geometry"
        or not crs.to_2d().equals(CRS.from_epsg(4326), ignore_axis_order=True)
    ):
        raise ValueError("Unsupported GeoJSON association")
    if "crs" in doc:
        raise ValueError(
            "Legacy GeoJSON CRS member requires explicit format adaptation"
        )
    for feature_idx, feature in enumerate(doc["features"]):
        geom = feature["geometry"]
        depth = {
            "Point": 0,
            "MultiPoint": 1,
            "LineString": 1,
            "MultiLineString": 2,
            "Polygon": 2,
            "MultiPolygon": 3,
        }.get(geom["type"])
        if depth is None:
            raise ValueError("Unsupported geometry type")

        def visit(coords, remaining, index):
            if remaining:
                for i, member in enumerate(coords):
                    yield from visit(member, remaining - 1, index + (i,))
            else:
                if len(coords) not in (2, 3):
                    raise ValueError("Unsupported coordinate dimension")
                yield feature_idx, index, tuple(coords), (
                    feature["properties"][field] if field else None
                )

        yield from visit(geom["coordinates"], depth, ())
