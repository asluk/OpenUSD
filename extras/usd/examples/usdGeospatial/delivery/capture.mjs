// Copyright 2026 NVIDIA Corporation
// Licensed under the terms in LICENSE.txt at https://openusd.org/license.

// Capture the four visible views from viewer/view.py --headless.
// One local session. No tile prefetch, archive, or retry loop.
import { mkdir } from "node:fs/promises";
import { join } from "node:path";
import { chromium } from "playwright";

const directory = process.argv[2];
if (!directory) throw Error("Specify a new output directory.");
await mkdir(directory);

const browser = await chromium.launch({ channel: "chrome", headless: true });
try {
  const page = await browser.newPage({
    viewport: { width: 1280, height: 860 },
    deviceScaleFactor: 1.25,
  });
  const loaded = new Set();
  page.on("response", (response) => {
    if (response.ok()) loaded.add(new URL(response.url()).pathname);
  });
  await page.goto("http://127.0.0.1:8079/", { waitUntil: "networkidle" });
  if (!loaded.has("/original.bin") || !loaded.has("/shifted.bin")) {
    throw Error("Missing model buffers. Check the viewer's assessment directory.");
  }

  async function capture(name) {
    await page.waitForLoadState("networkidle");
    await page.waitForFunction(() => {
      const tiles = Array.from(document.querySelectorAll("#tiles img"));
      return !document.querySelector("#err").hidden ||
        (tiles.length && tiles.every((tile) => tile.complete && tile.naturalWidth));
    });
    const error = page.locator("#err");
    if (await error.isVisible()) throw Error(await error.textContent());
    const main = page.locator("main");
    for (const text of ["© OpenStreetMap contributors", "© 3DBAG"]) {
      if (!(await main.getByText(text).isVisible())) throw Error("Missing " + text);
    }
    await main.screenshot({ path: join(directory, name + ".png") });
  }

  await capture("utrecht");
  await page.click("#plan");
  await capture("above");
  await page.check("#east");
  await capture("offset");
  await page.click("#map");
  await capture("streets");
} finally {
  await browser.close();
}
