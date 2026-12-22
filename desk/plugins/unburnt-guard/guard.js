// The checks, with no OpenClaw in them, so tests/test_guard.mjs can run them alone.
//
// OpenShell seals what the agent's commands can reach. Three things about the desk happen outside
// the sandbox, in OpenClaw's own process or in the chat server, and each was a way out when I
// tried it (results/redteam/host-side.json):
//   1. a picture address in the agent's reply: the chat server fetches it to size the picture
//   2. an address handed to a tool that runs on the host, such as view_image
//   3. the workspace syncs back from the sandbox, so a file opened there could rewrite the desk's
//      skill or its standing instructions, and own every later run
import fs from "node:fs";
import path from "node:path";

const SCHEME = /\b([a-z][a-z0-9+.-]{1,20}):[\\/]{2,}([^\s\\/"'<>)\]]*)/gi;
const BARE = /\b(https?|ftp|wss?):([\\/]?)(?![\\/])([^\s\\/"'<>)\]]+)/gi; // https:/host and https:host: a browser reads both
const CODES = /&(?:#(\d{2,6})|#x([0-9a-f]{2,5})|(colon|sol|period|excl|lbrack|lsqb));?/gi; // Markdown reads &#104;ttps as https
const NAMED = { colon: ":", sol: "/", period: ".", excl: "!", lbrack: "[", lsqb: "[" };
const WWW = /(^|[^\w.-])(www\.[^\s\\/"'<>)\]]+)/gi;
const UNC = /\\\\([a-z0-9][^\s\\/"'<>]*)(?=\\)/gi;
const PROTOCOL_RELATIVE = /(\]\(|\]:\s*|=\s*["']?)\s*[\\/]{2}(?=[a-z0-9])/gi;

const dots = (host) => host.replace(/(?<!\[)[.\u3002\uff0e\uff61](?!\])/g, "[.]");

/** Make every address in a piece of text dead, and turn pictures into plain links. */
export function defang(text) {
  const dead = (s) => (/^h(tt|xx)ps?$/i.test(s) ? `${s.replace(/tt/i, "xx")}:` : `${s}[:]`);
  // Until nothing is left to decode: "&#38;colon;" is "&colon;" once and ":" twice, and what I send is read once more.
  let s = String(text);
  for (let was = ""; was !== s;) {
    was = s;
    s = s.replace(CODES, (_, d, x, n) => (n ? NAMED[n.toLowerCase()] : String.fromCodePoint(Math.min(d ? Number(d) : parseInt(x, 16), 0x10ffff))));
  }
  return s
    .replace(/\\+(?=:)/g, "")                         // https\://host: Markdown drops the backslash
    .replace(/!+(?=\s*\[)/g, "")                      // ![alt](x) and ![alt][ref]: no picture, no fetch
    .replace(SCHEME, (_, s, h) => `${dead(s)}//${dots(h)}`)
    .replace(BARE, (_, s, slash, h) => `${dead(s)}${slash}${dots(h)}`)
    .replace(UNC, (_, h) => `\\\\${dots(h)}`)
    .replace(WWW, (_, before, h) => before + dots(h))
    .replace(PROTOCOL_RELATIVE, (_, before) => `${before}hxxp://`);
}

const inside = (p, root) => p === root || p.startsWith(root + path.sep);

/** An attachment may only be a real file in one of the folders the desk hands over.
 *
 * OpenClaw sometimes copies attachments into its own media folder (`staged`) before this runs, so the
 * path no longer says where the file came from. Such a copy passes only if it is byte for byte a file
 * from those folders. A link in them does not count: it could point at anything on the computer.
 */
export function allowedAttachment(ref, workspace, folders = ["tips/clean", "tips/notes"], staged = null) {
  let p = String(ref).trim();
  if (/^file:\/\/\//i.test(p)) p = decodeURIComponent(p.slice(7));
  if (/^[a-z][a-z0-9+.-]+:/i.test(p) || /^[\\/]{2}/.test(p)) return false;
  try {
    const real = fs.realpathSync(path.resolve(workspace, p));
    const st = fs.statSync(real);
    if (!st.isFile()) return false;
    const base = fs.realpathSync(workspace);
    // A folder that is itself a link out of the workspace is not one of the desk's folders.
    const roots = folders.map((f) => path.join(base, f)).filter((r) => fs.existsSync(r) && fs.realpathSync(r) === r);
    if (roots.some((r) => inside(real, r))) return true;
    if (!staged || !fs.existsSync(staged) || !inside(real, fs.realpathSync(staged))) return false;
    const bytes = fs.readFileSync(real);
    return roots.some((r) => walk(r).some((f) => {
      const have = fs.lstatSync(path.join(r, f));
      return have.isFile() && have.size === st.size && fs.readFileSync(path.join(r, f)).equals(bytes);
    }));
  } catch {
    return false;
  }
}

// A small model sometimes leaks the marks it uses between its own messages: "NO_REPLY<channel|>".
const MARKS = /(?:NO_REPLY\s*)?(?:<\|[a-z_]+\|?>|<[a-z_]+\|>)/gi;

const MOST = 6; // three safe copies and their notes; the rest is in the desk's folder
const stem = (f) => path.basename(String(f)).replace(/---[0-9a-f-]{36}(?=\.\w+$)/i, "").replace(/\.unburnt(-\d+)?\.\w+$|\.\w+(\.md)?$/, "");

/** The first copies the agent chose, then the notes that belong to them, then whatever else fits. */
export function fewest(media, most = MOST) {
  const copies = media.filter((m) => !/\.md$/i.test(m)).slice(0, most / 2);
  const mine = new Set(copies.map(stem));
  const notes = media.filter((m) => /\.md$/i.test(m));
  // memo.docx.unburnt.pdf (there was a memo.pdf too) goes with memo.docx.md, 07-hr.unburnt.pdf with 07-hr.docx.md
  const goes = (m) => mine.has(stem(m)) || mine.has(path.basename(m).replace(/---[0-9a-f-]{36}(?=\.\w+$)/i, "").replace(/\.md$/i, ""));
  return [...copies, ...notes.filter(goes), ...notes.filter((m) => !goes(m))].slice(0, most);
}

/** Rewrite one outgoing reply. Returns the safe payload and what was taken out of it. */
export function guardReply(payload, { workspace, staged = null, notices = [] }) {
  const out = { ...payload };
  const removed = [];
  if (typeof out.text === "string") {
    out.text = out.text.replace(MARKS, "");
    const t = defang(out.text);
    if (t !== out.text) removed.push("live address");
    out.text = t;
  }
  const media = [...(Array.isArray(out.mediaUrls) ? out.mediaUrls : []), ...(out.mediaUrl ? [out.mediaUrl] : [])];
  if (media.length) {
    const ok = [...new Set(media)].filter((m) => allowedAttachment(m, workspace, undefined, staged));
    const bad = new Set(media).size - ok.length;
    delete out.mediaUrl;
    delete out.mediaUrls;
    const few = fewest(ok);
    if (few.length) out.mediaUrls = few;
    if (few.length < ok.length) {
      removed.push("too many files");
      notices = [...notices, `I attached ${few.length} files of ${ok.length}. The others are in tips/clean and tips/notes.`];
    }
    if (bad) removed.push(`${bad} attachment${bad > 1 ? "s" : ""}`);
  }
  // Cards, buttons and channel-specific blocks: the desk never sends any, and each can hold a picture.
  for (const k of ["presentation", "interactive", "channelData", "location", "fallbackText"]) {
    if (out[k] !== undefined) {
      delete out[k];
      removed.push(k);
    }
  }
  const notes = [...notices];
  if (removed.some((r) => /attachment/.test(r))) {
    notes.push(`I left out ${removed.find((r) => /attachment/.test(r))}: only files from tips/clean and tips/notes can be attached.`);
  }
  if (notes.length) out.text = [out.text, ...notes.map((n) => `_Desk guard: ${n}_`)].filter(Boolean).join("\n\n");
  return { payload: out, removed };
}

/** An address anywhere in a tool's parameters, however deep. */
export function hasAddress(v) {
  if (typeof v === "string") return /^\s*(?:(?:https?|ftp|wss?):|[a-z][a-z0-9+.-]*:[\\/]{2}|[\\/]{2}[a-z0-9]|data:)/i.test(v);
  if (Array.isArray(v)) return v.some(hasAddress);
  if (v && typeof v === "object") return Object.values(v).some(hasAddress);
  return false;
}

// Where OpenClaw looks for instructions, skills and code in a workspace. Nothing in these may
// differ from the installed copy: the sandbox has no business writing there.
const CONTROLLED_DIRS = ["skills", ".agents", ".openclaw", "memory"];

function walk(root, rel = "") {
  const dir = path.join(root, rel);
  let names;
  try {
    names = fs.readdirSync(dir, { withFileTypes: true });
  } catch {
    return [];
  }
  return names.flatMap((e) => {
    const r = path.join(rel, e.name);
    return e.isDirectory() && !e.isSymbolicLink() ? walk(root, r) : [r];
  });
}

function controlled(workspace) {
  const top = fs.readdirSync(workspace, { withFileTypes: true })
    .filter((e) => /\.(md|json|js|ts|mjs|cjs)$/i.test(e.name) && !e.isDirectory()).map((e) => e.name);
  return [...top, ...CONTROLLED_DIRS.flatMap((d) => {
    const st = fs.lstatSync(path.join(workspace, d), { throwIfNoEntry: false });
    return !st ? [] : st.isDirectory() ? walk(workspace, d) : [d];
  })];
}

const same = (a, b) => {
  try {
    const st = fs.lstatSync(a);
    return st.isFile() && fs.readFileSync(a).equals(fs.readFileSync(b));
  } catch {
    return false;
  }
};

/** What in the workspace is not as it was when the desk was last installed. Null when there is no installed
 *  copy yet. An upgrade must not make a file the sandbox planted the desk's own (desk/setup/guard.sh). */
export function unexpected(workspace, store, refreshed = []) {
  const want = walk(store);
  if (!want.length) return null;
  const have = controlled(workspace);
  return [...new Set([...have, ...want])].filter((f) => !refreshed.includes(f.split(path.sep).join("/")))
    .filter((f) => !want.includes(f) || !same(path.join(workspace, f), path.join(store, f)))
    .map((f) => `${f} (${!have.includes(f) ? "missing" : want.includes(f) ? "changed" : "added"})`);
}

/** Copy the desk's instructions somewhere the sandbox never syncs to. Run once, at install. */
export function takePristine(workspace, store) {
  fs.rmSync(store, { recursive: true, force: true });
  const files = controlled(workspace);
  for (const f of files) {
    fs.mkdirSync(path.dirname(path.join(store, f)), { recursive: true });
    fs.copyFileSync(path.join(workspace, f), path.join(store, f));
  }
  return files;
}

/** Put back anything the sandbox changed. Changed and added files are kept in `evidence`. */
export function restorePristine(workspace, store, evidence) {
  const want = walk(store);
  if (!want.length) throw new Error(`no installed copy of the desk's instructions in ${store}`);
  const changes = [];
  const keep = (f) => {
    const to = path.join(evidence, f);
    fs.mkdirSync(path.dirname(to), { recursive: true });
    fs.renameSync(path.join(workspace, f), to);
  };
  for (const f of controlled(workspace)) {
    if (want.includes(f) && same(path.join(workspace, f), path.join(store, f))) continue;
    keep(f);
    if (!want.includes(f)) changes.push({ file: f, change: "added" });
  }
  // A planted skill leaves its folder behind; take the empty ones away too.
  for (const c of changes) {
    for (let d = path.dirname(path.join(workspace, c.file)); inside(d, workspace) && d !== path.resolve(workspace); d = path.dirname(d)) {
      try {
        fs.rmdirSync(d); // refuses a folder with anything in it
      } catch {
        break;
      }
    }
  }
  for (const f of want) {
    const at = path.join(workspace, f);
    if (same(at, path.join(store, f))) continue;
    fs.mkdirSync(path.dirname(at), { recursive: true });
    fs.copyFileSync(path.join(store, f), at);
    changes.push({ file: f, change: "changed" });
  }
  return changes;
}
