# Can two tools place Utrecht Centraal the same way?

Two tools built from the OpenUSD geospatial proposal agree on placement. How to report height still needs clarification.

![Buildings from the Hydra scene index over the streets and tracks at Utrecht Centraal](evidence/utrecht.png)

[Read the slides (PDF)](delivery/output/Utrecht.pdf) · [Editable slides](delivery/output/Utrecht.pptx) · [Run the example](REPRODUCE.md) · [Check the measurements](evidence/results.json)

## A street map can hide a 43 m height error

A planner can see which buildings face the station. A surveyor needs to know how high a point on a building sits. Two teams can agree on the street and still disagree about that height.

![OpenStreetMap view of the same station without the buildings](evidence/streets.png)

One source point is 3.126 m above the Dutch national height reference. The same point is 46.478 m above the mathematical surface used by WGS 84, called an ellipsoid.

Keep the number and change its meaning, and the point moves 43.352 m vertically. The map still looks right.

[How the proposal describes height](https://github.com/Tamrat-B/OpenUSD-proposals/blob/geospatial-crs-proposal/proposals/geospatial_coordinate_reference_systems/README.md#reported-height-model)

## The 3D view and the coordinate query agree

The importer converts Dutch coordinates and heights, then writes 51 buildings and their shared geographic anchor into USD. The coordinate reference system (CRS) tells each reader what the anchor’s numbers mean.

![Storm rendering of the placed buildings against a fixed 50 m grid](evidence/original.png)

Hydra, OpenUSD’s imaging framework, passes the placement to the Storm renderer through a scene index. A separate Python reader computes positions without rendering.

Both paths recovered all 17,834 mesh vertices within 0.015 mm of the source conversion. That measures software agreement. PROJ estimates about 1 m accuracy for the conversion itself.

[Scene index](imaging/filter.cpp) · [Placement math](imaging/placement.cpp) · [Coordinate query](reader.py) · [Import](utrecht.py)

## A 20 m edit moves the buildings east

We moved the entire model with an ordinary USD translation. Compare the tall buildings west of the tracks with the street outlines underneath. East is right in both views.

![Original buildings seen from above](evidence/above.png)
![Same map with the model moved 20 m east](evidence/offset.png)

Every vertex moved 20 m east within 1 mm. Editing the open scene and reopening the saved edit gave the same positions. The building geometry and geographic anchor stayed unchanged.

[Same edit in Storm](evidence/shifted.png) · [Checks on both states](tests/city.py)

## A turn exposed a bug in the first implementation

A point starts 10 m north of its anchor. After a quarter turn it sits 10 m east. An ordinary translation then moves it another 20 m east.

| Action | Expected position | Hydra | Coordinate query |
| --- | --- | --- | --- |
| Start | 10 m north | 10 m north | 10 m north |
| Turn 90° clockwise | 10 m east | 10 m east | 10 m east |
| Move 20 m east | 30 m east | 30 m east | 30 m east |

The first filter applied a parent transform twice. The proposal already specified the order. Fixing the filter made both readers match a result we could calculate by hand.

[Evaluation order](https://github.com/Tamrat-B/OpenUSD-proposals/blob/geospatial-crs-proposal/proposals/geospatial_coordinate_reference_systems/README.md#evaluation) · [Control](tests/check.py)

## Can another tool use the coordinates?

An analyst can match building boundaries to the 3D model without opening a viewer. Survey coordinates supplied by Trimble also let us check the conversion tools against expected answers outside Utrecht.

| Comparison | What we checked | Largest difference |
| --- | --- | --- |
| Utrecht | 65,137 boundary coordinates against the mesh | 0.054 mm |
| France | 59 survey points in three target systems | 0.101 mm |
| Colorado | 5 survey points in two site systems | 0.022 mm |
| Joinville | Two points on a rotated building | 1.21 mm |

These figures are rounded up. The Utrecht boundaries come from the same buildings. The survey rows test coordinate conversion and placement separately from Hydra.

[Survey comparisons](tests/sites.py) · [External measurements](measurements.py) · [Other cases and limits](audit/findings.md)

## Profiles tell a reader when placement is required

A tool may need to decide whether it can open a project before loading the buildings. OpenUSD Profiles let the publisher declare that dependency on the assembly.

| What the publisher declares | What a reader can do |
| --- | --- |
| Geospatial placement required | Choose a capable reader before loading the buildings. |
| Complete declaration with no dependency | Use ordinary USD placement for this scope. |
| No declaration | Treat support needs as unknown and check further. |

The test detected the requirement before loading a sample payload. The proposed profile names worked in a local registry. Their adoption remains open.

[Profiles in the proposal](https://github.com/Tamrat-B/OpenUSD-proposals/blob/geospatial-crs-proposal/proposals/geospatial_coordinate_reference_systems/README.md#dependency-declaration-with-profiles) · [Registry and unloaded assembly checks](tests/semantics.py)

## What should a reader report when Z is not height?

In Earth-centred coordinates, the Z axis runs through the poles. Its value alone cannot tell a surveyor how high a point sits above the reference surface.

The proposal says there is no height model. Our reader reports metres for Z and leaves the height reference empty. What should it say about the source of a reference that doesn’t exist?

A small clarification would help. Specify which fields to omit when there is no height axis. Two tools could then report the same meaning as well as the same position.

[Read the audit by requirement](audit/findings.md) · [Expected results fixed before coding](audit/contract.md) · [Repeat the build loop](BUILD_LOOP.md)

---

**Scope and sources.** This example evaluates the [shared proposal](https://github.com/Tamrat-B/OpenUSD-proposals/blob/geospatial-crs-proposal/proposals/geospatial_coordinate_reference_systems/README.md) at `7c512fc`. It covers selected workflows. The [audit](audit/findings.md) distinguishes prototype limits, implementation choices and open wording.

Buildings © [3DBAG by tudelft3d and 3DGI](https://docs.3dbag.nl/en/copyright/), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We reprojected, triangulated and coloured the buildings. The eastward edit is illustrative. Map © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). The map viewer draws the points read back from Hydra over online tiles. Storm renders the separate grid views.
