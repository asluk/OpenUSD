# Copyright 2026 NVIDIA CORPORATION & AFFILIATES
# Licensed under the terms of the OpenUSD LICENSE.txt file.
"""Read axis-aligned north-up, EPSG-identified Geographic 2D GeoTIFFs."""
from PIL import Image
from pyproj import CRS
from reader.measurements import association


def samples(carrier):
    path, fmt, field, domain, crs = association(carrier)
    if (
        fmt != "GeoTIFF"
        or not field.isdecimal()
        or not domain.isdecimal()
        or str(int(field)) != field
        or str(int(domain)) != domain
    ):
        raise ValueError("Expected canonical band and IFD indices")
    with Image.open(path) as image:
        image.seek(int(domain))
        band = int(field) - 1
        if not 0 <= band < len(image.getbands()):
            raise ValueError("Unavailable raster band")
        tags = image.tag_v2
        directory = tags[34735]
        keys = {
            key: value
            for key, loc, count, value in zip(*[iter(directory[4:])] * 4)
            if loc == 0 and count == 1
        }
        if keys.get(1024) != 2 or 2048 not in keys or keys.get(1025) not in (1, 2):
            raise ValueError("Unsupported GeoTIFF model or sampling convention")
        if not crs.equals(CRS.from_epsg(keys[2048]), ignore_axis_order=True):
            raise ValueError("GeoTIFF CRS conflict")
        if 34264 in tags or len(tags[33922]) != 6:
            raise ValueError("Rotated or multiple-tiepoint raster unsupported")
        i, j, _, x, y, _ = tags[33922]
        sx, sy, _ = tags[33550]
        offset = 0.5 if keys[1025] == 1 else 0
        channel = image.getchannel(band)
        for row in range(image.height):
            for col in range(image.width):
                yield (row, col), (
                    x + (col + offset - i) * sx,
                    y - (row + offset - j) * sy,
                ), channel.getpixel((col, row))
