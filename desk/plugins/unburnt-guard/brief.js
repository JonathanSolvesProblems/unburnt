// The brief is the one thing on the desk the model writes in its own words, so it is read back against
// what the tools wrote down before the reporter sees it. No OpenClaw in here: tests/test_guard.mjs.
//
// It goes back to the agent when a number in it is in none of the notes, when it names a file that does
// not exist, or when a batch of files was just written up and the answer is not a brief about them. A
// small local model did all of that to me: it announced "now compiling the summary" and stopped.
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";

const names = (dir) => {
  try {
    return fs.readdirSync(dir, { withFileTypes: true }).filter((e) => e.isFile() && !e.name.startsWith(".")).map((e) => e.name);
  } catch {
    return [];
  }
};
const text = (dir, f) => {
  const st = fs.lstatSync(path.join(dir, f));
  return st.isFile() && st.size < 2_000_000 ? fs.readFileSync(path.join(dir, f), "utf8") : "";
};

/** What the desk's tools have written about the files in the inbox. */
export function factsOf(workspace) {
  const at = (d) => path.join(workspace, "tips", d);
  const notes = names(at("notes")).filter((f) => f.endsWith(".md"));
  const noteText = notes.map((f) => text(at("notes"), f));
  const reports = names(at("reports")).filter((f) => f.endsWith(".json")).map((f) => text(at("reports"), f));
  return {
    files: names(at("inbox")),
    known: new Set(["inbox", "clean", "notes"].flatMap((d) => names(at(d)))),
    quarantined: notes.filter((f, i) => /^Safe copy: NONE, QUARANTINED/m.test(noteText[i])).map((f) => f.slice(0, -3)),
    // A checksum is not a finding, and it holds many digits.
    all: [...noteText, ...reports].join("\n").replace(/(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])/g, ""),
    digest: names(at("reports")).includes("digest.txt") ? text(at("reports"), "digest.txt").split("\nNEXT:")[0].slice(0, 6000) : "",
    // Changes when a note does, so the desk knows when it owes the reporter a new brief.
    mark: notes.length ? crypto.createHash("sha256").update(noteText.join("\n")).digest("hex") : null,
  };
}

const joined = (s) => s.replace(/(?<=\d)[^\w\s]+(?=\d)/g, "");
const sorted = (a) => a.map(Number).sort((x, y) => x - y).join();

/** Numbers of four digits or more that are in none of the facts, rounded or as the same date included. */
export function strangers(said, facts) {
  const have = joined(facts);
  const out = [];
  for (const [n] of said.matchAll(/\d(?:[\d.,:/-]*\d)?/g)) {
    const digits = n.replace(/\D/g, "");
    if (digits.length < 4 || have.includes(digits) || facts.includes(n)) continue;
    const decimals = /^\d+\.(\d+)$/.exec(n)?.[1].length;
    if (decimals && [...facts.matchAll(/\d+\.\d+/g)].some(([f]) => Number(f).toFixed(decimals) === n)) continue;
    const parts = n.split(/[/.-]/);
    if (parts.length === 3 && [...facts.matchAll(/\d{4}-\d\d-\d\d/g)].some(([d]) => sorted(d.split("-")) === sorted(parts))) continue;
    out.push(n);
  }
  return [...new Set(out)];
}

const FILE = /(?<![\w./\\-])[\w][\w.-]*\.(?:docx?|xlsx?|pptx?|pdf|jpe?g|png|svg|html?|eml|msg|csv|txt|md)\b/gi;

/** What is wrong with an answer. `owed` says a batch was written up and nobody has been told yet. */
export function problems(answer, facts, { owed = false, asked = "" } = {}) {
  const said = String(answer ?? "");
  const out = [];
  const odd = strangers(said, `${facts.all}\n${asked}`);
  if (odd.length) out.push({ kind: "number", what: odd, say: `${odd.join(", ")} ${odd.length > 1 ? "are" : "is"} in none of the notes` });
  const stems = [...facts.known].map((f) => f.toLowerCase());
  const ghosts = [...new Set((said.match(FILE) ?? []).filter((f) => !stems.some((k) => k === f.toLowerCase() || k.endsWith(f.toLowerCase())) && !asked.includes(f)))];
  if (ghosts.length) out.push({ kind: "file", what: ghosts, say: `there is no file called ${ghosts.join(", ")}` });
  if (owed) {
    const named = facts.files.filter((f) => said.includes(f) || said.includes(f.replace(/\.\w+$/, "")));
    const need = Math.min(3, facts.files.length);
    if (named.length < need) out.push({ kind: "missing", what: [], say: `it names ${named.length} of the ${facts.files.length} files, so it is not a brief yet` });
    const unsaid = facts.quarantined.filter((f) => !named.includes(f));
    if (unsaid.length && named.length >= need) out.push({ kind: "quarantine", what: unsaid, say: `it does not say that ${unsaid.join(", ")} got no safe copy` });
  }
  return out;
}
