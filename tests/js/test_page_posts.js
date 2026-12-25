/* Posts page render helpers (2026-12-25).   node tests/js/test_page_posts.js */
const fs = require("fs"), path = require("path");
const P = require("../../dashboard/page-posts.js");
const fails = [];
function check(n, c) { console.log((c ? "ok   " : "FAIL ") + n); if (!c) fails.push(n); }
const evil = '<img src=x onerror=alert(1)>';
const post = (o) => Object.assign({ key: "a:1", page: "a", page_name: "A", folder_id: "1", folder_name: "26-12 19h00", at: 1798286400, caption: "Hi", errors: [], state: "waiting", photos: [], video: null }, o);
const data = (posts) => ({ pages: [{ id: "a", name: "A", link: "x", folder_name: "F", waiting: 1, posted: 0, to_fix: 0 }, { id: "b", name: evil, link: "", waiting: 0, posted: 0, to_fix: 0 }], posts, tz: "Asia/Ho_Chi_Minh", has_key: true });
const z = P.zoned(1798286400, "Asia/Ho_Chi_Minh");
check("times are shown in Hana's timezone, not the browser's", z.time === "19:00" && z.day === "2026-12-26" && P.zoned(1798286400, "UTC").time === "12:00");
check("the week starts on Monday", P.calendarDays(new Date(2026, 11, 27), "week")[0].getDate() === 21);
check("month = 6 weeks", P.calendarDays(new Date(2026, 11, 31), "month").length === 42);
check("a waiting post with a problem reads as to-fix", P.postState(post({ errors: ["x"] })) === "fix");
const d = data([post({ caption: evil }), post({ key: "a:2", folder_name: evil, errors: [evil] })]);
const all = [P.calendarHtml(d, new Date(2026, 11, 26), "week", {}), P.linksHtml(d), P.warningsHtml(d), P.detailHtml(d.posts[0], d), P.partsHtml(d, { nicks: [{ id: "1", name: evil }] }),
  P.alertsHtml({ on: true, nicks: [{ id: "1", name: evil }], group_id: "1", group_name: evil, complaint_reply: evil, handoff_reply: "", alerts: [{ at: 1, customer: evil, message: evil }] }, "UTC")];
check("everything from Drive, Facebook and customers is escaped", all.every((h) => !h.includes("<img src=x")));
check("a hidden Page leaves the calendar", !P.calendarHtml(d, new Date(2026, 11, 26), "week", { a: true }).includes("pp-ev"));
check("a posted post has no Post now", !P.detailHtml(post({ state: "posted" }), d).includes("post_now") && P.detailHtml(post(), d).includes("post_now"));
const src = fs.readFileSync(path.join(__dirname, "../../dashboard/page-posts.js"), "utf8");
for (const l of ["vi", "en"]) {
  const dict = JSON.parse(fs.readFileSync(path.join(__dirname, `../../dashboard/i18n/${l}.json`), "utf8"));
  const keys = [...src.matchAll(/"(pp\.[\w.]+[\w])"/g)].map((m) => m[1]).filter((k) => !["pp.dow", "pp.st"].includes(k));
  const miss = keys.filter((k) => !dict[k]);
  check(`${l}: every key exists ${miss}`, !miss.length);
  check(`${l}: every state and day has a name`, ["waiting", "posting", "posted", "failed", "missed", "held", "fix"].every((s) => dict["pp.st." + s]) && dict["pp.dow.sun"]);
}
process.exit(fails.length ? 1 : 0);
