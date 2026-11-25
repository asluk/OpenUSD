# Requirement coverage for this run

Identifiers follow the frozen proposal. Grouping here describes evidence, not certification.

| Requirements | Executed evidence | Limit |
|---|---|---|
| 1–4, 31 · self-contained CRS, sharing, datum, site grids, WKT text | References to a shared WKT prim; provider geographic, projected, derived and compound WKT; lexical fixed point and preservation of a quoted difference | A strict WKT grammar and exhaustive enumeration normalizer were not qualified. Epochs are deferred. |
| 5–8 · discovery, subtree binding, composition, brought-in data | Reference composition, default prim, nearest binding, nested same-CRS anchor, native instance proxy; value-clip sample selection through a scaled reference time offset | Variant switching and more complex clip compositions remain unverified. |
| 9–15 · origin, offsets, coordinate roles, angles, stage mapping and conformance | Analytic ENU point, slerp, own and child stacks, reset, geographic vs Cartesian results, Y-to-Z writer conversion, corrected stage metadata | Native imaging accepts a narrower source/working-chart set than the independent reader. |
| 16–21 · target, shared answer, query, source preservation, sampling and failure | Direct Storm, terminal query and nonvisual solver; source hash; two defaults, edits, midpoint, held, blocked and ambiguous cases | Nonlinear instance transport and mixed-datum frame certification remain partial. |
| 22–25 · project extent, local detail, accuracy over extent, unaware consumption | Local numeric origin and ordinary metre geometry; large movement tested at sample times; ordinary render of explicit static bake | Finite queries and one static view cannot certify all spatial or temporal extents. |
| 26–27 · dependency declaration and validation | Native profile registry and ClaimsAPI; cold payload read; missing and complete claims; blocked inputs and malformed associations | No full publishing/validation plugin or all-variant assembly maintenance proof. |
| 28–29 · reported operation and reproducibility | Provider operations, accuracy where available, max residuals; predeclared physical acceptance controls; same-source APIs | Same agent and engine family; no independent-author or engine certification. |
| 30 · measurement domains | CF dimension transpose, RFC-style feature/vertex indexing, GeoTIFF PixelIsPoint/PixelIsArea | Time-series CF and expanded grid mappings require more coverage. Original railway adaptation is a declared test assumption. |

[Complete findings](findings.md) · [Executable evidence](../evidence/assessment.json)
