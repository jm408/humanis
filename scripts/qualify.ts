import { chromium } from "@playwright/test";
import { readFile, mkdir, writeFile } from "node:fs/promises";
import { colorizePhotoWithGemini } from "../src/services/gemini.js";
import { parseImage } from "../src/services/image.js";
import { aiErrorDetails } from "../src/services/aiError.js";
const live = process.argv.includes("--live");
if (live && !process.env.GEMINI_API_KEY)
  throw Error("Missing injected Gemini credential");
const dir = "test-results/corpus";
await mkdir(dir, { recursive: true });
const browser = await chromium.launch();
try {
  const page = await browser.newPage();
  const sheet = (await readFile("tests/corpus/synthetic.png")).toString(
    "base64",
  );
  const cases = await page.evaluate(async (data) => {
    const image = new Image();
    image.src = "data:image/png;base64," + data;
    await image.decode();
    const canvas = document.createElement("canvas");
    canvas.width = image.width / 2;
    canvas.height = image.height / 2;
    return [0, 1, 2, 3].map((i) => {
      const w = canvas.width,
        h = canvas.height;
      canvas
        .getContext("2d")!
        .drawImage(
          image,
          (i % 2) * w,
          ((i - (i % 2)) / 2) * h,
          w,
          h,
          0,
          0,
          w,
          h,
        );
      return canvas.toDataURL();
    });
  }, sheet);
  const report = [];
  for (const [i, imageBase64] of cases.entries()) {
    const name = ["portrait", "group", "colour", "phone"][i];
    await writeFile(
      dir + "/" + name + ".png",
      Buffer.from(parseImage(imageBase64).data, "base64"),
    );
    if (!live) {
      console.log(name, "input only");
      continue;
    }
    const start = performance.now();
    try {
      const result = parseImage(await colorizePhotoWithGemini({ imageBase64 }));
      await writeFile(
        dir + "/" + name + "-output." + result.mimeType.split("/")[1],
        Buffer.from(result.data, "base64"),
      );
      report.push({
        name,
        ms: Math.round(performance.now() - start),
        status: "review required",
      });
    } catch (error) {
      report.push({
        name,
        ms: Math.round(performance.now() - start),
        status: aiErrorDetails(error).code,
      });
    }
    await writeFile(dir + "/results.json", JSON.stringify(report, null, 2));
  }
} finally {
  await browser.close();
}
