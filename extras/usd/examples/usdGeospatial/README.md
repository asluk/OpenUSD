# Testing the OpenUSD geospatial proposal

An agent built two readers from the proposal. Both placed the models as predicted. One height reporting rule needs clarification.

![A test of the proposed placement rules. Buildings near Utrecht Centraal over OpenStreetMap](evidence/utrecht.png)

[Shared proposal](https://github.com/Tamrat-B/OpenUSD-proposals/blob/geospatial-crs-proposal/proposals/geospatial_coordinate_reference_systems/README.md) · [Slides (PDF)](delivery/output/Geospatial-assessment.pdf) · [Editable slides](delivery/output/Geospatial-assessment.pptx) · [Audit by requirement](audit/findings.md) · [Run the example](REPRODUCE.md)

## Can two teams predict the same result?

A planner opens a model in a 3D view. A surveyor asks for a point’s coordinates without opening the viewer. Both need the same answer, even after someone moves the model.

| What the proposal needs to explain | How we checked |
| --- | --- |
| Which way does an edit move a point? | Calculate the answer by hand, then run both readers. |
| Where does a survey point belong? | Compare with coordinates supplied by Trimble. |
| When should a reader stop? | Remove information needed to locate a measurement. |

We wrote down expected results before coding. A wrong answer could then reveal a defect in the code or an ambiguity in the proposal.

[Expected outcomes](audit/contract.md) · [What the tests establish](audit/findings.md) · [Measured results](evidence/results.json)

## A 90° turn caught a placement error

The proposal places the model first. An ordinary USD translation on the placed model then moves it along the project axes. Turning the model should leave the direction of that adjustment unchanged.

| Action | Expected position | Hydra | Coordinate query |
| --- | --- | --- | --- |
| Start | 10 m north | 10 m north | 10 m north |
| Turn 90° clockwise | 10 m east | 10 m east | 10 m east |
| Move 20 m east | 30 m east | 30 m east | 30 m east |

Our first implementation in Hydra, OpenUSD’s imaging framework, applied a parent transform twice. The proposal specified the order clearly enough to fix the code.

[Evaluation order](https://github.com/Tamrat-B/OpenUSD-proposals/blob/geospatial-crs-proposal/proposals/geospatial_coordinate_reference_systems/README.md#evaluation) · [Control](tests/check.py) · [Native scene index](imaging/filter.cpp) · [Python query](reader.py)

## Does the model keep its size and orientation?

This Eiffel Tower model is 300 centimetres tall with Y pointing up. The scene uses metres with Z pointing up. The author converts the model’s axes and units before geographic placement.

![Storm rendering of the 3 m Eiffel model on a half-metre grid](evidence/tower.png)

A Hydra scene index passes the placement to the Storm renderer. A separate Python reader computes the same points without drawing them.

The model stands upright at 3 m on a 0.5 m grid. Both paths agree on all 163,416 vertices before and after a 20 m eastward edit. The Paris location is illustrative.

[Asset and placement test](tests/semantics.py) · [Measured size](evidence/figures.json) · [Eiffel model by SDC PERFORMANCE](https://sketchfab.com/3d-models/free-la-tour-eiffel-8553f94d06e24cb4b0fde1080f281674)

## The survey points give us an outside check

A coordinate reference system (CRS) tells a tool what the numbers mean. Trimble supplied the same survey points in several systems, including a grid calibrated for a Colorado site.

| Location | Comparison | Largest difference |
| --- | --- | --- |
| France | 59 points in three target systems | 0.101 mm |
| Colorado | 5 points in two target systems | 0.022 mm |
| Joinville | Two offsets on a rotated building | 1.21 mm |

All fell within the 20 mm test tolerance. France and Colorado check coordinate conversion. Joinville checks how the query places points relative to the building. Differences are rounded up.

[Trimble reference data](https://github.com/Tamrat-B/OpenUSD-proposals/tree/geospatial-crs-proposal/proposals/geospatial_coordinate_reference_systems/samples) · [Comparisons by point ID](tests/sites.py)

## Reopening the scene preserves a 20 m move

We moved 51 buildings at Utrecht Centraal 20 m east. Compare the orange roofs just west of the tracks with the street outlines. East is right in both views.

![Original placement](evidence/above.png)
![After moving 20 m east](evidence/offset.png)

Hydra reported the edit on the open scene. Reopening the saved scene gave identical positions for all 17,834 vertices. The local geometry and geographic anchor stayed unchanged.

[Checks on both scenes](tests/city.py) · [Storm before](evidence/original.png) · [Storm after](evidence/shifted.png) · [Map viewer](viewer/view.py)

## A street map can hide a 43 m height error

One point sits 3.126 m above the Dutch national height reference and 46.478 m above the WGS 84 ellipsoid, a mathematical surface used to describe Earth.

![Utrecht buildings as rendered by Storm against a fixed 50 m grid](evidence/original.png)

Mix up those two references and the point moves 43.352 m vertically. Its map position stays the same. The importer converts the heights before writing USD. Storm shows the resulting buildings on a 50 m grid.

Both readers reproduced the conversion within 0.015 mm. The conversion software, PROJ, estimates about 1 m of real-world accuracy.

[Source conversion](utrecht.py) · [Test results](evidence/results.json) · [Map without geometry](evidence/streets.png)

## Every temperature stays at the right location

A temperature grid contains values in rows and columns. The original synthetic grid lacked the declaration needed to connect them to a coordinate system. The reader rejected it.

![Synthetic field plotted at the coordinates recovered by the nonvisual reader](evidence/temperature.png)

We supplied the declaration in a separate copy and swapped the order of the latitude and longitude dimensions.

The reader recovered all 2,664 values at their original locations. The numerical comparison checks every sample, including those that look alike on the heatmap.

[Measurement rules](https://github.com/Tamrat-B/OpenUSD-proposals/blob/geospatial-crs-proposal/proposals/geospatial_coordinate_reference_systems/README.md#external-measurement-association) · [Measurement reader](measurements.py) · [Grid tests](tests/domains.py)

## Where does a measurement belong?

A point on a track may have no height at all. A raster value may represent a whole pixel or a single sample. The reader needs to preserve those distinctions.

| Source | Result |
| --- | --- |
| Track and platform outlines | All 6,053 coordinates stayed two-dimensional. |
| Building boundaries | 65,137 coordinates matched the mesh within 0.054 mm. |
| Raster with 10 m pixels | The centre of the first area pixel lies 5 m east and 5 m south of the point sample. |

The boundary comparison uses two representations of the same buildings. It checks whether the positions survive conversion. The rail and raster checks exercise separate rules.

[GeoJSON and GeoTIFF controls](tests/domains.py) · [Boundary comparison](tests/city.py)

## Profiles let a tool check before loading geometry

A project can reference buildings that a tool has yet to load. OpenUSD Profiles let the publisher declare whether those buildings need geospatial placement.

| What the publisher declares | What the reader can conclude |
| --- | --- |
| Geospatial placement required | Choose a capable reader before loading the buildings. |
| Complete declaration with no dependency | Ordinary USD placement suffices for this scope. |
| No declaration | The need for geospatial support is unknown. |

The test detected the requirement while a sample payload was still unloaded. The proposed names worked in a local registry. Their adoption remains open.

[Dependency declaration](https://github.com/Tamrat-B/OpenUSD-proposals/blob/geospatial-crs-proposal/proposals/geospatial_coordinate_reference_systems/README.md#dependency-declaration-with-profiles) · [Registry and unloaded payload tests](tests/semantics.py)

## What should a reader report when Z is not height?

In Earth-centred coordinates, the Z axis runs through the poles. Its value alone cannot tell a surveyor how high a point sits above a reference surface.

The proposal says there is no height model. Our reader reports metres for Z, leaves the height reference empty and labels its source “declared”. Another reader could omit the source.

The authors could specify which fields apply when there is no height axis. Then two tools could give the surveyor the same explanation as well as the same coordinates.

[Height reporting rules](https://github.com/Tamrat-B/OpenUSD-proposals/blob/geospatial-crs-proposal/proposals/geospatial_coordinate_reference_systems/README.md#reported-height-model) · [Computed results](evidence/results.json) · [Scope and unanswered questions](audit/findings.md)

## What does the proposal still need?

The text gave the implementer enough information to predict placement, check the survey results and reject an incomplete grid. The remaining issues call for different actions.

| Finding | What follows |
| --- | --- |
| Two plausible height reports | Clarify how to report a missing height reference. |
| Proposed Profiles names | Agree who maintains and approves the names. |
| Untested cases | Extend tests for repeated objects that carry their own coordinates and for accuracy between vertices. |

The tests support the placement rules for these workflows. They leave broader coverage unproven. The one wording change we identified concerns the explanation a reader gives the user.

[Requirement-by-requirement findings](audit/findings.md) · [Build loop](BUILD_LOOP.md) · [Evidence checks](delivery/verify.mjs)

---

### How to interpret this assessment

We tested the [shared proposal](https://github.com/Tamrat-B/OpenUSD-proposals/blob/geospatial-crs-proposal/proposals/geospatial_coordinate_reference_systems/README.md) at `7c512fc` with OpenUSD 26.11. For these cases the requirements let us predict correct results, detect an incorrect implementation and identify an ambiguous report. Agreement between two readers alone cannot certify geographic accuracy or coverage of the whole proposal.

The [Hydra plugin](imaging/placement.cpp) handles WGS 84 tangent placement into Earth-centred coordinates. The [query](reader.py) covers additional selected frames. Both rely on the same authored inputs. The importer handles CityJSON and Dutch height conversion. The map displays the geometry recovered from Hydra. A separate [ordinary USD export test](tests/ordinary.py) reopens a derived copy without the geospatial plugin. The [audit](audit/findings.md) names the remaining implementation limits, including independently bound prototypes and continuous accuracy bounds.

**Inputs and attribution.** The run used seven Trimble coordinate and WKT pairs and the Eiffel model. The two epoch-specific pairs and Westminster LandXML are outside this run. See [input hashes](evidence/results.json), [reproduction instructions](REPRODUCE.md) and [the next build loop](BUILD_LOOP.md).

- [Trimble AECO samples](https://github.com/Tamrat-B/OpenUSD-proposals/tree/geospatial-crs-proposal/proposals/geospatial_coordinate_reference_systems/samples) © 2026 Trimble Inc., Apache 2.0. Joinville uses two model offsets.
- [La tour Eiffel](https://sketchfab.com/3d-models/free-la-tour-eiffel-8553f94d06e24cb4b0fde1080f281674) by SDC PERFORMANCE / Lambo_SC04, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We converted the axes and units and rendered the placed model over a grid.
- Buildings © [3DBAG by tudelft3d and 3DGI](https://docs.3dbag.nl/en/copyright/), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We reprojected, triangulated and coloured the buildings. The eastward edit is illustrative. Map © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
- [Kadaster / PDOK BGT](https://api.pdok.nl/kadaster/bgt/ogc/v1/) supplies the 2D tracks and platforms. The temperature field and GeoTIFF controls are synthetic.
