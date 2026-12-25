// The step list in chat shows internal tools under the product name (hana_...), never the old one.
const s = require("../../dashboard/chat-steps.js");
let bad = 0;
const check = (n, ok, x) => { console.log((ok ? "ok   " : "FAIL ") + n + (ok ? "" : "  " + x)); if (!ok) bad++; };
const f = s.nhanDong;
const a = f({ tool: "mcp__javis__javis_schedule", detail: "Nhac hop 9h" });
check("a tool with a detail", a === "hana_schedule: Nhac hop 9h", a);
const b = f({ tool: "javis_task", content: "Đang gọi: javis_task" });
check("a tool without a detail", !/javis/i.test(b) && /hana_task/.test(b), b);
const c = f({ tool: "javis_use_skill", detail: "viet-bai" });
check("a known tool keeps its readable label", !/javis|hana_/.test(c), c);
process.exit(bad ? 1 : 0);
