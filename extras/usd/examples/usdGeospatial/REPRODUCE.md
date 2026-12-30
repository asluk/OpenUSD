# Reproduce the geospatial assessment

The [assessment](README.md) and slides are self-contained. For the interactive map, build the example and run the Utrecht test once. Raw CityJSON, coordinate grids, tile caches and USD outputs are outside Git. The imagery under the model comes from OpenStreetMap as you view it.

## Build and test on Windows

Start in this directory from a Visual Studio x64 developer PowerShell. Use an imaging-enabled OpenUSD SDK with Storm, Python, Profiles and CMake targets available. This branch starts at stock dev `c90657089762f2031ee24a0f253b545c18c53840`. I tested the standalone example against an installed 26.11 SDK, MSVC 14.50, Ninja, Python 3.10 and native PROJ 9.4.1 with TIFF support. The GDAL stack is unnecessary. The example does not modify the parent build.

Use an environment matching the SDK’s Python ABI. Set `USD_ROOT` and `PROJ_ROOT` to installed prefixes (they may be the same). Use the SDK's Python path if it differs from the one below. Avoid mixing PROJ databases. The native executable needs its matching proj.db and DLL. The pyproj wheel supplies a separate PROJ 9.5.1.

```powershell
$ErrorActionPreference = 'Stop'
$example = (Get-Location).Path
$build = "$example/build"
$out = "$build/results"
$grids = "$build/grids"
New-Item -ItemType Directory -Force $grids | Out-Null
$env:PATH = "$env:PROJ_ROOT/bin;$env:USD_ROOT/bin;$env:USD_ROOT/lib;$env:PATH"
$env:PYTHONPATH = "$env:USD_ROOT/lib/site-packages;$example"
$env:PROJ_DATA = "$env:PROJ_ROOT/share/proj;$grids"
$env:PROJ_NETWORK = "OFF"
$env:PXR_PLUGINPATH_NAME = "$example/schema;$build"
$env:HD_ENABLE_SCENE_INDEX_EMULATION = "1"
$env:USDIMAGINGGL_ENGINE_ENABLE_SCENE_INDEX = "1"

python -m pip install numpy==2.2.6 pyproj==3.7.1 mapbox-earcut==2.1.0 tifffile==2025.5.10 netCDF4==1.7.4
cmake -S . -B $build -G Ninja -DCMAKE_BUILD_TYPE=Release "-DCMAKE_PREFIX_PATH=$env:USD_ROOT;$env:PROJ_ROOT"
cmake --build $build --parallel 3
python tests/check.py --build $build --out $out
```

The first run needs no external fixtures. It authors the hand-computable control and exercises the imaging plugin, query, invalid input, time sampling, assembly metadata and raster tests. Run Python without optimization so assertions execute. Treat any nonzero exit as a failed run. The codeless schema is already generated. If regenerating it with usdGenSchema, preserve the capability metadata in [plugInfo.json](schema/plugInfo.json).

## Add buildings and the street map

The [3DBAG query](https://api.3dbag.nl/latest/features/collections/pand/items?bbox=135790,455590,136170,455890&limit=100) selects the station area in the Dutch national grid. See [3DBAG attribution](https://docs.3dbag.nl/en/copyright/) and [PROJ grid sources and individual licences](https://cdn.proj.org/). The public API is versioned as latest. A new snapshot may change the rows or vertex order. Compare its hash with [the recorded inputs](evidence/results.json) before claiming an exact replay. The importer expects a single complete page and LoD 2.2 solids.

```powershell
$city = "$build/city.json"
Invoke-WebRequest -Uri 'https://api.3dbag.nl/latest/features/collections/pand/items?bbox=135790,455590,136170,455890&limit=100' -OutFile $city
foreach ($file in 'nl_nsgi_rdtrans2018.tif','nl_nsgi_nlgeo2018.tif') {
    Invoke-WebRequest -Uri "https://cdn.proj.org/$file" -OutFile "$grids/$file"
}
python tests/check.py --build $build --out $out --grids $grids --city $city
python viewer/view.py $out
```

Storm needs a working OpenGL context. The viewer uses a loopback server and WebGL. Select **Map only**, **Top view** and **3D view**, then toggle **Move 20 m east**. Drag to pan. Stop the server with Ctrl+C. Tiles load from the [standard OSM service](https://operations.osmfoundation.org/policies/tiles/) for the visible view. Use this for individual interactive inspection. Use an appropriate tile service for production. Attribution stays visible.

The map takes its mesh buffers from `original.bin` and `shifted.bin`. The two USDC stages, corresponding Storm PNGs, fresh Cartesian export, numeric comparisons and a GeoJSON association are written under the result directory. The numeric test runs without map access after input retrieval. Never infer vertical accuracy from the displayed overlay.

## Prepare the derived and synthetic inputs

[prepare.py](inputs/prepare.py) runs offline. Choose any of the three options below or combine them in one invocation as shown. Use a new output directory. The example reads the original pages in provider order and writes SHA-256 hashes to `hashes.json`. It exits with an error if a selected assessment input differs from [the published run](evidence/results.json). A new provider snapshot can be useful for a new assessment.

* **Building edges.** Use the original response at `$city` and both Dutch grids from the previous step. The [versioned 3DBAG query](https://api.3dbag.nl/v20261215/features/collections/pand/items?bbox=135790,455590,136170,455890&limit=100) identifies the response version. Availability of older versions can change.
* **Rail and platforms.** Save the two [spoor](https://api.pdok.nl/kadaster/bgt/ogc/v1/collections/spoor/items?bbox=5.102%2C52.086%2C5.118%2C52.095&f=json&limit=1000) pages as `rail-spoor.json` and `rail-spoor2.json` under `$build`. Follow the first response's `rel=next` URL. Save the [platform source](https://api.pdok.nl/kadaster/bgt/ogc/v1/collections/kunstwerkdeel_vlak/items?bbox=5.102%2C52.086%2C5.118%2C52.095&f=json&limit=1000) as `rail-kunstwerkdeel_vlak.json`. For a different snapshot, pass every page in order through the final page without a next link. Raw page timestamps can change. The assessment compares the resulting feature collection.
* **Synthetic temperature.** The reconstructed formula generates all 2,664 values directly from latitude and longitude. No weather dataset is required. The file intentionally lacks a grid mapping. With the versions below, netCDF-C 4.9.3 and HDF5 1.14.6, the resulting file matched the historical fixture byte for byte. Other writers may change the file metadata. [The domain tests](tests/domains.py) generate the declared copy and both synthetic GeoTIFFs.

```powershell
python -m pip install xarray==2025.6.1
$prepared = "$build/prepared"
python inputs/prepare.py --out $prepared --city $city --grids $grids --spoor "$build/rail-spoor.json" "$build/rail-spoor2.json" --platforms "$build/rail-kunstwerkdeel_vlak.json" --temperature
if ($LASTEXITCODE) { throw "Check the source pages, grids and generated hashes" }
$edges = "$prepared/edges.geojson"
$tracks = "$prepared/tracks.geojson"
$climate = "$prepared/synthetic-temperature.nc"
```

For the synthetic input alone, run `python inputs/prepare.py --out build/thermal --temperature`. The other two options are `--city` with `--grids` and `--spoor` with `--platforms`.

## Reproduce additional controls

Append any relevant arguments to the second test invocation. The published result used all five options.

* `--edges boundary.geojson` uses the separately prepared 3DBAG linework in source face order, closed rings, longitude and latitude rounded to ten decimals and ellipsoidal height to four. Without this option the example builds full-precision rings from the source. Both paths exercise the GeoJSON reader. The rounded file explains the small difference in the published comparison.
* `--originals path/to/samples` uses the [proposal samples](https://github.com/Tamrat-B/OpenUSD-proposals/tree/geospatial-crs-proposal/proposals/geospatial_coordinate_reference_systems/samples) from revision `7c512fccde23ff45b5c21ce656ac162c49b93617`. Keep France and Colorado side by side. Download fr_ign_RAF20.tif, us_noaa_g2018u0.tif and us_nga_egm08_25.tif from the same PROJ service into the grid directory. The last supports the assumed-height control.
* `--tracks tracks.geojson` checks the Kadaster / PDOK BGT extract. Retain current L0004 features with status bestaand and no registration end or termination date. Combine 351 train segments (functie trein) and 14 platforms (type perron) without clipping. This fixture asserts the snapshot count. There is no railway input dependency for the 3D workflow.
* `--climate path/to/grid.nc` takes the synthetic temperature fixture with lat, lon and t2m on (lat, lon) and no declared grid mapping. The test rejects the original and authors a declared copy in the opposite dimension order. Values are synthetic.
* `--tower path/to/tower.usdz` uses the Y-up centimetre [Eiffel asset by SDC PERFORMANCE](https://sketchfab.com/3d-models/free-la-tour-eiffel-8553f94d06e24cb4b0fde1080f281674). Preserve its licence and attribution. The assessment includes a rendering of the model. The source asset stays outside this example.

## Read the code or regenerate the assessment

Start at [the shared inputs](schema/schema.usda), [authoring](author.py), [the Python reader](reader.py) and [Hydra placement](imaging/placement.cpp). [The filter](imaging/filter.cpp) supplies matrices to ordinary imaging consumers. [The probe](imaging/readScene.cpp) reads the final scene index. [The tests](tests/check.py) control accepted distances and gather evidence. Compare the [audit](audit/findings.md) with the current proposal before publishing.

## Publish a proposal assessment

The smaller runs above do not publish an assessment. For a complete evaluation, set the input variables below to the corresponding local paths. Use a new results directory for each run. This example includes the seven Trimble WKT and coordinate pairs used for the control comparisons. The two epoch-specific pairs and the Westminster LandXML are outside this test. The other inputs each exercise a separate workflow.

```powershell
python tests/check.py --assessment --build $build --out $out --grids $grids --city $city --edges $edges --tracks $tracks --originals $samples --tower $tower --climate $climate
if ($LASTEXITCODE) { throw "Assessment failed" }
python -m pip install matplotlib
python delivery/figures.py --build $build --results $out --output evidence
if ($LASTEXITCODE) { throw "Evidence rendering failed" }
```

The test records hashes for the input files it uses. The figure script checks the source model's dimensions against the downstream points, renders the Eiffel model and plots recovered field values. The new root layer for the Eiffel camera explicitly carries the stage's unit and up axis. A sublayer cannot supply those root settings.

To refresh the four map figures for an individual review, start `python viewer/view.py $out --headless`. In a second terminal with Chrome and the Node package Playwright available, run `node delivery/capture.mjs build/views`. [The capture script](delivery/capture.mjs) records the viewer's initial, top, shifted top and map-only states at 1280 × 860 with device scale 1.25. It uses live map tiles. Check the credits, placement and usage terms before sharing images. Never run tile capture in automated builds. Copy the reviewed views into `evidence`.

Copy the two Storm PNGs and results.json to evidence alongside those four images. Review the numbers and revise README.md. Its sections supply the slide titles, captions, paragraphs and tables. The deck builder checks the evidence against the text and rejects incomplete runs. Reconcile changes in the proof and the wording before updating the checks. The optional authoring script uses Node, @oai/artifact-tool and the Presentations skill. Set RUNTIME_NODE_MODULES to the runtime modules directory, DECK_SKILL to the skill root and DECK_PYTHON to its Python interpreter with PyMuPDF. Run `node --check delivery/deck.mjs` and then `node delivery/deck.mjs`. The outputs are `delivery/output/Geospatial-assessment.pptx` and `delivery/output/Geospatial-assessment.pdf`. Inspect the renders before publishing. Existing slides and the example itself need none of those presentation tools.
