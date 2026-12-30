# Repeating the proposal assessment

**Decide how far the proposal can take a new implementer.** Start the README, slides and any review summary with that assessment. Show which results the text predicts, what could expose a wrong implementation and where a developer still has to choose. Use the datasets as evidence for those conclusions. A new example can improve the explanation without displacing earlier controls.

## Start from the text

1. Pin the shared proposal head, stock OpenUSD source, SDK, external data and grid identities. Check separate proposal branches for changes that could affect expected results. Start from clean stock source. Reuse original inputs, installed tools and neutral delivery utilities. Derive the schemas, readers, fixtures and tests anew.
2. Write a [contract](audit/contract.md) before implementation. Name the person, decision, source, target, time, units, extent, operation, expected answer and physical acceptance distance. Include a hand-checkable answer and a plausible wrong answer. Mark common dependencies between comparators.
3. Implement both a nonvisual query and a native Hydra scene index. Keep computed results out of authored data. For each observable choice trace the requirement and detailed rule. Stop the affected assertion if a decision is missing, label any experimental interpretation and keep the rest running.
4. Read final downstream geometry and observe a mesh change on an open stage. Reopen the saved edit and compare the exact points. Hold camera and landmarks fixed for Storm. Verify source preservation, ordinary export in a fresh process, operation identity, missing inputs, sampling, resets, composition, instances, Profiles with unloaded payloads and measurements. Keep the site, tower and public Utrecht controls.
5. Audit the code back to the text. Give every requirement a disposition, including untested parts. Separate application policy, proposed names, engine behaviour, defects and unresolved wording. A passing implementation must never become its own authority for a schema change.

## Check coverage before publishing

Use [the full assessment command](REPRODUCE.md#publish-a-proposal-assessment) and compare the input hashes against the previous run. Partial demos are useful for development. Publish their results as partial if a case is missing. Preserve the reason for adding, replacing, deferring or dropping a case. Track the files available separately from the files actually consumed.

| Question to keep in view | Evidence to carry forward |
| --- | --- |
| Can someone predict an answer without trusting either reader? | Hand calculation, edit order and a deliberately wrong result. |
| Can a viewer and an analytics tool use the same scene? | Native Hydra scene index and separate query, Eiffel units and orientation, Utrecht vertices, mesh notifications, fixed Storm views, ordinary export. |
| Does the result agree with supplied reference positions? | France and Colorado survey pairs, calibrated site and Joinville offsets. Keep shared conversion dependencies visible. |
| Do positions and measured values keep their meaning? | Height reference and missing grids, 3D building boundaries, 2D public track geometry, GeoTIFF sampling, synthetic temperature grid and an invalid association. |
| Can a tool decide before loading? | Profiles registry, complete and missing declarations, unloaded payload. |
| Which decisions still require authors? | Explicitly separate missing wording, implementation defects, prototype coverage, engine choices and adoption questions. |

## Deliver a reviewable assessment

1. Write each section around a rule, a way to catch a wrong answer, the observed outcome and the limit of that evidence. Keep the overview understandable to people unfamiliar with GIS or USD. Explain the user's task before naming APIs. Let a reviewer reach the supporting data and code from the relevant section.
2. Derive slides from that README. Give each major workflow a visible proof point. Feature the actual Hydra path, survey controls and nonvisual results. Specify which evidence came from which reader. Compare both paths with a separately justified expectation. Distinguish software agreement from physical accuracy.
3. Run [the evidence checks](delivery/verify.mjs) during deck generation. Revisit checks when the proposal, evidence or wording changes. Read the short path from start to finish. Could a reviewer explain what succeeds, which result failed first, what the proposal said and which issue still needs a decision? Check citations, labels, scale, units, readability and every rendered slide.
4. Inspect source layout, links, diffs, licensing, attribution and release scope. Trace each input and output to its source, including generated tests, embedded reference values and map imagery. Commit the preparation scripts and record versions and hashes. Regenerate in a clean directory and check for changes. Verify release scope for the original data, derived results and synthetic fixtures before publishing any evidence. Keep input files, tile caches, builds and private notes out of this example. Commit source, tests and evidence in reviewable groups.
5. Use a dataset-independent run branch such as `aluk/geospatial-YYYYMMDD` with a unique suffix for same-day runs. Use `Geospatial-assessment` for the deck and PDF. Push to the requested fork and verify the remote SHA and artifacts. Changing the stable companion, deleting branches or submitting upstream requires separate direction.
