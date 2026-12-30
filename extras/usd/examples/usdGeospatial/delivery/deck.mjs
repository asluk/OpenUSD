// Copyright 2026 NVIDIA Corporation
// Licensed under the terms in LICENSE.txt at https://openusd.org/license.

// Rebuild from the README. Layout decisions live here, claims live there.
import fs from "node:fs/promises";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath, pathToFileURL } from "node:url";
import { execFileSync } from "node:child_process";

const env = process.env;
const dir = path.dirname(fileURLToPath(import.meta.url));
const root = path.dirname(dir);
const require = createRequire(import.meta.url);
const lib = require.resolve("@oai/artifact-tool", {
  paths: [env.RUNTIME_NODE_MODULES],
});
const { Presentation, PresentationFile, FileBlob } = await import(
  pathToFileURL(lib)
);
const tools = path.join(env.DECK_SKILL, "container_tools");
const { finalizePresentation, makeSpeakerNotesParagraphs } = await import(
  pathToFileURL(path.join(tools, "artifact_tool_utils.mjs"))
);
const { defineLayoutSlot, fillLayoutSlot, addSlideNumber } = await import(
  pathToFileURL(path.join(tools, "native_layout_slots.mjs"))
);
const work = path.join(dir, "tmp"),
  out = path.join(dir, "output");
await fs.mkdir(work, { recursive: true });
await fs.mkdir(out, { recursive: true });
const tmp = await fs.mkdtemp(path.join(work, "proof-"));
console.log(tmp);
const md = (await fs.readFile(path.join(root, "README.md"), "utf8"))
  .replaceAll("\r", "")
  .split("\n---\n")[0];
const sections = md.split(/(?=^#{1,2} )/m).map((section) => {
  const [heading, ...blocks] = section.trim().split(/\n\n+/);
  const tbl = blocks.find((x) => x.startsWith("|"));
  const links = blocks
    .filter((x) => x.startsWith("["))
    .flatMap((x) => Array.from(x.matchAll(/\]\(([^)]+)\)/g), (m) => m[1]));
  const images = Array.from(
    section.matchAll(/!\[([^\]]+)\]\(([^)]+)\)/g),
    (m) => ({ alt: m[1], file: m[2] }),
  );
  const body = blocks.filter((x) => !/^(!|\[|\|)/.test(x));
  const rows = tbl
    ?.split("\n")
    .filter((_, i) => i !== 1)
    .map((s) =>
      s
        .slice(1, -1)
        .split("|")
        .map((x) => x.trim()),
    );
  return { title: heading.replace(/^#+ /, ""), body, images, rows, links };
});
const report = JSON.parse(
  await fs.readFile(path.join(root, "evidence/results.json"), "utf8"),
);
const figures = JSON.parse(
  await fs.readFile(path.join(root, "evidence/figures.json"), "utf8"),
);
const audit = await fs.readFile(path.join(root, "audit/contract.md"), "utf8");
const revision = audit.match(/revision `([0-9a-f]{40})`/)[1].slice(0, 7);
const { verifyAssessment } = await import("./verify.mjs");
verifyAssessment(report, figures, sections);
const deck = Presentation.create({ slideSize: { width: 1280, height: 720 } });
const navy = "#102F40",
  teal = "#006D74",
  ink = "#1C3946",
  grey = "#425F6A",
  white = "#FFFFFF";
function pos(left, top, width, height) {
  return { left, top, width, height };
}
function style(fontSize, bold = false, color = ink) {
  return {
    fontSize: Math.round(fontSize * 0.75) + "pt",
    bold,
    color,
    typeface: "Arial",
    wrap: "square",
    verticalAlignment: "top",
    alignment: "left",
    insets: { top: 0, left: 0, right: 0, bottom: 0 },
    autoFit: "none",
  };
}
const master = deck.masters.add("Geospatial proposal assessment");
function page(name, rect, font, cover = false) {
  const layout = deck.layouts.add(name);
  layout.setParentLayoutId(master.id);
  const title = defineLayoutSlot(layout, {
    name: "Title",
    type: "title",
    index: 0,
    position: rect,
    style: font,
  });
  if (!cover)
    addSlideNumber(layout, {
      position: pos(1200, 664, 44, 32),
      style: style(18, false, grey),
    });
  return { layout, title };
}
const cover = page(
  "Opening",
  pos(52, 95, 468, 260),
  style(56, true, white),
  true,
);
const regular = page("Evidence", pos(55, 40, 1180, 76), style(40, true, navy));
function text(s, name, string, rect, font) {
  const obj = s.shapes.add({
    name,
    geometry: "textbox",
    position: rect,
    fill: "none",
    line: { fill: "none", width: 0 },
  });
  obj.text = string;
  obj.text.style = font;
}
async function picture(s, source, left, top, width) {
  const blob = await fs.readFile(path.join(root, source.file));
  const height = (width * blob.readUInt32BE(20)) / blob.readUInt32BE(16);
  s.images.add({
    blob,
    contentType: "image/png",
    alt: source.alt,
    fit: "contain",
    position: pos(left, top, width, height),
  });
}
const tables = [];
const mapCredit =
  "Buildings © 3DBAG by tudelft3d and 3DGI (CC BY 4.0), reprojected and coloured. Map © OpenStreetMap contributors.";
for (const [i, sec] of sections.entries()) {
  const { title, body, rows, images, links } = sec;
  const page = i === 0 ? cover : regular;
  const s = deck.slides.add({ layoutId: page.layout.id });
  s.background.fill = i === 0 ? navy : white;
  fillLayoutSlot(s, page.title, title);
  const para = (j, x, y, w, h, size = 26, bold = false, color = ink) =>
    text(
      s,
      "Paragraph " + (j + 1),
      body[j],
      pos(x, y, w, h),
      style(size, bold, color),
    );
  if (i === 0) {
    await picture(s, images[0], 535, 128, 720);
    para(0, 55, 378, 450, 242, 25, false, white);
  } else if (images[0]?.file === "evidence/tower.png") {
    await picture(s, images[0], 70, 133, 495);
    para(0, 614, 140, 594, 161, 25);
    para(1, 614, 304, 594, 142, 25);
    para(2, 614, 460, 594, 182, 25, true, teal);
  } else if (images.length === 1) {
    para(0, 56, 128, 1162, 115, 27);
    await picture(s, images[0], 56, 248, 626);
    para(1, 738, 248, 480, 186, 25);
    para(2, 738, 451, 480, 184, 25, true, teal);
  } else if (images.length === 2) {
    para(0, 56, 120, 1160, 82, 25);
    for (const [j, item] of images.entries()) {
      const left = 55 + j * 598;
      text(
        s,
        "Caption " + j,
        item.alt,
        pos(left, 203, 564, 35),
        style(22, true, teal),
      );
      await picture(s, item, left, 243, 556);
    }
    para(1, 56, 572, 1160, 78, 24, true);
  } else if (rows) {
    tables.push(i + 1);
    para(0, 56, 126, 1168, 105, 26);
    const columnWidths =
      rows[0].length === 4
        ? [340, 282, 220, 322]
        : rows[0].length === 3
          ? [215, 680, 269]
          : [468, 696];
    const t = s.tables.add({
      rows: rows.length,
      columns: columnWidths.length,
      left: 56,
      top: 245,
      width: 1164,
      height: 246,
      columnWidths,
      values: rows,
    });
    t.borders.assign({ style: "solid", fill: "#BFCECF", width: 0.7 });
    rows.forEach((row, r) =>
      row.forEach((_, c) => {
        const cell = t.getCell(r, c);
        cell.fill = r ? (r % 2 ? white : "#EAF3F3") : navy;
        cell.text.style = {
          typeface: "Arial",
          fontSize: "17pt",
          bold: !r || !c,
          color: !r ? white : !c ? teal : ink,
          verticalAlignment: "middle",
          insets: 9,
        };
      }),
    );
    para(1, 56, 534, 1160, 119, 25);
  } else {
    para(0, 60, 149, 1090, 129, 30);
    para(1, 60, 320, 1060, 140, 29, true, teal);
    para(2, 60, 499, 1080, 145, 29);
  }
  const image = images[0]?.file;
  const source =
    {
      "evidence/tower.png":
        "Eiffel model by SDC PERFORMANCE / Lambo_SC04 (CC BY 4.0). Axes and units converted. Rendered in Storm.",
      "evidence/temperature.png":
        "Synthetic temperature field plotted from 2,664 sample locations returned by the coordinate reader.",
      "evidence/original.png": mapCredit.split(" Map")[0],
      "evidence/above.png": mapCredit,
      "evidence/utrecht.png": mapCredit,
    }[image] ??
    (links.some((x) => x.endsWith("/samples"))
      ? "Trimble AECO reference samples © 2026 Trimble Inc. (Apache 2.0)."
      : rows?.some((row) => row[0].startsWith("Track"))
        ? "Kadaster / PDOK BGT (CC0), © 3DBAG by tudelft3d and 3DGI (CC BY 4.0) and synthetic GeoTIFF controls."
        : "OpenUSD geospatial proposal " +
          revision +
          "   /   Implementation and test results");
  text(
    s,
    "Sources",
    source,
    pos(55, 665, 1120, 40),
    style(17, false, i ? grey : white),
  );
  const bib = [
    "README.md and evidence/results.json",
    "Proposal revision " + revision + "   " + sections[0].links[0],
    ...links.filter(
      (l) => l !== sections[0].links[0] && !l.startsWith("delivery/output/"),
    ),
  ];
  if (image?.endsWith("tower.png"))
    bib.push("https://creativecommons.org/licenses/by/4.0/");
  if (image?.endsWith("temperature.png")) bib.push("evidence/figures.json");
  if (source.includes("3DBAG"))
    bib.push(
      "https://docs.3dbag.nl/en/copyright/",
      "https://creativecommons.org/licenses/by/4.0/",
    );
  if (source.includes("OpenStreetMap"))
    bib.push("https://www.openstreetmap.org/copyright");
  if (source.includes("Kadaster"))
    bib.push("https://api.pdok.nl/kadaster/bgt/ogc/v1/");
  s.speakerNotes.text = makeSpeakerNotesParagraphs({
    cues: [body.at(-1)],
    sources: bib,
  });
}
const candidatePath = path.join(tmp, "draft.pptx"),
  finalPath = path.join(tmp, "Geospatial-assessment.pptx");
await (await PresentationFile.exportPptx(deck)).save(candidatePath);
await finalizePresentation({
  workspaceDir: root,
  candidatePath,
  finalPath,
  pythonExecutable: env.DECK_PYTHON,
  integrityValidatorPath: path.join(
    tools,
    "inspect_presentation_package_integrity.py",
  ),
  layoutValidatorPath: path.join(
    tools,
    "inspect_presentation_layout_geometry.py",
  ),
  layoutArgs: [
    "--expected-slide-size-emu",
    "12192000,6858000",
    "--validate-bullet-geometry",
    ...tables.flatMap((n) => ["--require-native-table-slide", String(n)]),
  ],
  requiredNativeTableOwnerSlides: tables,
  requiredNativeChartOwnerSlides: [],
  fontPolicy: { basis: "design", families: ["Arial"] },
  verifyArtifactToolImport: true,
  receiptPath: path.join(work, path.basename(tmp) + ".json"),
});
const saved = await PresentationFile.importPptx(await FileBlob.load(finalPath));
for (const [i, slide] of saved.slides.items.entries()) {
  const png = await saved.export({ slide, format: "png", scale: 1.5 });
  await fs.writeFile(
    path.join(tmp, "slide-" + (i + 1) + ".png"),
    new Uint8Array(await png.arrayBuffer()),
  );
}
execFileSync(
  env.DECK_PYTHON,
  [path.join(dir, "export_pdf.py"), tmp, String(sections.length)],
  {
    stdio: "inherit",
  },
);
for (const file of ["Geospatial-assessment.pptx", "Geospatial-assessment.pdf"])
  await fs.copyFile(path.join(tmp, file), path.join(out, file));
