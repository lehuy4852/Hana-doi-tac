// Image build only (Dockerfile): shrink the dashboard scripts so they are hard to read (owner, 2026-12-31).
// Local names are renamed, top-level names kept (the scripts call each other through them). vendor/ is already minified.
const fs = require("fs"), path = require("path"), { minify } = require("terser");
const root = process.argv[2] || "dashboard";
const files = [];
(function walk(d) {
  for (const f of fs.readdirSync(d, { withFileTypes: true })) {
    const p = path.join(d, f.name);
    if (f.isDirectory()) { if (f.name !== "vendor") walk(p); }
    else if (f.name.endsWith(".js") && !f.name.endsWith(".min.js")) files.push(p);
  }
})(root);
(async () => {
  for (const f of files) {
    const out = await minify(fs.readFileSync(f, "utf8"), {
      compress: { passes: 1, keep_fnames: true, keep_classnames: true },
      mangle: { toplevel: false, keep_fnames: true, keep_classnames: true },
      format: { comments: false },
    });
    if (!out.code) throw new Error("minify failed: " + f);
    fs.writeFileSync(f, out.code);
  }
  console.log(`[build] ${files.length} dashboard scripts minified`);
})().catch(e => { console.error(e); process.exit(1); });
