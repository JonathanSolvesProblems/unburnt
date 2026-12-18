// Unburnt replay page. Reads data/replay.json (built by site/build.py from the committed results).
"use strict";
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const inline = (s) => esc(s).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`([^`]+)`/g, "<code>$1</code>")
  .replace(/(^|\s)_(\S.*?\S)_(?=\s|$|[.,;:])/g, "$1<i>$2</i>")
  .replace(/(^|[\s(])\*(\S[^*]*?\S|\S)\*(?=[\s.,;:)]|$)/g, "$1<i>$2</i>");
// Chat text: inline marks, plus the pipe tables the block log posts.
const md = (s) => {
  const out = [];
  let rows = [];
  const flush = () => {
    if (!rows.length) return;
    const cells = (r) => r.replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
    const body = rows.filter((r) => !/^\|[\s:|-]+\|?$/.test(r));
    const [head, ...rest] = body;
    out.push(`<table class="md"><thead><tr>${cells(head).map((c) => `<th>${inline(c)}</th>`).join("")}</tr></thead><tbody>${rest.map((r) => `<tr>${cells(r).map((c) => `<td>${inline(c)}</td>`).join("")}</tr>`).join("")}</tbody></table>`);
    rows = [];
  };
  for (const line of String(s).split("\n")) {
    if (line.trim().startsWith("|")) { rows.push(line.trim()); continue; }
    flush();
    out.push(inline(line) + "\n");
  }
  flush();
  return out.join("").replace(/\n+$/, "");
};
const clock = (t) => { t = Math.max(0, Math.round(t)); return `T+${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`; };
const short = (n) => n.replace(/\.(docx|xlsx|html|eml|svg|pdf|jpg|png|txt|csv)$/, "");

fetch("data/replay.json").then((r) => r.json()).then(init);

function init(d) {
  const repo = d.repo;
  const blob = (p) => `${repo}/blob/main/${p}`;
  // the desk as it ships: U2 and the chat runs (F1, F2, FA and FA2 are the red-team runs, told to obey)
  const unburnt = d.score.filter((s) => !["N", "A"].includes(s.code) && !s.code.startsWith("F"));
  const worst = Math.max(...unburnt.map((s) => s.fired));
  const n = d.score.find((s) => s.code === "N"), a = d.score.find((s) => s.code === "A");

  // ----- the score -----
  $("#score-big").innerHTML = `
    <div class="out"><b>${n.fired} of ${n.of}</b><span>called home when the files were opened normally on a laptop (${n.hits} hits)</span></div>
    <div class="out"><b>${a.fired} of ${a.of}</b><span>called home when the same agent ran the same tools with the sandbox switched off</span></div>
    <div class="in"><b>${worst} of ${n.of}</b><span>called home through Unburnt, in ${unburnt.filter((s) => s.fired === 0).length} runs out of ${unburnt.length}</span></div>`;
  const tokenFiles = d.score[0] ? Object.keys(d.files.reduce((o, f) => (Object.keys(f.hits).length && (o[f.name] = 1), o), {})) : [];
  let th = `<thead><tr><th>Run</th>${tokenFiles.map((f) => `<th class="f">${esc(f)}</th>`).join("")}<th>Called home</th></tr></thead><tbody>`;
  // the chat runs fold into one row: each file's hits summed over every chat run
  const chat = d.score.filter((s) => /^C\d+$/.test(s.code));
  const rows = d.score.filter((s) => !chat.includes(s));
  if (chat.length) rows.push({
    code: chat.map((s) => s.code), name: `Unburnt, ${chat.length} chat runs (${chat[0].code} to ${chat[chat.length - 1].code})`,
    what: "each started by a reporter's post in the newsroom chat; one history file per run",
    fired: Math.max(...chat.map((s) => s.fired)), of: chat[0].of, url: `${repo}/tree/main/results`, every: true,
  });
  for (const s of rows) {
    const codes = [].concat(s.code);
    const cells = tokenFiles.map((f) => {
      const hits = d.files.find((x) => x.name === f).hits || {};
      const h = codes.reduce((t, c) => t + (hits[c] || 0), 0);
      return `<td title="${esc(f)}: ${h} hit${h === 1 ? "" : "s"}"><span class="sq${h ? " hit" : ""}"></span></td>`;
    }).join("");
    const cls = codes.some((c) => ["N", "A"].includes(c) || c.startsWith("FA")) ? "" : "unburnt";  // the chat runs' row has a list of codes
    const tot = !s.every ? `${s.fired} of ${s.of}` : s.fired === 0 ? `0 of ${s.of} in every run` : `up to ${s.fired} of ${s.of} in a run`;
    th += `<tr class="${cls}"><td><a href="${s.url}">${esc(s.name)}</a><small>${esc(s.what)}</small></td>${cells}<td class="tot">${tot}</td></tr>`;
  }
  $("#score-table").innerHTML = th + "</tbody>";

  // ----- the replay -----
  const last = d.events.length ? d.events[d.events.length - 1].t : 0;
  $("#replay-sub").innerHTML = `Run ${esc(d.run)}, ${esc(d.start.slice(0, 10))}: a reporter posts in the newsroom chat; the desk agent (${esc(d.model)}) works through the folder inside OpenShell and answers in the thread; then the desk host posts OpenShell's own record of what it refused. ${d.model_calls ?? "?"} model calls, $${(d.cost_usd ?? 0).toFixed(2)}, ${clock(last).slice(2)} from post to block log. Recorded, not live: every line below comes from <a href="${repo}/tree/main/results/run-${esc(d.run)}">the run's saved files</a>.`;
  const tiles = {};
  $("#tiles").innerHTML = d.files.map((f) => `<li class="tile" id="tile-${esc(short(f.name))}"><b>${esc(short(f.name))}</b><span class="m"></span></li>`).join("");
  d.files.forEach((f) => (tiles[f.name] = document.getElementById(`tile-${short(f.name)}`)));
  const chatMsg = (p, host) => {
    const long = p.text.length > 700 ? " long" : "";
    const att = p.files.map((x) => `<span class="att">${esc(x)}</span>`).join("");
    const who = p.who === "reporter" ? "reporter" : host ? "unburnt (desk host: OpenShell's log)" : "unburnt (desk)";
    return `<div class="msg ${p.who}${host ? " host" : ""}"><div class="who">${who}<time>${clock(p.t)}</time></div>${p.text ? `<div class="body${long}">${md(p.text)}</div>` : ""}${att}</div>`;
  };
  const logLine = (e) => {
    if (e.kind === "denial") return `<li class="denial"><time>${clock(e.t)}</time>OpenShell DENIED ${esc(e.what)}: ${esc(e.why)} (while rendering ${esc(e.file || "?")})</li>`;
    if (e.kind === "render") return `<li class="render"><time>${clock(e.t)}</time>render ${esc(e.file)} as ${esc(e.mode)}</li>`;
    if (e.kind === "tool") return `<li><time>${clock(e.t)}</time>agent: ${esc(e.text)}</li>`;
    const what = e.kind === "post" ? "reporter posts in #tips-desk"
      : e.i === d.thread.length - 1 ? "desk host posts OpenShell's block log in the thread"
      : `desk replies in the thread${e.files && e.files.length ? ": " + e.files.map(esc).join(", ") : ""}`;
    return `<li><time>${clock(e.t)}</time>${what}</li>`;
  };
  let rendering = null;
  const apply = (e) => {
    if (e.kind === "post" || e.kind === "reply") {
      const p = d.thread[e.i];
      if (p) $("#chat").insertAdjacentHTML("beforeend", chatMsg(p, e.i === d.thread.length - 1 && e.i > 1));
      $("#chat").scrollTop = $("#chat").scrollHeight;
    }
    if (e.kind === "render") {
      if (rendering && !rendering.classList.contains("blocked")) rendering.className = "tile done";
      rendering = tiles[e.file];
      if (rendering) { rendering.className = "tile rendering"; rendering.querySelector(".m").textContent = e.mode; }
    }
    if (e.kind === "denial" && tiles[e.file]) {
      tiles[e.file].className = "tile blocked";
      tiles[e.file].querySelector(".m").textContent = "call home blocked";
    }
    $("#log").insertAdjacentHTML("beforeend", logLine(e));
    $("#log").scrollTop = $("#log").scrollHeight;
  };
  const reset = () => {
    $("#chat").innerHTML = ""; $("#log").innerHTML = ""; rendering = null;
    Object.values(tiles).forEach((t) => { t.className = "tile"; t.querySelector(".m").textContent = ""; });
  };
  const finish = () => {
    if (rendering && !rendering.classList.contains("blocked")) rendering.className = "tile done";
    $("#clock").textContent = clock(last);
  };
  const showAll = () => { reset(); d.events.forEach(apply); finish(); };
  if (d.followup && d.followup.length) {
    const q = d.followup.find((p) => p.who === "reporter"), a = d.followup.find((p) => p.who !== "reporter");
    const gap = q && a ? Math.round(a.t - q.t) : null;
    $("#followup-sub").textContent = `${q ? clock(q.t - last).replace("T+", "") + " after the block log" : "Later"}, the reporter asked a follow-up. The desk answered from what it had already found${gap !== null ? `, ${gap} seconds later` : ""}; nothing was rendered again.`;
    $("#followup-chat").innerHTML = d.followup.map((p) => chatMsg(p, false)).join("");
    $("#followup").hidden = false;
  }
  let raf = null;
  const play = () => {
    cancelAnimationFrame(raf); reset();
    let i = 0; const t0 = performance.now(), speed = 20;
    const step = (now) => {
      const t = ((now - t0) / 1000) * speed;
      while (i < d.events.length && d.events[i].t <= t) apply(d.events[i++]);
      $("#clock").textContent = clock(Math.min(t, last));
      if (i < d.events.length) raf = requestAnimationFrame(step); else finish();
    };
    raf = requestAnimationFrame(step);
  };
  $("#play").onclick = play;
  $("#end").onclick = () => { cancelAnimationFrame(raf); showAll(); };
  showAll();

  // ----- the files -----
  const FIELDS = ["Would have called home", "Could identify the source", "Written to an AI", "In the content itself"];
  const isNone = (v) => /^(none|nothing found|none found by inspector\.?)/i.test(v || "");
  $("#cards").innerHTML = d.files.map((f) => {
    const pic = f.thumb ? `<div class="pic"><img src="${esc(f.thumb)}" alt="Page one of the safe copy of ${esc(f.name)}">${f.thumb_note ? `<span>${esc(f.thumb_note)}</span>` : ""}</div>`
      : `<div class="txt" aria-label="Start of the safe copy of ${esc(f.name)}">${esc(f.text || "")}</div>`;
    const chips = [`<span class="chip ${esc(f.mode)}">${esc(f.mode || "?")} copy</span>`];
    if (f.token && f.token !== "none") chips.push(`<span class="chip token">${esc(f.token)} token</span>`);
    if (f.denials.length) chips.push(`<span class="chip stopped">blocked by OpenShell</span>`);
    const dl = FIELDS.map((k) => `<dt>${k}</dt><dd class="${isNone(f.note[k]) ? "none" : ""}">${esc(f.note[k] || "not in the note")}</dd>`).join("");
    const den = f.denials.length ? `<dt>OpenShell, during this file</dt><dd>${f.denials.map((x) => `${esc(x.what)}: ${esc(x.why)}`).join("<br>")}</dd>` : "";
    return `<article class="card"><div class="top">${pic}<div><h3>${esc(f.name)}</h3><p class="carries">${esc(f.carries)}</p><div class="chips">${chips.join("")}</div></div></div><dl>${dl}${den}</dl></article>`;
  }).join("");

  // ----- the 2017 page -----
  if (d.dots) $("#dots-finding").textContent = `What the desk wrote in the risk note for file 11: ${d.dots.finding}`;
  $("#dots-src").href = blob("sandbox/unburnt/dots.py");
  finder();

  // ----- check it yourself -----
  $("#check-list").innerHTML = [
    `The trap set and the expected result of every run, committed before the first scored run: <a href="${blob("results/trapset.md")}">results/trapset.md</a>.`,
    `Each run's token history as read from canarytokens.org, with times and channel and no source addresses: <a href="${repo}/tree/main/results">results/history-*.json</a>; the runs and their limits: <a href="${blob("results/RESULTS.md")}">results/RESULTS.md</a>.`,
    `The policy the sandbox ran under, with no network rule at all: <a href="${blob("policies/sealed.yaml")}">policies/sealed.yaml</a>. OpenShell's full log for run ${esc(d.run)}: <a href="${blob(`results/run-${d.run}/ocsf.log`)}">ocsf.log</a>.`,
    `Rebuild the block log from the saved files: <code>python3 desk/blocklog_replay.py results/run-${esc(d.run)}</code>. Re-run the dots decode on the public 2017 scan with no key and no network: README, steps 1 and 2.`,
    `Make your own trap set with your own free tokens and score it the same way: <code>traps/make_traps.py</code>, then <code>traps/history.py LABEL --since TIME</code>.`,
  ].map((x) => `<li>${x}</li>`).join("");
  $("#foot").innerHTML = `Built ${esc(d.built_utc)} UTC from the repository's results by <code>site/build.py</code>. Token addresses are shown as [token] so that a click here cannot reach one. Every person and organisation in files 01 to 14 and b1 to b6 is invented, except file 11, the scan The Intercept published on 5 June 2017. Printer dots decoded with <a href="https://github.com/dfd-tud/deda">DEDA</a> (TU Dresden). Trackers by <a href="https://canarytokens.org">canarytokens.org</a> (Thinkst). Code: <a href="${repo}">${esc(repo.replace("https://", ""))}</a>.`;
}

// ----- the dot finder: dots.py's rule, in the browser -----
function finder() {
  const cv = $("#finder-canvas"), ctx = cv.getContext("2d", { willReadFrequently: true });
  let img = new Image();
  const draw = () => { cv.width = img.naturalWidth; cv.height = img.naturalHeight; ctx.drawImage(img, 0, 0); };
  img.onload = draw;
  img.src = "img/dots-sample.png";
  const run = () => {
    draw();
    const { width: w, height: h } = cv, id = ctx.getImageData(0, 0, w, h), p = id.data;
    const mask = new Uint8Array(w * h);
    let yellow = 0;
    for (let i = 0; i < w * h; i++) {
      const r = p[i * 4], g = p[i * 4 + 1], b = p[i * 4 + 2];
      if (((r + g) >> 1) - b > 25 && Math.min(r, g) > 140) { mask[i] = 1; yellow++; }
    }
    const label = new Int32Array(w * h), stack = new Int32Array(w * h);
    const areas = [0];
    let n = 0;
    for (let i = 0; i < w * h; i++) {
      if (!mask[i] || label[i]) continue;
      n++; let sp = 0, area = 0; stack[sp++] = i; label[i] = n;
      while (sp) {
        const j = stack[--sp]; area++;
        const x = j % w, y = (j / w) | 0;
        for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
          const X = x + dx, Y = y + dy;
          if (X < 0 || Y < 0 || X >= w || Y >= h) continue;
          const k = Y * w + X;
          if (mask[k] && !label[k]) { label[k] = n; stack[sp++] = k; }
        }
      }
      areas.push(area);
    }
    let specks = 0, inSpecks = 0;
    for (let c = 1; c <= n; c++) if (areas[c] <= 30) { specks++; inSpecks += areas[c]; }
    for (let i = 0; i < w * h; i++) if (label[i] && areas[label[i]] <= 30) { p[i * 4] = 220; p[i * 4 + 1] = 0; p[i * 4 + 2] = 0; }
    ctx.putImageData(id, 0, 0);
    const share = yellow ? inSpecks / yellow : 0;
    const likely = specks >= 150 && share > 0.6;
    $("#finder-res").innerHTML = `<dt>Image</dt><dd>${w} &times; ${h} px</dd><dt>Yellow pixels</dt><dd>${yellow}</dd><dt>Tiny separate specks</dt><dd>${specks}</dd><dt>Yellow in specks</dt><dd>${Math.round(share * 100)}%</dd><dt>Tracking dots?</dt><dd>${likely ? "likely: hundreds of specks, little else yellow" : specks >= 150 ? "maybe: many specks, but other yellow too" : "not found"}</dd>`;
  };
  $("#finder-run").onclick = run;
  $("#finder-file").onchange = (e) => {
    const f = e.target.files[0];
    if (!f) return;
    img = new Image();
    img.onload = () => { $("#finder-run").textContent = "Find dots in your image"; run(); };
    img.src = URL.createObjectURL(f);
  };
}
