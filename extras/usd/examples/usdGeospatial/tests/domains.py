# Copyright 2026 NVIDIA CORPORATION & AFFILIATES
# Licensed under the terms of the OpenUSD LICENSE.txt file.
from pxr import Usd, Sdf
from PIL import Image, TiffImagePlugin
from pyproj import CRS
from reader.raster import samples
from reader.metadata import normalize


def raster(folder):
    crs = CRS.from_epsg(4326)
    s = Usd.Stage.CreateInMemory()
    p = s.DefinePrim("/Surface", "GeospatialDataSource")
    p.ApplyAPI("GeospatialCRSBindingAPI")
    p.CreateAttribute("crs:wkt", Sdf.ValueTypeNames.Token).Set(normalize(crs.to_wkt()))
    result = {}
    for kind, name, expected in [
        (1, "area", (2.125, 48.875)),
        (2, "point", (2.0, 49.0)),
    ]:
        path = folder / (name + ".tif")
        info = TiffImagePlugin.ImageFileDirectory_v2()
        info[33550] = (0.25, 0.25, 0.0)
        info.tagtype[33550] = 12
        info[33922] = (0.0, 0.0, 0.0, 2.0, 49.0, 0.0)
        info.tagtype[33922] = 12
        info[34735] = (1, 1, 1, 3, 1024, 0, 1, 2, 1025, 0, 1, kind, 2048, 0, 1, 4326)
        info.tagtype[34735] = 3
        img = Image.new("L", (2, 2))
        img.putdata([4, 5, 6, 7])
        img.save(path, tiffinfo=info)
        for key, value in [
            ("asset", Sdf.AssetPath(str(path))),
            ("format", "GeoTIFF"),
            ("field", "1"),
            ("coordinateDomain", "0"),
        ]:
            p.GetAttribute("data:" + key).Set(value)
        data = list(samples(p))
        assert data[0][1] == expected and data[-1][2] == 7
        result[name] = data[0][1]
    return result
