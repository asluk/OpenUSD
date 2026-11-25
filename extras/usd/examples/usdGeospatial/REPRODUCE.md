# Reproduce the assessment

## Start with one tracked point

The public fixture generator creates a Y-up water tank, a Z-up metre stage, a reference to the tank, a shared WKT definition, two placement states and a fixed survey grid. All geometry in this exercise can be regenerated from this branch. The first mesh vertex is the control point. The source mesh is never overwritten.

1. Build the example against an installed, imaging-enabled OpenUSD SDK and PROJ. The tested setup used Windows x64, OpenUSD 26.11 with Python 3.10 and Storm, and native PROJ 9.4.1. The Python query used pyproj 3.7.1 / PROJ 9.5.1. Install NumPy, pyproj, netCDF4 and Pillow in the matching USD Python environment. The stock source baseline and SDK version are recorded separately; this run compiled against the installed SDK.
2. Set the standard SDK DLL and Python search paths, including the directory containing the matching Python DLL. Use a developer shell for the native compilation. The example uses a single-configuration CMake generator. In the commands below, run from this package and supply your SDK path.
3. Point USD at the codeless schema and the build directory. Run the harness with an output directory outside the source tree. The native launcher suppresses Windows error dialogs and checks the process exit code. The included offscreen frame recorder currently targets Windows OpenGL.

```powershell
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release "-DCMAKE_PREFIX_PATH=$sdk"
cmake --build build
$runtimePython = (Get-Command python).Source
$env:PATH = "$sdk/bin;$sdk/lib;$(Split-Path $runtimePython);$env:PATH".Replace('/','\')
$env:PYTHONPATH = "$PWD;$sdk/lib/site-packages;$env:PYTHONPATH"
$env:PXR_PLUGINPATH_NAME = "$PWD/schema;$PWD/build"
$env:PROJ_DATA = "$sdk/share/proj"
$env:USDIMAGINGGL_ENGINE_ENABLE_SCENE_INDEX = "1"
python tests/run.py --native build --work run
```

The public result is `run/assessment.json`. Inspect `run/public/paris.usda` and `paris-east.usda` for authored inputs, and the two PNGs for direct Storm output. `ordinary.png` is rendered by a fresh process with the geospatial search path removed. Generated stages are local test fixtures and may reference absolute input paths.

## Follow the code in review order

- [Authored schema](schema/schema.usda), [registered types and Profiles metadata](schema/plugInfo.json). Generate the schematics with the SDK's usdGenSchema. The concrete measurement carrier inherits Xformable. Its authored fields identify an asset, field and domain.
- [Finite point query](reader/placement.py). Find the closest binding, resolve authored samples, form physical ENU offsets on the source datum, apply the fixed working-chart adjustment and convert to the requested Target CRS. [Instance queries](reader/queries.py) and [Cartesian export](reader/export.py) exercise selected derived operations.
- [Hydra plugin](imaging/sceneIndex.cpp). The API schema adapter publishes private imaging context on a directly bound prim. A registered UsdImaging scene index supplies resolved Hydra transforms. The [native evaluator](imaging/placement.cpp) maps an authored local point into the associated WGS 84 geocentric chart. The example uses a reader-selected numeric origin supplied by the host. [Downstream probe](imaging/probe.cpp).
- [Controls and comparisons](tests/run.py) · [authoring](tests/fixtures.py) · [site verification](tests/providers.py) · [reverse audit](audit/findings.md) · [source manifest](audit/authority.json).

## Additional local datasets

For all cases, supply `--originals <directory> --grids <grid-directory>` as well. The [manifest](audit/authority.json) records the exact original inputs. The directory contains the Colorado and France provider CSV/WKT pairs, the original synthetic temperature array, the railway GeoJSON and the supplied Eiffel model. The grids are fr_ign_RAF20.tif, us_noaa_g2018u0.tif and us_nga_egm08_25.tif. Full-data checks are read-only on these inputs. The native control-table executable requires a TIFF-enabled PROJ and the three listed grids. Optionally supply --kit with a compatible local Kit executable to repeat the ordinary USD application readback. Numeric outcomes and limitations are in the [assessment](evidence/assessment.json).

Trimble's Colorado and France control tables and WKT definitions are published under Apache 2.0. The two Joinville local coordinates and their surveyed counterparts come from the provider's building example. The Eiffel model is [(FREE) La tour Eiffel, by SDC PERFORMANCE](https://sketchfab.com/3d-models/free-la-tour-eiffel-8553f94d06e24cb4b0fde1080f281674), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The local visualization changes the asset's apparent size, orientation, placement and lighting. The public figure uses this branch's own authored tank. No third-party dataset is bundled.

## Build the assessment deck

The README is the narrative source. The deck generator reads each level-two section, including its evidence, table or image. `delivery/figures.py` assembles figures from measured output. Set `PRESENTATIONS_SKILL_DIR` to the presentation tooling installation, `DECK_PYTHON` to its Python interpreter, and supply the Artifact Tool Node package. Run `node delivery/deck.mjs`, render the finalized PPTX with the presentation tooling to `delivery/deck-build/final-render`, then run `python delivery/pdf.py`. The downloadable PDF and editable deck are in [delivery/output](delivery/output).
