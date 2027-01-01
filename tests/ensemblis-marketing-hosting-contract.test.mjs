import test from "node:test";
import assert from "node:assert/strict";
import { access, readFile } from "node:fs/promises";

const source = (path) => readFile(new URL(`../${path}`, import.meta.url), "utf8");

// yotamfaraggi.com proxies exactly /ensemblis and /ensemblis-static to this app.
test("the marketing site only depends on the two paths proxied to this app", async () => {
  const config = await source("next.config.ts");
  assert.match(config, /assetPrefix: "\/ensemblis-static"/);
  assert.match(config, /source: "\/ensemblis\/studio\/:path\*"/);

  const content = await source("lib/marketing-site/content.ts");
  assert.match(content, /MARKETING_BASE = "\/ensemblis"/);

  const components = await source("components/marketing/marketing-site.tsx");
  assert.doesNotMatch(components, /(?:href|src)="\/(?!\/)/, "root-relative URLs would resolve on the proxying site");
  assert.equal(
    components.match(/<Image\b/g).length,
    components.match(/<Image\s+unoptimized\b/g).length,
    "/_next/image belongs to the proxying site",
  );
  for (const file of ["mark.svg", "dancing-in-color.webp"]) {
    await access(new URL(`../public/ensemblis/${file}`, import.meta.url));
  }
});

test("the marketing path is published on platform hosts only", async () => {
  const proxy = await source("proxy.ts");
  assert.ok(proxy.includes("isMarketingPath(pathname) && isTrustedNonTenantHost(host)"));
});
