# Copyright 2026 NVIDIA CORPORATION & AFFILIATES
# Licensed under the terms of the OpenUSD LICENSE.txt file.
"""Rebuild fixtures, compare native and Python readers, render and verify both images."""
import argparse, json, os, sys
from pathlib import Path
import numpy as np
from acceptance import compare_plugin, evaluate
from fixtures import generate
from public_asset import water_tank
from render import render
from render_controls import verify


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--native", required=True, type=Path)
    cli.add_argument("--work", required=True, type=Path)
    cli.add_argument("--originals", type=Path)
    cli.add_argument("--grids", type=Path)
    cli.add_argument(
        "--kit",
        type=Path,
        help="Optional headless application executable for ordinary USD readback",
    )
    args = cli.parse_args()
    if args.kit and not args.originals:
        cli.error("--kit requires the sampled export from the original-data suite")
    native = args.native.resolve()
    folder = args.work.resolve()
    folder.mkdir(exist_ok=True, parents=True)
    public = folder / "public"
    public.mkdir(exist_ok=True)
    suffix = ".exe" if os.name == "nt" else ""
    probe = native / ("geospatialProbe" + suffix)
    recorder = native / ("geospatialRecord" + suffix)
    water_tank(public / "tank.usda")
    cases = [(public, public / "tank.usda", "authored_tank")]
    if args.originals:
        if not args.grids:
            cli.error("--originals requires --grids")
        cases.append((folder, args.originals.resolve() / "tower.usdz", "eiffel"))
    evidence = {}
    for root, asset, name in cases:
        generate(root, asset)
        evidence[name] = {
            "analytic": compare_plugin(
                root, probe, "control", "/Model/Control", np.array([6378137.0, 0, 0])
            ),
            "same_stage_edits": compare_plugin(
                root,
                probe,
                "paris",
                (root / "mesh.txt").read_text(),
                np.fromstring((root / "origin.txt").read_text(), sep=" "),
            ),
            "fixed_camera_control": verify(root, probe),
        }
        from full_mesh import compare as mesh_comparison

        evidence[name]["terminal_vertices"] = mesh_comparison(root, probe)
        if recorder.is_file():
            render(root, recorder, native)
            evidence[name]["rendered"] = True
    if recorder.is_file():
        from ordinary_view import verify as ordinary

        evidence["ordinary_export"] = ordinary(
            public, recorder, public / "empty-plugins"
        )
        assert evidence["ordinary_export"]["exported_meshes"] > 0
        assert evidence["ordinary_export"]["mean_channel_difference_8bit"] < 1
    from edge_cases import evaluate as edges
    from domains import raster

    evidence["boundaries"] = edges(public, probe)
    evidence["raster"] = raster(public)
    if args.originals:
        evidence["evaluation"] = evaluate(
            argparse.Namespace(
                folder=folder,
                inputs=args.originals.resolve(),
                grids=args.grids.resolve(),
                probe=probe,
            )
        )
    if args.originals:
        from native_providers import evaluate as native_comparison

        evidence["native_provider_queries"] = native_comparison(
            evidence["evaluation"]["providers"],
            args.originals.resolve(),
            args.grids.resolve(),
            native / ("geospatialProject" + suffix),
        )
    from clip_resolution import verify as clip_verify

    evidence["clip_and_time_offset"] = clip_verify(public)
    if args.kit:
        from application import verify as app_verify

        evidence["application_readback"] = app_verify(args.kit.resolve(), folder)
    (folder / "assessment.json").write_text(json.dumps(evidence, indent=2) + "\n")
    print(folder / "assessment.json")


if __name__ == "__main__":
    main()
