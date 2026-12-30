# Copyright 2026 NVIDIA Corporation
# Licensed under the terms in LICENSE.txt at https://openusd.org/license.

"""Recreate the assessment inputs offline. See REPRODUCE.md for source queries."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

REFERENCE = Path(__file__).resolve().parents[1] / "evidence/results.json"
GRIDS = ("nl_nsgi_rdtrans2018.tif", "nl_nsgi_nlgeo2018.tif")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_features(path, features):
    collection = {"type": "FeatureCollection", "features": features}
    path.write_bytes(
        json.dumps(collection, ensure_ascii=False, separators=(",", ":")).encode()
    )


def rail(pages, platforms):
    """Filter current BGT features without clipping or changing provider order."""
    selected = []
    for collection, files in (("spoor", pages), ("kunstwerkdeel_vlak", platforms)):
        following = None
        for index, path in enumerate(files):
            page = json.loads(path.read_bytes())
            links = {link["rel"]: link["href"] for link in page["links"]}
            if f"/collections/{collection}/items?" not in links["self"]:
                raise ValueError(f"Unexpected BGT collection in {path}")
            if (index and links["self"] != following) or (
                not index and "cursor=" in links["self"]
            ):
                raise ValueError(f"Missing or out-of-order page before {path}")
            following = links.get("next")
            for feature in page["features"]:
                props = feature["properties"]
                if (
                    props["eind_registratie"]
                    or props["termination_date"]
                    or props["status"] != "bestaand"
                    or props["bronhouder"] != "L0004"
                ):
                    continue
                if collection == "spoor":
                    if props["functie"] == "trein":
                        selected.append(feature)
                elif props["type"] == "perron":
                    selected.append(feature)
        if following:
            raise ValueError(f"Missing next page for {collection}: {following}")
    for ids in (
        [f["id"] for f in selected],
        [f["properties"]["lokaal_id"] for f in selected],
    ):
        if not ids or len(ids) != len(set(ids)):
            raise ValueError("Empty selection or duplicate BGT identifiers")
    return selected


def boundaries(city, grids):
    """Close every LoD 2.2 ring, including holes. Retain repeated face edges."""
    import pyproj

    data = json.loads(city.read_bytes())
    if len(data["features"]) != data["numberMatched"]:
        raise ValueError("Expected one complete page of buildings")
    metadata = data["metadata"]
    if not metadata["metadata"]["referenceSystem"].endswith("/7415"):
        raise ValueError("Expected RD New + NAP height (EPSG:7415)")
    transform = metadata["transform"]
    pyproj.network.set_network_enabled(False)
    pyproj.datadir.append_data_dir(str(grids.resolve()))
    project = pyproj.Transformer.from_crs(
        7415, 4979, always_xy=True, allow_ballpark=False, only_best=True
    )
    features = []
    for building in data["features"]:
        xyz = (
            np.asarray(building["vertices"], dtype=float) * transform["scale"]
            + transform["translate"]
        )
        llh = np.column_stack(project.transform(*xyz.T, errcheck=True))
        operation = project.get_last_used_operation().definition
        if not all(name in operation for name in GRIDS):
            raise ValueError(
                f"Expected the two Dutch grid corrections, got {operation}"
            )
        for ident, obj in building["CityObjects"].items():
            for shape in obj.get("geometry", []):
                if shape["lod"] != "2.2":
                    continue
                if shape["type"] != "Solid":
                    raise ValueError(f"Unsupported LoD 2.2 geometry for {ident}")
                rings = []
                for shell in shape["boundaries"]:
                    for face in shell:
                        for indices in face:
                            closed = llh[indices + [indices[0]]]
                            rings.append(
                                [
                                    [round(x, 10), round(y, 10), round(z, 4)]
                                    for x, y, z in closed
                                ]
                            )
                features.append(
                    {
                        "type": "Feature",
                        "id": ident,
                        "properties": {"building": building["id"], "lod": "2.2"},
                        "geometry": {"type": "MultiLineString", "coordinates": rings},
                    }
                )
    return features


def temperature(path):
    """Reconstructed analytic test field. No observations or model inputs."""
    import xarray as xr

    # Compute in float64 before serializing float32. Keep the original endpoints.
    lat = np.linspace(-90, 90, 37)
    lon = np.linspace(0, 357.5, 72)
    values = (
        288 + 20 * np.cos(np.deg2rad(lat[:, None])) + 3 * np.sin(2 * np.deg2rad(lon))
    )
    # Deliberately omit the grid mapping for the reader's negative test.
    ds = xr.Dataset(
        {"t2m": (("lat", "lon"), values.astype("f4"))},
        coords={"lat": lat.astype("f4"), "lon": lon.astype("f4")},
    )
    ds.to_netcdf(path, engine="netcdf4")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out", type=Path, required=True, help="New directory for generated files"
    )
    parser.add_argument("--city", type=Path, help="Complete 3DBAG response")
    parser.add_argument(
        "--grids", type=Path, help="Directory containing the Dutch grids"
    )
    parser.add_argument(
        "--spoor", nargs="+", type=Path, help="BGT spoor pages in order"
    )
    parser.add_argument(
        "--platforms",
        nargs="+",
        type=Path,
        help="BGT kunstwerkdeel_vlak pages in order",
    )
    parser.add_argument(
        "--temperature", action="store_true", help="Generate the synthetic NetCDF"
    )
    args = parser.parse_args()
    if bool(args.city) != bool(args.grids) or bool(args.spoor) != bool(args.platforms):
        parser.error("Supply --city with --grids and --spoor with --platforms")
    if not (args.city or args.spoor or args.temperature):
        parser.error("Choose one or more inputs to prepare")
    expected = json.loads(REFERENCE.read_bytes())["assessment"]["inputs"]
    args.out.mkdir(parents=True, exist_ok=False)
    hashes = {}
    if args.city:
        hashes["city"] = digest(args.city)
        for name in GRIDS:
            hashes["grids/" + name] = digest(args.grids / name)
        edges = args.out / "edges.geojson"
        write_features(edges, boundaries(args.city, args.grids))
        hashes["edges"] = digest(edges)
    if args.spoor:
        for path in args.spoor + args.platforms:
            hashes["page/" + path.name] = digest(path)
        tracks = args.out / "tracks.geojson"
        write_features(tracks, rail(args.spoor, args.platforms))
        hashes["tracks"] = digest(tracks)
    if args.temperature:
        climate = args.out / "synthetic-temperature.nc"
        temperature(climate)
        hashes["climate"] = digest(climate)
    changed = [
        key
        for key, value in hashes.items()
        if key in expected and value != expected[key]
    ]
    report = {"sha256": hashes, "different_from_assessment": changed}
    (args.out / "hashes.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    if changed:
        raise SystemExit(
            "Different snapshot or runtime. Inspect hashes.json for: "
            + ", ".join(changed)
        )
    print("All selected assessment inputs match the recorded hashes.")


if __name__ == "__main__":
    main()
