# Copyright 2026 NVIDIA Corporation
# Licensed under the terms in LICENSE.txt at https://openusd.org/license.

"""File-backed associations. No extra USD properties for native coordinates."""

import numpy as np
from pxr import Usd, Sdf
from author import definition
from reader import BIND
from measurements import geometry, raster, temperature


def carrier(s, path, fmt, field, domain, code):
    p = s.DefinePrim("/Samples", "GeospatialDataSource")
    p.ApplyAPI(BIND)
    p.GetReferences().AddInternalReference(definition(s, "/Definition", code).GetPath())
    for name, value in dict(
        asset=Sdf.AssetPath(str(path.resolve())),
        format=fmt,
        field=field,
        coordinateDomain=domain,
    ).items():
        p.GetAttribute("data:" + name).Set(value)
    return p


def check(config):
    import netCDF4
    import tifffile
    from pyproj import CRS

    facts = {}
    s = Usd.Stage.CreateInMemory()
    if config.tracks:
        p = carrier(s, config.tracks, "GeoJSON", "", "geometry", 4326)
        samples = list(geometry(p))
        assert len(samples) == 6053 and all(len(c) == 2 for _, c, _ in samples)
        facts["track_and_platform_coordinates_2d"] = len(samples)
    if config.edges:
        s = Usd.Stage.CreateInMemory()
        p = carrier(s, config.edges, "GeoJSON", "building", "geometry", 4979)
        points = list(geometry(p))
        assert len(set(key[0] for key, _, _ in points)) == 52
        assert all(len(c) == 3 and name for _, c, name in points)
        facts["indexed_3d_coordinates"] = len(points)
    for kind, expected in [(1, (105.0, 195.0)), (2, (100.0, 200.0))]:
        s = Usd.Stage.CreateInMemory()
        path = config.out / f"pixel{kind}.tif"
        keys = (1, 1, 0, 3, 1024, 0, 1, 1, 1025, 0, 1, kind, 3072, 0, 1, 32631)
        tifffile.imwrite(
            path,
            np.arange(6, dtype=np.uint16).reshape(2, 3),
            extratags=[
                (34735, "H", 16, keys, False),
                (33550, "d", 3, (10, 10, 0), False),
                (33922, "d", 6, (0, 0, 0, 100, 200, 0), False),
            ],
        )
        x, y, v = raster(carrier(s, path, "GeoTIFF", "1", "0", 32631))
        assert (x[0, 0], y[0, 0]) == expected and v[1, 2] == 5
        facts["area" if kind == 1 else "point"] = expected
    if not config.climate:
        return facts
    s = Usd.Stage.CreateInMemory()
    p = carrier(s, config.climate, "CF", "t2m", "reference", 4326)
    try:
        temperature(p)
    except ValueError as exc:
        assert "No declared" in str(exc)
    else:
        raise AssertionError("Undeclared grid accepted")
    with netCDF4.Dataset(config.climate) as f:
        lat, lon, values = [f[n][:] for n in ("lat", "lon", "t2m")]
    path = config.out / "declared.nc"
    with netCDF4.Dataset(path, "w") as copy:
        for name, coords in [("latitude", lat), ("longitude", lon)]:
            copy.createDimension(name, len(coords))
            var = copy.createVariable(name, "f8", (name,))
            var.standard_name = name
            var.units = "degrees_north" if name == "latitude" else "degrees_east"
            var[:] = coords
        m = copy.createVariable("reference", "i4")
        m.grid_mapping_name = "latitude_longitude"
        m.crs_wkt = CRS(4326).to_wkt()
        field = copy.createVariable("t2m", "f8", ("longitude", "latitude"))
        field.grid_mapping = "reference"
        field[:] = values.T
    p.GetAttribute("data:asset").Set(Sdf.AssetPath(str(path.resolve())))
    x, y, samples = temperature(p)
    assert np.array_equal(x, np.broadcast_to(lon[:, None], samples.shape))
    assert np.array_equal(y, np.broadcast_to(lat, samples.shape))
    assert np.array_equal(samples.T, values)
    facts["declared_cf_values"] = int(samples.size)
    return facts
