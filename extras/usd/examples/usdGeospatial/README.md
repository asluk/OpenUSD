# Can a second USD reader put the model in the same place?

## What the proposal lets a reader recover

Two readers built from the proposal recovered the same model placement, including after an author moved it. That matters when a surveyor revises a water main beside a building. A shared picture shows where they lined up yesterday. Preserving the coordinate system lets the next team place the revision. A known physical displacement exposed a publishing mistake both readers shared.

**Evidence.** [Proposed placement and evaluation](https://github.com/Tamrat-B/OpenUSD-proposals/blob/geospatial-crs-proposal/proposals/geospatial_coordinate_reference_systems/README.md#evaluation) · [Acceptance cases fixed before coding](audit/contract.md) · [Assessment deck](delivery/output/Geospatial-USD-proposal-assessment.pdf)

## Move the tank. Keep the survey fixed.

An author moved the tank 80 metres east with an ordinary USD translation. The camera and ground marks stayed fixed. A Hydra scene index read the geospatial stage and supplied transforms to Storm. A Python reader queried a point on the same tank without rendering it.

![Fixed-camera Storm views of an elevated tank before and after an 80 metre eastward move across fixed site marks](evidence/figures/tank-placement.png)

*Caption: Measured shift 80.000 m, tolerance 1 mm. A separate check compared all 163,416 Eiffel vertices at both placements.*

**Evidence.** [Scene index](imaging/sceneIndex.cpp) · [Fixed-camera coordinate check](tests/render_controls.py) · [Measurements](evidence/assessment.json). The rendered tank is an original test asset. At the Paris location all 163,416 Eiffel vertices were also read downstream of Hydra and checked against the Python map on each stage. Maximum difference was below 0.00006 mm. [Model credit and reproduction](REPRODUCE.md)

## What counts as correct?

At the equator and prime meridian, true north follows geocentric +Z and east follows +Y. Start with a point 10 metres forward. Read the point downstream of the filter, change heading on the open stage, then apply an ordinary translation. Both readers must match coordinates known before either ran.

| Author action | Expected XYZ, metres | Hydra and Python |
|---|---|---|
| Start facing north | (0, 0, 10) | Both match |
| Turn east, heading 90° | (0, 10, 0) | Both match |
| Translate 20 m east | (0, 30, 0) | Both match |

**Evidence.** [Analytic control and observer](imaging/probe.cpp) · [Independent reader](reader/placement.py). Coordinates are relative to the ellipsoid surface at the control origin in an Earth-centred Cartesian chart. Each edit produced a downstream transform notification. Midpoint interpolation and a descendant transform reset also matched analytic expectations.

## Two matching readers can share a mistake

Our first edited root layer omitted the original stage units and up axis. Both readers agreed with each other on the result. The known 80 m east displacement exposed the mistake. Preserving the stage conventions fixed the fixture. The proposal already explains the writer's responsibility here.

| Check | What it establishes |
|---|---|
| Known 80 m displacement | Size and direction in the physical frame |
| Same camera and ground marks | Visible change relative to the site |
| Separate ordinary USD export | All 16 meshes rendered identically in this view |

**Evidence.** [Correction and evidence limits](audit/findings.md) · [Ordinary Storm export check](tests/ordinary_view.py). The explicit bake matched all 1,437,000 RGB pixels at default time. An Omniverse application separately read a moving Cartesian export at its two authored samples. That is an application readback of ordinary USD.

## Can a survey team use its own grid?

Trimble supplied the same points in several coordinate systems. The reader used the supplied WKT, including Colorado's site calibration and height conversion. Five comparisons met a 2 cm acceptance distance. The two building controls also exercised model orientation before projection.

| Provider case | Largest measured difference |
|---|---|
| France · 59 points in three target systems | 0.101 mm or less |
| Colorado · five points in two target systems | 0.022 mm or less |
| Joinville building · two oriented offsets | 1.21 mm or less |

**Evidence.** [Control comparison](tests/providers.py) · [Building placement](tests/site_model.py). The native PROJ query and Python query each passed all five table comparisons. The building placement ran through the Python model reader. Some provider values share PROJ lineage. The building check uses the two documented local offsets.

## A reader can recover data without drawing it

The supplied synthetic temperature array has values but lacks the coordinate declarations needed by the proposed CF association. The reader reports that failure. In a separately declared test copy, it recovered all 2,664 values after the field dimensions were transposed, matching each value to its coordinates by dimension name.

![Heatmap of the source synthetic temperature field, with geographic longitude and latitude axes](evidence/figures/measurement.png)

*Caption: Synthetic values with explicitly supplied test coordinates. The original file does not establish a forecast time, physical unit or coordinate reference system.*

**Evidence.** [Association reader](reader/measurements.py) · [Native file and field checks](tests/acceptance.py). A separate GeoTIFF control distinguishes a pixel centre from a sample located at the grid point.

## How an application knows it needs geospatial support

A publisher records a Profiles summary on the entry point. An application opening just the assembly can ask whether it needs geospatial resolution before loading its payload. This run used OpenUSD's ClaimsAPI and profile registry to read that declaration.

| What the publisher supplies | What the consumer can conclude |
|---|---|
| Hard usage, payload unloaded | Geospatial resolution is required |
| Complete claim, empty usage dictionary | No retained geospatial dependency |
| No qualifying claim or hard usage | Dependency is unknown |

**Evidence.** [Proposed dependency declaration](https://github.com/Tamrat-B/OpenUSD-proposals/blob/geospatial-crs-proposal/proposals/geospatial_coordinate_reference_systems/README.md#dependency-declaration-with-profiles) · [Registration](schema/plugInfo.json) · [Unloaded payload test](tests/acceptance.py). The names are proposed identities. Their registration in this example exercises the mechanism.

## Where a reviewer can improve the proposal

The core placement exercise required no new USD field. The railway example raises a narrower question. Its legacy GeoJSON declares EPSG:4326. The text covers RFC 7946 and excludes legacy data in another CRS. Should a reader accept a redundant legacy declaration when coordinate order and height meaning can be established independently?

| Item | Disposition in this run |
|---|---|
| Legacy geographic declaration | Strict reader rejects it. An explicit adaptation illustrates the alternate path. |
| Near-180° sampled orientation | Reader reports uncertainty. Numerical threshold is an implementation choice. |
| Wider Hydra coverage | Other working CRSs, transported instances and shutter intervals need separate imaging proof. |

**Evidence.** [What the implementation assumed, rejected or did not prove](audit/findings.md). Coordinate epochs remain deferred. The proposal leaves room for other evaluation architectures. This example does not establish native Omniverse support.

**Review map.** [Authored schemas](schema/generatedSchema.usda) · [Native placement](imaging/placement.cpp) · [Hydra adapter and scene index](imaging/sceneIndex.cpp) · [Python finite point query](reader/placement.py) · [Reproduce the assessment](REPRODUCE.md) · [Machine-readable results](evidence/assessment.json).

**Source revision.** [Working wording candidate](https://github.com/asluk/OpenUSD-proposals/blob/aluk/geospatial-review-clarifications/proposals/geospatial_coordinate_reference_systems/README.md) at `eca106d49d1563a1fc1502a6a25031188c18504f`. The [source manifest](audit/authority.json) identifies the shared proposal comparator, stock OpenUSD checkout, original inputs and provider sample revision. The candidate is under review.
