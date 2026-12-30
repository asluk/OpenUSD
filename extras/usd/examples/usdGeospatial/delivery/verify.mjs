// Copyright 2026 NVIDIA Corporation
// Licensed under the terms in LICENSE.txt at https://openusd.org/license.

// A new dataset may add evidence. It must not silently replace an older check.
import assert from "node:assert/strict";

export function verifyAssessment(report, figures, sections) {
  const {
    assessment,
    control,
    measurements,
    semantics,
    heights,
    survey,
    tower,
    utrecht,
  } = report;
  assert(
    assessment?.inputs,
    "Run tests/check.py --assessment before publishing",
  );
  const files = Object.keys(assessment.inputs);
  for (const key of ["city", "tracks", "edges", "climate", "tower"])
    assert(files.includes(key), "Missing input " + key);
  for (const [region, count] of [
    ["France", 8],
    ["Colorado", 6],
  ])
    assert.equal(
      files.filter((x) => x.startsWith(region + "/")).length,
      count,
      region,
    );

  // Check the actual slide material. A link to an audit does not count as coverage.
  const blocks = sections.map(({ title, body, rows }) =>
    [title, ...body, ...(rows || []).flat()].join(" "),
  );
  const count = (n) => n.toLocaleString("en-US");
  function requireTogether(...terms) {
    assert(
      blocks.some((block) =>
        terms.every((term) => block.includes(String(term))),
      ),
      "Review missing or stale proof: " + terms.join(", "),
    );
  }
  for (const { title, body, images, rows } of sections) {
    const cover = sections[0].title === title;
    const expected = cover ? 1 : rows || images.length === 2 ? 2 : 3;
    assert.equal(body.length, expected, "Unplaced paragraphs in " + title);
    assert(
      images.length <= 2 && !(rows && images.length),
      "Check layout for " + title,
    );
  }
  assert(/proposal/i.test(sections[0].title));
  assert(!/utrecht|eiffel/i.test(sections[0].title));
  requireTogether("Hydra", "30 m east", "twice");
  for (const result of control.points)
    for (const observed of [result.query, result.hydra])
      assert(
        result.expected.every((v, i) => Math.abs(observed[i] - v) < 0.001),
      );
  assert(control.notifications.heading && control.notifications.translation);
  requireTogether(
    "Eiffel",
    count(tower.points),
    Math.round(figures.tower.height_m) + " m",
  );
  assert(figures.tower.shift_max_error_m < 0.001);
  for (const c of tower.cases) assert(c.max_m < 0.02);
  const limit = (metres) => Math.ceil(metres * 1e6) / 1000 + " mm";
  for (const [site, n] of [
    ["France", 3],
    ["Colorado", 2],
  ]) {
    const cases = Array.from(
      { length: n },
      (_, i) => survey[site + (i + (site === "France" ? 1 : 2))],
    );
    const worst = Math.max(
      ...cases.flatMap((c) => [c.query.max_m, c.native.max_m]),
    );
    assert(worst < 0.02);
    requireTogether(site, cases[0].count + " points", limit(worst));
  }
  requireTogether(
    "Joinville",
    Math.ceil(survey.Joinville.max_m * 1e5) / 100 + " mm",
  );
  requireTogether(
    "Hydra",
    utrecht.buildings + " buildings",
    count(utrecht.used_vertices),
  );
  assert(
    utrecht.mesh_notifications.translation &&
      utrecht.edited_vs_reopened.max_m === 0,
  );
  assert(Math.abs(utrecht.mean_edit_enu_m[0] - 20) < 0.001);
  const max = Math.max(
    ...Object.values(utrecht.comparisons).flatMap((c) => [
      c.hydra.max_m,
      c.python.max_m,
    ]),
  );
  requireTogether(
    utrecht.wrong_height_distance_m.toFixed(3) + " m",
    limit(max),
    Math.round(utrecht.accuracy_m) + " m",
  );
  requireTogether(
    "temperature",
    count(measurements.declared_cf_values),
    "rejected",
  );
  assert.equal(figures.temperature.samples, measurements.declared_cf_values);
  requireTogether(
    "Track",
    count(measurements.track_and_platform_coordinates_2d),
    "two-dimensional",
  );
  assert.equal(utrecht.edges.matched, measurements.indexed_3d_coordinates);
  requireTogether(
    count(utrecht.edges.matched),
    limit(utrecht.edges.delta.max_m),
  );
  const [x, y] = measurements.point;
  requireTogether(
    "Raster",
    measurements.area[0] - x + " m east",
    y - measurements.area[1] + " m south",
  );
  assert.deepEqual(semantics.profiles, [
    "required while unloaded",
    "unknown",
    "none",
  ]);
  requireTogether("Profiles", "unloaded", "unknown");
  assert.equal(heights["4978"].heightModel, "none");
  requireTogether("height reference", "declared", "omit");
  requireTogether("Untested cases", "Clarify", "Profiles");
}
