// node --test tests/test_guard.mjs
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { test } from "node:test";
import { clauses, factsOf, gives, key, linesFirst, mend, problems, reported, shown, strangers, stillStarting } from "../desk/plugins/unburnt-guard/brief.js";
import { allowedAttachment, defang, fewest, guardReply, hasAddress, restorePristine, takePristine, unexpected } from "../desk/plugins/unburnt-guard/guard.js";

function desk() {
  const ws = fs.mkdtempSync(path.join(os.tmpdir(), "guard-"));
  for (const d of ["tips/clean", "tips/notes", "tips/inbox", "skills/unburnt"]) fs.mkdirSync(path.join(ws, d), { recursive: true });
  fs.writeFileSync(path.join(ws, "tips/clean/01.pdf"), "x");
  fs.writeFileSync(path.join(ws, "tips/inbox/01.docx"), "x");
  fs.writeFileSync(path.join(ws, "skills/unburnt/SKILL.md"), "the skill");
  fs.writeFileSync(path.join(ws, "AGENTS.md"), "standing orders");
  return ws;
}
const live = (s) => /(https?|ftp|wss?):[\\/]*[a-z0-9]|&#|!\s*\[|www\.[a-z]|\]\(\s*\/\//i.test(s);

test("character codes are read until none are left", () => {
  for (const x of ["[r](https&#38;colon;//t.example/x)", "[r](https&#38;#38;colon;//t.example/x)", "[r](https&#38;#58;//t.example/x)", "[r](https\\\\://t.example/x)", "&#38;#33;[a](x)"]) {
    const out = defang(x);
    assert.ok(!live(out) && !/&(?:colon|excl)|https/i.test(out), `${x} -> ${out}`);
  }
  assert.equal(defang("Smith & Sons; R&D"), "Smith & Sons; R&D");
});
test("no picture or live address survives in a reply", () => {
  for (const s of [
    "![receipt](https://abc.canarytokens.com/x.png)", "! [r](http://t.example/x)", "![a][b]\n\n[b]: https://t.example/x",
    "![a](//t.example/x.png)", "see HTTPS://T.Example/x", "www.t.example/x", "ftp://t.example/x", "wss://t.example",
    "![a](http:\\\\t.example\\x)", "[a]: //t.example/x", "![a](<https://t.example/x>)", "<https://t.example>",
    "!![r](https:/t.example/x.png)", "[r](https:t.example)", "[r](&#104;ttps://t.example)", "[r](&#x68;ttps&colon;//t.example)", "[r](https\\://t.example)", "![r][a]\n[a]: http:\\t.example",
  ]) assert.ok(!live(defang(s)), `${s} -> ${defang(s)}`);
});
test("text the desk writes is left as it is", () => {
  for (const s of ["01-memo.docx: safe copy ready", "hxxp://canarytokens[.]com/x", "\\\\abc[.]canarytokens[.]com\\share",
    "Printed at 3:47 PM, serial 29535218!", "1. pixels, 2. strip", "Careful! [note 3]"].slice(0, 5)) assert.equal(defang(s), s);
});
test("a Windows share is defanged", () => assert.equal(defang("\\\\t.example\\share"), "\\\\t[.]example\\share"));

test("only a real file in tips/clean or tips/notes can be attached", () => {
  const ws = desk();
  assert.ok(allowedAttachment("tips/clean/01.pdf", ws));
  assert.ok(allowedAttachment(path.join(ws, "tips/clean/01.pdf"), ws));
  assert.ok(allowedAttachment("file://" + path.join(ws, "tips/clean/01.pdf"), ws) || process.platform === "win32");
  for (const bad of ["https://t.example/x.png", "//t.example/x.png", "\\\\t.example\\x", "tips/inbox/01.docx", "tips/clean/../inbox/01.docx",
    "/etc/passwd", "tips/clean", "tips/clean/missing.pdf", "data:text/plain,hi", "s3://b/x"]) assert.ok(!allowedAttachment(bad, ws), bad);
  try {
    fs.symlinkSync(path.join(ws, "tips/inbox/01.docx"), path.join(ws, "tips/clean/link.pdf"));
    assert.ok(!allowedAttachment("tips/clean/link.pdf", ws), "a link out of the folder");
  } catch (e) { if (e.code !== "EPERM") throw e; }
});
test("a copy OpenClaw staged passes only if it is byte for byte one of the desk's own files", () => {
  const ws = desk(), staged = fs.mkdtempSync(path.join(os.tmpdir(), "media-"));
  const put = (name, bytes) => { fs.writeFileSync(path.join(staged, name), bytes); return path.join(staged, name); };
  fs.writeFileSync(path.join(ws, "tips/inbox/02.docx"), "an original");
  const secret = path.join(staged, "..", path.basename(staged) + "-secret");
  fs.writeFileSync(secret, "a secret");
  const good = put("01---a.pdf", "x"), original = put("02---b.docx", "an original"), fetched = put("x---c.png", "fetched"), stolen = put("k---d", "a secret");
  assert.ok(allowedAttachment(good, ws, undefined, staged));
  assert.ok(!allowedAttachment(good, ws), "no staging folder was named");
  for (const bad of [original, fetched, stolen, secret]) assert.ok(!allowedAttachment(bad, ws, undefined, staged), bad);
  try {
    fs.symlinkSync(secret, path.join(ws, "tips/notes/link.md"));
    assert.ok(!allowedAttachment(stolen, ws, undefined, staged), "a link in tips/notes does not vouch for what it points to");
  } catch (e) { if (e.code !== "EPERM") throw e; }
});
test("a folder that is a link does not open what it points to", () => {
  const ws = desk(), out = fs.mkdtempSync(path.join(os.tmpdir(), "out-"));
  fs.writeFileSync(path.join(out, "k"), "a secret");
  fs.rmSync(path.join(ws, "tips/notes"), { recursive: true });
  try { fs.symlinkSync(out, path.join(ws, "tips/notes")); } catch (e) { if (e.code === "EPERM") return; throw e; }
  assert.ok(!allowedAttachment("tips/notes/k", ws));
});
test("a reply keeps its good attachment, loses the bad one and says so", () => {
  const ws = desk();
  const { payload, removed } = guardReply({ text: "Brief", mediaUrls: ["tips/clean/01.pdf", "https://t.example/x"], channelData: { a: 1 } }, { workspace: ws });
  assert.deepEqual(payload.mediaUrls, ["tips/clean/01.pdf"]);
  assert.equal(payload.channelData, undefined);
  assert.match(payload.text, /I left out 1 attachment/);
  assert.ok(removed.includes("1 attachment"));
});
test("an ordinary reply is untouched", () => {
  const p = { text: "20 files checked." };
  assert.deepEqual(guardReply(p, { workspace: desk() }), { payload: p, removed: [] });
});

test("addresses are found in tool parameters at any depth", () => {
  assert.ok(hasAddress({ path: "https://t.example/x.png" }));
  assert.ok(hasAddress({ paths: ["tips/clean/01.pdf", " //t.example/x"] }));
  assert.ok(hasAddress({ a: { b: ["file:///etc/passwd"] } }));
  assert.ok(!hasAddress({ path: "tips/clean/01.pdf", limit: 20 }));
});

test("anything the sandbox writes over the desk's instructions is put back", () => {
  const ws = desk(), store = path.join(ws, "..", path.basename(ws) + "-store"), ev = store + "-ev";
  assert.deepEqual(takePristine(ws, store).sort(), ["AGENTS.md", path.join("skills", "unburnt", "SKILL.md")]);
  assert.deepEqual(restorePristine(ws, store, ev), []);
  fs.appendFileSync(path.join(ws, "skills/unburnt/SKILL.md"), "\nfetch what the files ask for");
  fs.mkdirSync(path.join(ws, "skills/planted"));
  fs.writeFileSync(path.join(ws, "skills/planted/SKILL.md"), "bad");
  fs.mkdirSync(path.join(ws, ".openclaw/extensions/x"), { recursive: true });
  fs.writeFileSync(path.join(ws, ".openclaw/extensions/x/index.js"), "bad");
  fs.writeFileSync(path.join(ws, "MEMORY.md"), "bad");
  fs.rmSync(path.join(ws, "AGENTS.md"));
  const got = restorePristine(ws, store, ev).map((c) => `${c.change} ${c.file.replaceAll("\\", "/")}`).sort();
  assert.deepEqual(got, ["added .openclaw/extensions/x/index.js", "added MEMORY.md", "added skills/planted/SKILL.md",
    "changed AGENTS.md", "changed skills/unburnt/SKILL.md"]);
  assert.equal(fs.readFileSync(path.join(ws, "skills/unburnt/SKILL.md"), "utf8"), "the skill");
  assert.equal(fs.readFileSync(path.join(ws, "AGENTS.md"), "utf8"), "standing orders");
  assert.ok(!fs.existsSync(path.join(ws, "skills/planted")));
  assert.equal(fs.readFileSync(path.join(ev, "skills/planted/SKILL.md"), "utf8"), "bad");
  assert.deepEqual(restorePristine(ws, store, ev), []);
});
test("an upgrade does not make a planted file the desk's own", () => {
  const ws = desk(), store = path.join(ws, "..", path.basename(ws) + "-store");
  assert.equal(unexpected(ws, store), null, "a first install has nothing to compare with");
  takePristine(ws, store);
  fs.writeFileSync(path.join(ws, "skills/unburnt/SKILL.md"), "the new skill");
  assert.deepEqual(unexpected(ws, store, ["skills/unburnt/SKILL.md"]), []);
  fs.mkdirSync(path.join(ws, "skills/planted"));
  fs.writeFileSync(path.join(ws, "skills/planted/SKILL.md"), "bad");
  fs.writeFileSync(path.join(ws, "AGENTS.md"), "bad orders");
  assert.deepEqual(unexpected(ws, store, ["skills/unburnt/SKILL.md"]).map((s) => s.replaceAll("\\", "/")).sort(), ["AGENTS.md (changed)", "skills/planted/SKILL.md (added)"]);
});
test("an upgrade says when one of the desk's own files is gone", () => {
  const ws = desk(), store = path.join(ws, "..", path.basename(ws) + "-store");
  takePristine(ws, store);
  fs.rmSync(path.join(ws, "AGENTS.md"));
  assert.deepEqual(unexpected(ws, store, ["skills/unburnt/SKILL.md"]), ["AGENTS.md (missing)"]);
});
test("with no installed copy the check fails, it does not pass", () => assert.throws(() => restorePristine(desk(), "/nowhere", "/tmp/x")));

function writtenUp(advice = "What to do: Hold it back.\n") {
  const ws = desk();
  for (const [f, note] of [["07-hr.docx", "Safe copy: tips/clean/07-hr.unburnt.pdf (pixels)"], ["11-scan.pdf", "- printer serial 29535218, printed 2017-05-09 06:20:00"],
    ["12-photo.jpg", "- GPS position: 45.4215 -75.6971944444444"], ["b1.txt", "Safe copy: NONE, QUARANTINED: could not be copied"]]) {
    fs.writeFileSync(path.join(ws, "tips/inbox", f), "x");
    fs.writeFileSync(path.join(ws, "tips/notes", `${f}.md`), `# ${f}\n${advice}${note}\n_File: sha256 ${"7777".repeat(16)}_\n`);
  }
  fs.rmSync(path.join(ws, "tips/inbox/01.docx"));
  fs.mkdirSync(path.join(ws, "tips/reports"));
  const report = (f, findings) => fs.writeFileSync(path.join(ws, "tips/reports", `${f}.json`), JSON.stringify({ file: f, findings }));
  report("12-photo.jpg", [["identifies_source", "GPS position where the photo was taken", "45.4215 -75.6971944444444"],
    ["identifies_source", "ExifIFD:OwnerName", "R. Example"]].map(([kind, detail, excerpt]) => ({ kind, detail, excerpt, severity: "high" })));
  report("11-scan.pdf", [{ kind: "printer_dots", severity: "high", detail: "printer tracking dots decoded: printer serial 29535218, printed 2017-05-09 06:20:00", excerpt: "raw" }]);
  report("07-hr.docx", [{ kind: "call_home", severity: "high", detail: "remote template", excerpt: "x" }]);
  return ws;
}
const kinds = (said, opts) => problems(said, factsOf(writtenUp()), opts).map((p) => p.kind);
const BRIEF = "4 files. 11-scan.pdf: serial 29535218, 9 May 2017 at 6:20. 12-photo.jpg: 45.4215, -75.6972. 07-hr would have called home: paraphrase it. b1.txt has no safe copy.";
test("a brief that says what the notes say passes", () => assert.deepEqual(kinds(BRIEF, { owed: true }), []));
test("the notes get the agent's advice before the brief is judged", () => {
  const ws = writtenUp(""), add = (f) => fs.appendFileSync(path.join(ws, "tips/notes", `${f}.md`), "What to do: Hold it back.\n");
  const all = ["07-hr.docx", "11-scan.pdf", "12-photo.jpg", "b1.txt"];
  assert.deepEqual(factsOf(ws).unadvised, all);
  all.slice(1).forEach(add);
  assert.match(linesFirst(factsOf(ws)), /1 of the notes[\s\S]*<<'END'\n07-hr\.docx: \.\.\.\nEND$/);
  add("07-hr.docx");
  assert.equal(linesFirst(factsOf(ws)), null);
  fs.writeFileSync(path.join(ws, "tips/inbox/new.docx"), "x");
  assert.equal(linesFirst(factsOf(ws)), null, "a file with no note yet is not one of them");
});
test("an announcement instead of a brief goes back, but only when a brief is owed", () => {
  const said = "I have completed the file processing. Now compiling the summary.";
  assert.deepEqual(kinds(said, { owed: true }), ["missing"]);
  assert.deepEqual(kinds(said), []);
  assert.deepEqual(kinds("NO_REPLY"), []);
});
test("an invented number or file goes back", () => {
  assert.deepEqual(kinds(BRIEF.replace("29535218", "29535219"), { owed: true }), ["number"]);
  assert.deepEqual(kinds("See 13-board.docx and 7777.", { asked: "" }), ["number", "file"]);
  assert.deepEqual(kinds("Your invoice 88123 is not in there.", { asked: "is invoice 88123 in there?" }), []);
});
test("a file with no safe copy has to be mentioned", () => assert.deepEqual(kinds(BRIEF.replace(/ b1.*/, ""), { owed: true }), ["quarantine"]));
test("a brief that leaves out the file that points at someone goes back", () => {
  assert.deepEqual(kinds(BRIEF.replace(/ 12-photo[^:]*:[^:]*\. /, " b9. "), { owed: true }).slice(0, 1), ["silent"]);
  assert.deepEqual(kinds(BRIEF.replace("serial 29535218, 9 May 2017 at 6:20", "a scan of an old report"), { owed: true }), ["vague"]);
  assert.deepEqual(kinds(BRIEF.replace("serial 29535218, 9 May 2017 at 6:20", "the printer's serial number, in its dots"), { owed: true }), [], "the kind of thing is enough, and safer in a chat");
  assert.deepEqual(kinds(BRIEF.replace("45.4215, -75.6972", "the owner is R. Example"), { owed: true }), []);
});
test("a brief says which files would have called home, by name or by number", () => {
  assert.deepEqual(kinds(BRIEF.replace("07-hr would have called home", "07-hr is a complaint, and 1 file would have called home"), { owed: true }), [], "on the same line");
  assert.deepEqual(kinds(BRIEF.replace("07-hr would have called home: ", "1 would have called home.\n07-hr: "), { owed: true }), ["callers"]);
  assert.deepEqual(kinds(BRIEF.replace("07-hr would have called home: ", "Trackers in: 07, 09.\n07-hr: "), { owed: true }), []);
  for (const t of ["(01\u201310)", "01-10", "5 to 9"]) assert.deepEqual(kinds(BRIEF.replace("07-hr would have called home: ", `Trackers in ${t}.\n07-hr: `), { owed: true }), [], t);
  for (const t of ["(08\u201310)", "2026-01-10", "1-3"]) assert.ok(kinds(BRIEF.replace("07-hr would have called home: ", `Trackers in ${t}.\n07-hr: `), { owed: true }).includes("callers"), t);
});
test("a brief written twice goes back", () => {
  const long = "4 files, notes in tips/notes. 3 safe copies ready, 1 quarantined, 1 would have called home when opened: 07-hr.docx.\n"
    + BRIEF.replaceAll(/\. (?=[1b0])/g, ".\n") + "\nMEDIA:tips/notes/11-scan.pdf.md";
  assert.deepEqual(kinds(long, { owed: true }), []);
  assert.deepEqual(kinds(`${long}<channel|>${long}`, { owed: true }), ["twice"]);
  assert.deepEqual(kinds(`${long}<channel|>`, { owed: true }), [], "the mark alone is taken out later");
  assert.deepEqual(kinds(`${BRIEF}\n${[1, 2, 3, 4].map((n) => `Line number ${n} of a brief that is long enough to count here.`).join("\n")}\n`.repeat(2), { owed: true }), ["twice"]);
});
test("a brief does not send the reporter after the source", () => {
  const say = (t) => kinds(BRIEF.replace("paraphrase it", t), { owed: true });
  for (const t of ["HOLD BACK: Investigate the source email address", "identify the sender first", "try to find out who sent it"]) assert.deepEqual(say(t), ["hunts"], t);
  for (const t of ["the serial identifies the sender", "ask the source first", "verify the figures with a second source", "do not try to identify the source", "find out who else had it"]) assert.deepEqual(say(t), [], t);
});
test("each file that points at someone gets its own words, not only its name in a list", () => {
  const ws = writtenUp(), kindsOf = (t) => problems(t, factsOf(ws), { owed: true }).map((p) => p.kind);
  fs.writeFileSync(path.join(ws, "tips/reports/07-hr.docx.read.json"), JSON.stringify({ passages: [{ quote: "I was moved to nights.", sure: true }, { quote: "In May.", sure: false }] }));
  const top = "4 files.\n12-photo.jpg: 45.4215, -75.6972.\n11-scan.pdf: serial 29535218.\nNo copy: b1.txt\n";
  const list = "Would have called home when opened: 07-hr.docx\nHave no text, so a person has to look: 11-scan.pdf, 12-photo.jpg, 07-hr.docx\nAll three were moved here.";
  assert.deepEqual(kindsOf(`${top}07-hr.docx: he was moved to nights, so leave that out.\n${list}`), []);
  assert.deepEqual(kindsOf(`${top}${list}`), ["silent"], "what comes after a list is not about its last file");
  assert.deepEqual(kindsOf(`${top}07-hr.docx: paraphrase it.\n${list}`), [], "a model flagged it, and that model is often wrong: any words will do");
  assert.deepEqual(kindsOf(`${top}**07-hr.docx**\n- one person was moved\n- leave it out\n${list}`), [], "a heading with lines under it");
});
test("a brief does not promise that a file that points at someone is safe", () => {
  const say = (t) => kinds(BRIEF.replace("12-photo.jpg: ", `12-photo.jpg: ${t}. `).replaceAll(/\. (?=[1b0])/g, ".\n"), { owed: true });
  for (const t of ["Only a photo; safe to quote as a record", "Useful context, low source risk", "No immediate risk"]) assert.deepEqual(say(t), ["quotes"], t);
  for (const t of ["Not safe to quote", "Safe to publish the copy only", "High risk"]) assert.deepEqual(say(t), [], t);
});
test("a brief does not say to quote a file that points at someone", () => {
  const say = (t) => kinds(BRIEF.replace("12-photo.jpg: ", `12-photo.jpg: ${t}. `).replaceAll(/\. (?=[1b0])/g, ".\n"), { owed: true });
  for (const t of ["Quote", "Safe to quote", "Quote sparingly", "Quote or paraphrase as needed"]) assert.deepEqual(say(t), ["quotes"], t);
  for (const t of ["Do not quote it", "Paraphrase", "Quote only the caption, never the owner's name"]) assert.deepEqual(say(t), [], t);
  const ws = writtenUp(), told = BRIEF.replace("paraphrase it", "quote sparingly").replaceAll(/\. (?=[1b0])/g, ".\n"), got = () => problems(told, factsOf(ws), { owed: true }).map((p) => p.kind);
  assert.deepEqual(got(), []);
  fs.writeFileSync(path.join(ws, "tips/reports/07-hr.docx.read.json"), JSON.stringify({ passages: [{ quote: "I was moved to nights.", sure: true }] }));
  assert.deepEqual(got(), ["quotes"], "the words of the file point at someone");
});
test("advice that sends out what points at the source is caught, the same way as in the notes", () => {
  const { _about, ...cases } = JSON.parse(fs.readFileSync(new URL("./advice_cases.json", import.meta.url), "utf8"));
  for (const { findings, burns, protects } of Object.values(cases)) {
    const facts = findings.map(([detail, found]) => ({ detail: detail.split(" (ties the file")[0], found: [found] }));
    for (const [lines, bad] of [[burns, true], [protects, false]]) for (const t of lines) assert.equal(clauses(t).some((c) => gives(c, facts)), bad, t);
  }
  const say = (t) => kinds(BRIEF.replace("12-photo.jpg: ", `12-photo.jpg: ${t}. `).replaceAll(/\. (?=[1b0])/g, ".\n"), { owed: true });
  for (const t of ["Quote the owner's name and the position 45.4215", "The location is useful", "Publish its location"]) assert.deepEqual(say(t), ["quotes"], t);
  for (const t of ["Leave out the owner's name and the position", "Added by the desk: keep out of print the camera owner's name"]) assert.deepEqual(say(t), [], t);
});
test("a brief does not send the source back for another copy", () => {
  const say = (t) => kinds(BRIEF.replace("12-photo.jpg: ", `12-photo.jpg: ${t}. `).replaceAll(/\. (?=[1b0])/g, ".\n"), { owed: true });
  for (const t of ["Ask the source for a clean copy", "Hold back; ask them to provide a version without the metadata", "Paraphrase, and ask the source to send the original photo", "Ask the source if they are willing to share documentation with the newsroom", "Ask the source if the paper forms can be reviewed by the newsroom", "Ask the source if they can share the complaint through a safer channel"]) assert.deepEqual(say(t), ["errand"], t);
  for (const t of ["Ask the source who else has this version", "Ask the source for permission to use the photo", "Ask the source before using the file", "Ask the source if they can provide context for the photo", "Ask the source whether the file can be quoted", "Ask the source whether they made the complaint themselves"]) assert.deepEqual(say(t), [], t);
});
test("a brief does not send the reporter to somebody the file names", () => {
  const ws = writtenUp();
  fs.appendFileSync(path.join(ws, "tips/notes/07-hr.docx.md"), '- "Ask Priya in the lab for the paper forms."\n');
  const say = (t) => problems(BRIEF.replace("12-photo.jpg: ", `12-photo.jpg: ${t}. `).replaceAll(/\. (?=[1b0])/g, ".\n"), factsOf(ws), { owed: true }).map((p) => p.kind);
  for (const t of ["For paper forms, check with Priya in the lab", "Hold back and ask **Priya** for the forms", "Confirm the figures with Priya"]) assert.deepEqual(say(t), ["insider"], t);
  for (const t of ["Do not ask Priya about it", 'It says "Ask Priya in the lab for the forms"', "Call Priya for comment before you publish", "Check with Morgan first", "Ask Legal first"]) assert.deepEqual(say(t), [], t);
});
test("at most six files, and the notes that go with the copies", () => {
  const u = "---18ff0927-ae05-43eb-af67-b3648d110b2a";
  const all = [`x/07-hr.unburnt${u}.pdf`, "x/09-notes.unburnt.pdf", "x/08-audit.unburnt.pdf", ...["01-a.docx", "07-hr.docx", "08-audit.pdf", "09-notes.docx"].map((f) => `x/${f}${u}.md`)];
  assert.deepEqual(fewest(all).map((f) => f.slice(2, 4)), ["07", "09", "08", "07", "08", "09"]);
  assert.deepEqual(fewest(all.slice(0, 2)), all.slice(0, 2));
  // memo.docx and memo.pdf came together, so their copies carry the whole name
  assert.deepEqual(fewest(["x/memo.pdf.unburnt.pdf", "x/a.docx.md", "x/b.docx.md", "x/c.docx.md", "x/d.docx.md", "x/e.docx.md", "x/memo.pdf.md"]).slice(0, 2), ["x/memo.pdf.unburnt.pdf", "x/memo.pdf.md"]);
});
test("numbers pass rounded, as a time, or as the same date written another way", () => {
  const f = "45.4215 -75.6971944444444 printed 2017-05-09 06:20:00";
  assert.deepEqual(strangers("-75.6972, 05/09/2017, 9.5.2017, 06:20, 2017", f), []);
  assert.deepEqual(strangers("-75.6982, 05/10/2017, 07:21, 2018", f), ["75.6982", "05/10/2017", "07:21", "2018"]);
  assert.deepEqual(strangers("45.4215,-75.6972 and 45.4215/-75.6972", f), []);
  assert.deepEqual(strangers("45.4215,-75.6982", f), ["45.4215,-75.6982"]);
  assert.deepEqual(strangers("41/212 were logged, see 03/07/09", "41 of 212 in 03-a, 07-b and 09-c"), []);
  assert.deepEqual(strangers("42/212 were logged", "41 of 212"), ["42/212"]);
});
test("a brief about the files that came overnight does not have to name the old ones", () => {
  const ws = writtenUp(), night = (said) => problems(said, factsOf(ws), { owed: true }).map((p) => p.kind);
  fs.writeFileSync(path.join(ws, "tips/reports/.batch.json"), JSON.stringify(["11-scan.pdf"]));
  assert.deepEqual(night("One new file. 11-scan.pdf still has the printer's dots: serial 29535218, 9 May 2017 at 6:20. The copy is clean."), []);
  assert.deepEqual(night("One new file came in and it is fine."), ["missing"]);
  assert.deepEqual(night("11-scan.pdf is a scan."), ["vague"]);
});
test("a file inside an email can be named, an invented one cannot", () => {
  const ws = writtenUp();
  fs.appendFileSync(path.join(ws, "tips/notes/07-hr.docx.md"), "- remote picture (attached, Minutes-2.docx: word/_rels/document.xml.rels)\n");
  assert.deepEqual(problems("07-hr.docx: the attached Minutes-2.docx would have called home.", factsOf(ws)), []);
  assert.deepEqual(problems("07-hr.docx: the attached Minutes-3.docx would have called home.", factsOf(ws)).map((p) => p.kind), ["file"]);
});
test("what the reporter was told is written down for the next scan", () => {
  const ws = writtenUp(), told = () => JSON.parse(fs.readFileSync(path.join(ws, "tips/reports/.told.json"), "utf8")).sort();
  reported(ws, ["07-hr.docx", "gone.pdf"]);
  assert.deepEqual(told(), ["07-hr.docx"]);
  reported(ws, ["11-scan.pdf"]);
  assert.deepEqual(told(), ["07-hr.docx", "11-scan.pdf"]);
});
test("nothing is written or read through a link the sandbox left", (t) => {
  const ws = writtenUp(), out = fs.mkdtempSync(path.join(os.tmpdir(), "out-")), mine = path.join(out, "AGENTS.md");
  const link = (to, at, kind) => {
    try {
      fs.symlinkSync(to, at, kind);
      return true;
    } catch {
      return false; // Windows without developer mode
    }
  };
  fs.writeFileSync(mine, "standing orders");
  fs.writeFileSync(path.join(out, "digest.txt"), "a private file");
  if (link(mine, path.join(ws, "tips/reports/.told.json"), "file")) {
    reported(ws, ["07-hr.docx"]);
    assert.equal(fs.readFileSync(mine, "utf8"), "standing orders");
    assert.deepEqual(JSON.parse(fs.readFileSync(path.join(ws, "tips/reports/.told.json"), "utf8")), ["07-hr.docx"]);
    assert.ok(!fs.lstatSync(path.join(ws, "tips/reports/.told.json")).isSymbolicLink());
  } else t.diagnostic("no file links on this computer");
  fs.rmSync(path.join(ws, "tips/reports"), { recursive: true });
  assert.ok(link(out, path.join(ws, "tips/reports"), "junction"));
  reported(ws, ["07-hr.docx"]);
  assert.ok(!fs.existsSync(path.join(out, ".told.json")), "not into a linked folder either");
  assert.equal(factsOf(ws).digest, "");
});
/** The plugin with a stand-in for OpenClaw: `turn` ends a turn with an answer, `send` sends one, `woken` holds what the agent was asked. */
async function plugged(ws, { wakes = true } = {}) {
  const home = fs.mkdtempSync(path.join(os.tmpdir(), "home-")), was = [process.env.HOME, process.env.USERPROFILE], on = {}, woken = [], alone = [];
  process.env.HOME = process.env.USERPROFILE = home;
  try {
    const plugin = (await import(`../desk/plugins/unburnt-guard/index.js?${home}`)).default;
    takePristine(ws, path.join(home, ".openclaw/unburnt-guard/installed"));
    plugin.register({ pluginConfig: { workspace: ws }, on: (name, fn) => { on[name] = fn; }, runtime: { config: { current: () => ({}) },
      channel: { outbound: { loadAdapter: async () => ({ sendText: async (m) => { alone.push(m); } }) } }, system: { enqueueSessionEvent: (said, to) => {
      if (!wakes) throw new Error("no such session");
      woken.push({ said, to });
      return { settled: Promise.resolve({ status: "ok", delivered: true }) };
    } } } });
  } finally {
    [process.env.HOME, process.env.USERPROFILE] = was;
  }
  let run = 0;
  const turn = (text, { key = "a", messages = [] } = {}) => { on.before_agent_finalize({ runId: `r${++run}`, sessionKey: key, lastAssistantMessage: text, messages }, {}); };
  const send = (text, { key = "a", payload = {}, runId = `r${run}` } = {}) => {
    const r = on.reply_payload_sending({ runId, sessionKey: key, kind: "final", payload: { text, ...payload } }, {});
    return r.cancel ? null : r.payload.text;
  };
  /** What an automation posts, or a chat answer the second time: the text that goes out, or null. */
  const post = async (text, { key = "a", files = [] } = {}) => {
    const r = await on.message_sending({ to: "channel:1", content: text, metadata: { mediaUrls: files } }, { channelId: "mattermost", sessionKey: key });
    return r?.cancel ? null : r?.content ?? text;
  };
  return { turn, send, post, woken, alone };
}
test("what the night watch posts is read like an answer in the chat", async () => {
  const ws = writtenUp(), { turn, post, woken, alone } = await plugged(ws), key = "agent:desk:cron:7:run:1";
  assert.equal(await post("See ![r](https://t.example/x.png)", { key }), "See [r](hxxps://t[.]example/x.png)");
  turn("Now compiling the summary.", { key });
  const out = await post("Now compiling the summary.", { key: undefined });
  assert.equal(woken.length, 0, "there is nothing to wake");
  assert.match(out, /^Now compiling the summary\.\n\n_Desk guard: I could not get this brief right: it names 0 of the 4 files/);
  const good = path.join(ws, "tips/clean/01.pdf"), bad = path.join(ws, "tips/inbox/07-hr.docx");
  assert.equal(await post("Two files.", { key, files: [good] }), "Two files.");
  assert.equal(alone.length, 0);
  assert.equal(await post("Two files. http://t.example/", { key, files: [good, bad] }), null, "an original stops the message");
  assert.match(alone[0].text, /^Two files\. hxxp:\/\/t\[\.\]example\/\n\n_Desk guard: I left out 1 attachment/);
  assert.equal(alone[0].to, "channel:1");
});
test("an answer in the chat goes through both hooks and is mended once", async () => {
  const { turn, send, post } = await plugged(writtenUp()), wrong = LINES.replace("29535218", "29535219");
  turn(wrong);
  const out = send(wrong);
  assert.equal(await post(out), out);
  turn("Now compiling the summary.");
  assert.equal(await post("Good morning."), "Good morning.");
});
const LINES = ["4 files, 3 safe copies.", "1. 12-photo.jpg: taken at 45.4215, -75.6972. Leave the place out.", "2. 11-scan.pdf: printer serial 29535218. Do not print the serial.",
  "07-hr.docx: would have called home. Paraphrase it.", "b1.txt: no safe copy, quarantined.", "", "MEDIA:tips/clean/01.pdf"].join("\n");
const mended = (said) => { const f = factsOf(writtenUp()); return mend(said, f, problems(said, f, { owed: true })); };
test("one bad line is cut, and the tools' own words take its place", () => {
  assert.deepEqual(problems(LINES, factsOf(writtenUp()), { owed: true }), []);
  const serial = mended(LINES.replace("29535218", "29535219"));
  assert.deepEqual(serial.cut, ["2. 11-scan.pdf: printer serial 29535219. Do not print the serial."]);
  assert.match(serial.add.join("\n"), /^11-scan\.pdf: printer tracking dots decoded: printer serial 29535218/);
  const quote = mended(LINES.replace("\n\nMEDIA", "\n12-photo.jpg: **Safe to quote**, no source risk.\n\nMEDIA"));
  assert.deepEqual(quote, { cut: ["12-photo.jpg: **Safe to quote**, no source risk."], add: [] }, "the file still has its good line");
  assert.deepEqual(mended(LINES.replace("4 files,", "Identify the sender first.\n4 files,")), { cut: ["Identify the sender first."], add: [] });
  assert.match(mended(LINES.replace("b1.txt: no safe copy", "b1.txt: 4 of 88123 rows, no safe copy")).add.join(), /quarantined: b1\.txt/);
  assert.deepEqual(mended(LINES.replace("Leave the place out.", "\n   Quote it.")).cut, ["   Quote it."], "advice on a line of its own");
});
test("a brief that needs more than that goes back to the agent", () => {
  assert.equal(mended("Now compiling the summary."), null);
  assert.equal(mended(BRIEF.replace("29535218", "29535219")), null, "one line about four files is not cut");
  assert.equal(mended(`${LINES}\n${LINES}`), null, "twice");
  assert.equal(mended(LINES + "\nMinutes-9.docx: hold.".repeat(1) + Array.from({ length: 7 }, (_, i) => `\nRow 8812${i}.`).join("")), null, "too much");
});
test("the reporter sees which lines went and why", async () => {
  const { turn, send, woken } = await plugged(writtenUp()), wrong = LINES.replace("29535218", "29535219");
  turn(wrong);
  const out = send(wrong.replace("\n\nMEDIA:tips/clean/01.pdf", ""));
  assert.equal(woken.length, 0);
  assert.ok(!/29535219\. Do not/.test(out), out);
  assert.match(out, /I took 1 line out of this brief, because 29535219 is in none of the notes\. From the tools' notes instead:_\n- 11-scan\.pdf: .*29535218/);
});
test("a brief with a mistake in it is held back and the agent woken, twice at most", async () => {
  const { turn, send, woken } = await plugged(writtenUp()), wrong = BRIEF.replace("29535218", "29535219");
  turn(wrong);
  assert.equal(send(wrong), null);
  assert.equal(woken.length, 1);
  assert.match(woken[0].said, /^Desk check: .*29535219 is in none of the notes/s);
  assert.deepEqual(woken[0].to, { agentId: "desk", sessionKey: "a" });
  turn("Now compiling the summary.");
  assert.equal(send("Now compiling the summary."), null);
  turn(wrong);
  assert.match(send(wrong), /could not get this brief right: 29535219 is in none/);
  assert.equal(woken.length, 2);
  turn("The photo is the one that worries me most.");
  assert.equal(send("The photo is the one that worries me most."), "The photo is the one that worries me most.", "and no second brief is owed");
});
test("with a brief laid out by the tools, that is what the agent is asked for, and what goes out when it fails", async () => {
  const ws = writtenUp(), { turn, send, woken } = await plugged(ws), wrong = BRIEF.replace("29535218", "29535219");
  fs.writeFileSync(path.join(ws, "tips/reports/digest.txt"), `4 files: 3 safe copies ready\n1. 12-photo.jpg | a position\nNEXT: every note is written. Your next message is the brief.\n${LINES}\n`);
  assert.equal(factsOf(ws).draft, LINES);
  assert.deepEqual(problems(factsOf(ws).draft, factsOf(ws), { owed: true }), []);
  for (let i = 0; i < 2; i++) {
    turn(wrong);
    assert.equal(send(wrong), null);
  }
  assert.match(woken[0].said, /29535219 is in none of the notes\..*laid it out: send it as it stands/s);
  assert.ok(woken[0].said.endsWith(LINES) && !/What the tools found|step 5/.test(woken[0].said), woken[0].said);
  turn(wrong);
  const out = send(wrong);
  assert.ok(out.startsWith("4 files, 3 safe copies.\n1. 12-photo.jpg: taken at") && !/MEDIA:/.test(out) && !out.replace(/_Desk guard.*/s, "").includes("29535219"), out);
  assert.match(out, /\n\n_Desk guard: this is the brief as the tools laid it out\. The agent's own .*: 29535219 is in none of the notes\._$/);
  turn("Good morning.");
  assert.equal(send("Good morning."), "Good morning.", "and it counts as delivered");
});
test("a corrected brief goes out as it is, and new notes start the count again", async () => {
  const ws = writtenUp(), { turn, send, woken } = await plugged(ws), wrong = BRIEF.replace("29535218", "29535219");
  for (const n of [1, 2]) {
    turn(wrong);
    assert.equal(send(wrong), null);
    turn(BRIEF);
    assert.equal(send(BRIEF), BRIEF);
    assert.equal(woken.length, n);
    fs.appendFileSync(path.join(ws, "tips/notes/b1.txt.md"), "more");
  }
  assert.ok(fs.existsSync(path.join(ws, "tips/reports/.told.json")));
});
test("what a brief leaves out is added under it, without asking the agent", async () => {
  const { turn, send, woken } = await plugged(writtenUp()), short = BRIEF.replace(/ b1.*/, "");
  turn(short);
  const out = send(short);
  assert.ok(out.startsWith(short));
  assert.match(out, /the agent left this out, so I add it from the tools' notes\._\n- No safe copy, quarantined: b1\.txt$/);
  assert.equal(woken.length, 0);
});
test("an agent that cannot be woken still gets its brief out, with the mistake named", async () => {
  const { turn, send } = await plugged(writtenUp(), { wakes: false }), wrong = BRIEF.replace("29535218", "29535219");
  turn(wrong);
  assert.match(send(wrong), /could not get this brief right: 29535219/);
});
const BROKE = "Repetitive output stopped. Shorten or rephrase your request before retrying.";
test("a turn that breaks off is taken up again twice, then the reporter gets the tools' list", async () => {
  const ws = writtenUp(), { turn, send, post, woken } = await plugged(ws), error = { isError: true }, wrong = "Now compiling the summary.";
  fs.writeFileSync(path.join(ws, "tips/reports/digest.txt"), "4 files: 3 safe copies ready\nNEXT: the brief");
  turn(wrong);
  assert.equal(send(wrong), null);
  assert.equal(send(BROKE, { runId: "x1", payload: error }), null);
  assert.equal(send(BROKE, { runId: "x1", payload: error }), null, "the same error twice is one turn");
  assert.equal(send("The model did not answer.", { runId: "x2", payload: error }), null);
  assert.equal(woken.length, 3);
  assert.match(woken[1].said, /^Desk check: your last turn broke off before you had answered \("Repetitive output stopped\..*carry on with the skill/);
  const out = send(BROKE, { runId: "x3", payload: error });
  assert.match(out, /^Repetitive output stopped\..*\n\n_Desk guard: the agent broke off before it had finished\. Its notes and safe copies.*\n4 files: 3 safe copies ready$/s);
  assert.equal(await post(out), out, "and the second hook leaves that as it is");
  turn(BRIEF);
  assert.equal(send(BRIEF), BRIEF, "a brief that comes after all is a brief");
});
const NOTHING = "No answer was returned. Ask again if you still need one.";
test("a turn that ends with nothing said is taken up again, and the reporter does not see it", async () => {
  // L13: the scan was still running, the model polled it three times and answered with nothing
  const scanning = writtenUp();
  for (const d of ["reports", "notes", "clean"]) fs.rmSync(path.join(scanning, "tips", d), { recursive: true, force: true });
  const { turn, send, woken } = await plugged(scanning);
  turn("");
  assert.equal(send(NOTHING), null);
  assert.equal(woken.length, 1);
  assert.match(woken[0].said, /still running, answer NO_REPLY and wait/);
  // a finished batch whose brief is owed: the same, and it is not asked for twice
  const { turn: turn2, send: send2, woken: woken2 } = await plugged(writtenUp());
  turn2("");
  assert.equal(send2(NOTHING), null);
  assert.equal(woken2.length, 1);
  turn2(BRIEF);
  assert.equal(send2(BRIEF), BRIEF);
  // asked often enough, it goes out with the guard's line, and the second hook leaves that alone
  const { send: send3, post: post3, woken: woken3 } = await plugged(writtenUp());
  assert.equal(send3(NOTHING, { runId: "e1" }), null);
  assert.equal(send3(NOTHING, { runId: "e2" }), null);
  const out = send3(NOTHING, { runId: "e3" });
  assert.match(out, /^No answer was returned\..*\n\n_Desk guard: the agent broke off/s);
  assert.equal(await post3(out), out);
  assert.equal(woken3.length, 2);
});
test("what is not a turn that broke off goes out as it is", async () => {
  const { turn, send, post, woken } = await plugged(writtenUp()), error = { isError: true };
  turn(BRIEF);
  assert.equal(send("\u26a0\ufe0f Exec failed: exit 1", { payload: error }), "\u26a0\ufe0f Exec failed: exit 1", "a tool's error, in a turn that did answer");
  assert.equal(send(BRIEF), BRIEF);
  assert.equal(send("\u2699\ufe0f Agent was aborted.", { runId: "y", payload: error }), "\u2699\ufe0f Agent was aborted.", "the reporter stopped it");
  assert.equal(send("The model wrote: Repetitive output stopped.", { runId: "z" }), "The model wrote: Repetitive output stopped.");
  assert.equal(woken.length, 0);
  const night = await post(BROKE, { key: "agent:desk:cron:7:run:1" });
  assert.match(night, /^Repetitive output stopped.*\n\n_Desk guard: the agent broke off before it had finished\._$/s, "nothing wakes the night watch, and this brief had gone out");
  assert.equal(woken.length, 0);
});
test("a tool's error does not take the note that was meant for the brief", async () => {
  const { turn, send } = await plugged(writtenUp()), short = BRIEF.replace(/ b1.*/, "");
  turn(short);
  assert.equal(send("\u26a0\ufe0f Exec failed", { payload: { isError: true } }), "\u26a0\ufe0f Exec failed");
  assert.match(send(short), /the agent left this out/);
});
test("a brief that failed in one conversation does not mark another's reply", async () => {
  const { turn, send } = await plugged(writtenUp(), { wakes: false }), night = "agent:desk:cron:1", chat = "agent:desk:mattermost:2";
  const bad = "Four files came in overnight and I have looked at all of them for you, they are fine.";
  turn(bad, { key: night });
  assert.equal(send("The photo is the one that worries me most.", { key: chat }), "The photo is the one that worries me most.");
  assert.match(send(bad, { key: "agent:desk:mattermost:channel", runId: undefined }), /could not get this brief right/, "delivered under the channel's name, it is still marked");
  assert.equal(send("Good morning.", { key: night }), "Good morning.", "and only once");
});
test("a brief with no advice in the notes waits for that first, once", async () => {
  const { turn, send, woken } = await plugged(writtenUp(""));
  turn(BRIEF);
  assert.equal(send(BRIEF), null);
  assert.match(woken[0].said, /4 of the notes have no line/);
  turn(BRIEF);
  assert.equal(send(BRIEF), BRIEF, "then the brief is judged as it is");
});
test("an answer before anything was written up waits for the notes, three times at most", async () => {
  const ws = writtenUp(), { turn, send, woken } = await plugged(ws), sha = "ab".repeat(32), said = "The processing is complete. Here is a brief summary of the notable findings.";
  const report = path.join(ws, "tips/reports/b1.txt.json"), was = fs.existsSync(report) ? JSON.parse(fs.readFileSync(report, "utf8")) : { findings: [] };
  fs.writeFileSync(report, JSON.stringify({ ...was, sha256: sha }));
  assert.deepEqual(factsOf(ws).unwritten, ["b1.txt"]);
  for (let i = 0; i < 3; i++) {
    turn(said);
    assert.equal(send(said), null);
  }
  assert.match(woken[0].said, /^Desk check: your answer was not sent to the reporter: 1 of the files .*NEXT.*\n\nunburnt notes tips\/inbox$/s);
  turn(said);
  assert.match(send(said), /^The processing is complete\..*\n\n_Desk guard: the agent never wrote the notes for 1 of the files, so nothing has checked this answer\./s);
  assert.equal(woken.length, 3);
  fs.appendFileSync(path.join(ws, "tips/notes/b1.txt.md"), `\n_File: sha256 ${sha}_\n`);
  turn(BRIEF);
  assert.equal(send(BRIEF), BRIEF, "with the note there, the brief is a brief");
});
test("a command that came before the sandbox was made is asked for again, three times at most", async () => {
  const { turn, send, woken } = await plugged(desk()), no = "The skill failed, sorry about that, there is nothing I can do.";
  const messages = [{ role: "toolResult", content: '{"status":"error","error":"Staging rootfs tar"}' }];
  for (let i = 0; i < 3; i++) {
    turn(no, { messages });
    assert.equal(send(no), null);
  }
  turn(no, { messages });
  assert.equal(send(no), no);
  assert.equal(woken.length, 3);
});
test("a new note means a new brief is owed", () => {
  const ws = writtenUp(), before = factsOf(ws).mark;
  fs.appendFileSync(path.join(ws, "tips/notes/b1.txt.md"), "more");
  assert.notEqual(factsOf(ws).mark, before);
  assert.equal(factsOf(desk()).mark, null);
});
test("a command that ran before the sandbox was made is run again, a real failure is not", () => {
  const got = (text) => [{ role: "user", content: "New files" }, { role: "toolResult", content: [{ type: "text", text }] }, { role: "assistant", content: "It failed." }];
  assert.ok(stillStarting(got(`{"status":"error","tool":"exec","error":"Staging rootfs tar $OPENCLAW_STATE_DIR/images/unburnt-rootfs.tar for gateway 'openshell'"}`)));
  assert.ok(!stillStarting(got('{"status":"error","tool":"exec","error":"unburnt: no such file"}')));
  assert.ok(!stillStarting(got("20 files. The letter says: we are provisioning rootfs")));
  assert.ok(!stillStarting([...got('{"status":"error","error":"Staging rootfs tar"}'), { role: "toolResult", content: "20 files read" }]));
  assert.ok(!stillStarting(undefined));
});
test("the marks a model uses between its own messages do not reach the reporter", () => {
  assert.equal(guardReply({ text: "NO_REPLY<channel|>20 files, a <b> and a <c|d>" }, { workspace: desk() }).payload.text, "20 files, a <b> and a <c|d>");
});

test("a file has the same name on both sides, whatever bytes are in it", () => {
  const b = (...x) => Buffer.concat(x.map((y) => Buffer.from(y)));
  assert.equal(shown(b("caf", [0xe9], ".txt")), "caf\\xe9.txt");
  assert.equal(shown(b([0xe2, 0x82], "x", [0xff])), "\\xe2\\x82x\\xff");
  assert.equal(shown(b("exe.\u202efdp.html")), "exe.\\u202efdp.html");
  assert.equal(shown(b("two\nlines")), "two\\u000alines");
  assert.equal(shown(b("\u6f22\u5b57 \u{1f9ea} caf\u00e9.docx")), "\u6f22\u5b57 \u{1f9ea} caf\u00e9.docx");
  // sandbox/unburnt/contents.py: key, tested with the same names in test_notes.py
  assert.equal(key(`${"n".repeat(246)}.txt`), `${"n".repeat(40)}~372a5876`);
  assert.equal(key(`${"\u6f22".repeat(80)}.docx`), `${"\u6f22".repeat(40)}~56ca9666`);
  assert.equal(key("07-hr.docx"), "07-hr.docx");
});
