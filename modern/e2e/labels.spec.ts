// SPDX-License-Identifier: GPL-3.0-or-later
// Element boxes (hit area, selection outline) come from the backend's text
// metrics; the labels the browser draws must stay inside them.
import { expect, test } from "@playwright/test";
import { openProject, SAMPLES, startApp } from "./harness";

for (const file of [SAMPLES[0]!.file, "tests/projects/cov_earthing.gepro"]) {
  test(`labels stay inside their element boxes: ${file}`, async ({ page }) => {
    await startApp(page);
    await openProject(page, file);
    await expect(page.locator(".sch-element text").first()).toBeVisible();
    const overflows = await page.evaluate(() => {
      const out: string[] = [];
      for (const element of document.querySelectorAll<SVGGElement>(".sch-element")) {
        const hit = element.querySelector<SVGRectElement>("rect.sch-hit")!;
        const box = hit.getBoundingClientRect();
        // Screen pixels per drawing unit, to report in drawing units
        const scale = box.width / Number(hit.getAttribute("width"));
        for (const text of element.querySelectorAll<SVGTextElement>("text")) {
          const r = text.getBoundingClientRect();
          const worst = Math.max(r.right - box.right, box.left - r.left, r.bottom - box.bottom, box.top - r.top);
          // Half a drawing unit of slack for anti-aliasing and rounding
          if (r.width && worst / scale > 0.5) out.push(`${text.textContent}: ${(worst / scale).toFixed(2)}`);
        }
      }
      return out;
    });
    expect(overflows).toEqual([]);
  });
}
