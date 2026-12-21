import { chromium } from "playwright";
import fs from "node:fs/promises";

const stores = [
  { id: "0001", name: "Alfafar (Valencia)" },
  { id: "0012", name: "Campanar (Valencia)" },
  { id: "0203", name: "Madrid Sur (Madrid)" }
];

const report = [];
const browser = await chromium.launch({ headless: true });
try {
  for (const store of stores) {
    const page = await browser.newPage({ locale: "es-ES", timezoneId: "Europe/Madrid" });
    const network = [];
    const scripts = new Set();
    page.on("response", async response => {
      const url = response.url();
      let parsed;
      try { parsed = new URL(url); } catch { return; }
      if (!["www.carrefour.es", "static.carrefour.es"].includes(parsed.hostname)) return;
      const headers = response.headers();
      const type = headers["content-type"] || "";
      const entry = {
        url,
        status: response.status(),
        contentType: type,
        contentLength: headers["content-length"] || null
      };
      if (/javascript|ecmascript/i.test(type) && url.includes(".js")) scripts.add(url);
      if (/json/i.test(type)) {
        try {
          const body = await response.text();
          if (body.length <= 200000) {
            const data = JSON.parse(body);
            entry.jsonTopLevelKeys = data && typeof data === "object" ? Object.keys(data).slice(0, 30) : [];
            const sample = JSON.stringify(data).slice(0, 200000);
            entry.productLikeFields = [...new Set((sample.match(/"(?:product|products|offer|offers|flyer|catalog|catalogue|brochure|price|unitPrice|validFrom|validTo|store|salepoint)[A-Za-z0-9_]*"/gi) || []))].slice(0, 40);
          } else entry.jsonSkipped = "body larger than 200 KB";
        } catch { entry.jsonParse = "not parseable"; }
      }
      network.push(entry);
    });
    const consoleErrors = [];
    page.on("pageerror", error => consoleErrors.push(String(error).slice(0, 240)));
    let navigation;
    try {
      const response = await page.goto(`https://www.carrefour.es/${store.id}/folletos.e`, {
        waitUntil: "domcontentloaded",
        timeout: 45000
      });
      navigation = { status: response?.status() ?? null, url: page.url() };
      await page.waitForTimeout(12000);
      const pageInfo = await page.evaluate(() => ({
        title: document.title,
        text: (document.body?.innerText || "").slice(0, 2500),
        links: [...document.querySelectorAll("a[href]")].map(a => a.href).filter(h => /\.pdf($|\?)/i.test(h)).slice(0, 20),
        images: [...document.querySelectorAll("iframe[src], embed[src], object[data]")].map(e => e.src || e.data).slice(0, 20)
      }));
      report.push({ store, navigation, pageInfo, scripts: [...scripts], network, consoleErrors });
    } catch (error) {
      report.push({ store, navigation, error: String(error), scripts: [...scripts], network, consoleErrors });
    }
    await page.close();
  }
} finally {
  await browser.close();
}
await fs.mkdir("artifacts", { recursive: true });
await fs.writeFile("artifacts/carrefour-folletos-js-probe.json", JSON.stringify(report, null, 2));
for (const item of report) {
  console.log(JSON.stringify({
    store: item.store,
    navigation: item.navigation,
    pageText: item.pageInfo?.text?.slice(0, 500),
    pdfLinks: item.pageInfo?.links,
    embedded: item.pageInfo?.images,
    scriptCount: item.scripts?.length,
    network: item.network?.map(n => ({ url: n.url, status: n.status, contentType: n.contentType, jsonTopLevelKeys: n.jsonTopLevelKeys, productLikeFields: n.productLikeFields })),
    errors: item.error || item.consoleErrors
  }, null, 2));
}
