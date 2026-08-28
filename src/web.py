"""The desk you look at.

One self-contained page: no build step, no CDN, no framework. It reads
/api/station and draws the waveform from the peak array the producer stored at
mix time, so nothing has to download the audio just to render the picture.
"""

from __future__ import annotations

import os

_PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__STATION__ — always-on radio from __CITY__, now taking requests</title>
<meta name="description" content="An autonomous radio station that now takes requests. It writes, scores, composes and broadcasts on its own schedule, and cuts you a dedication on demand.">
<style>
  :root{
    --ink:#06080b; --panel:#0d1218; --panel2:#111823; --line:#1d2733;
    --text:#dbe1e8; --muted:#78859a; --amber:#ffb45c; --ember:#ff7a45; --green:#5ad19b;
    --serif:"Iowan Old Style",Georgia,"Times New Roman",serif;
    --mono:ui-monospace,SFMono-Regular,"SF Mono",Menlo,Consolas,monospace;
  }
  *{box-sizing:border-box}
  html,body{margin:0;padding:0}
  body{
    background:var(--ink); color:var(--text); font-family:var(--mono);
    font-size:14px; line-height:1.55; -webkit-font-smoothing:antialiased;
    background-image:radial-gradient(1200px 600px at 80% -10%, rgba(255,122,69,.10), transparent 60%),
                     radial-gradient(900px 500px at 10% 0%, rgba(255,180,92,.07), transparent 55%);
    background-attachment:fixed;
  }
  .wrap{max-width:1120px;margin:0 auto;padding:28px 20px 80px}
  a{color:var(--amber)}

  header{display:flex;flex-wrap:wrap;gap:18px;align-items:flex-end;justify-content:space-between;
         padding-bottom:20px;border-bottom:1px solid var(--line)}
  .brand{display:flex;align-items:center;gap:14px}
  .dial{width:38px;height:38px;border-radius:50%;border:1px solid var(--line);
        background:conic-gradient(from 210deg, var(--ember), var(--amber), #2a3442 70%);
        box-shadow:0 0 26px rgba(255,140,70,.28) inset, 0 0 0 6px rgba(255,140,70,.04)}
  h1{font-family:var(--serif);font-size:30px;letter-spacing:.01em;margin:0;font-weight:600}
  .sub{color:var(--muted);font-size:12px;letter-spacing:.14em;text-transform:uppercase;margin-top:2px}
  .onair{display:flex;align-items:center;gap:9px;border:1px solid var(--line);border-radius:999px;
         padding:7px 14px;background:var(--panel);font-size:11px;letter-spacing:.16em;text-transform:uppercase}
  .lamp{width:8px;height:8px;border-radius:50%;background:var(--ember);box-shadow:0 0 10px var(--ember);
        animation:pulse 2.6s ease-in-out infinite}
  @keyframes pulse{0%,100%{opacity:.35}50%{opacity:1}}

  .grid{display:grid;grid-template-columns:minmax(0,1.65fr) minmax(0,1fr);gap:20px;margin-top:22px}
  @media (max-width:900px){.grid{grid-template-columns:1fr}}
  .card{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:20px}
  .card + .card{margin-top:18px}
  .label{font-size:10px;letter-spacing:.2em;text-transform:uppercase;color:var(--muted);margin-bottom:12px}

  .eyebrow{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:10px}
  .tag{font-size:10px;letter-spacing:.14em;text-transform:uppercase;color:var(--amber);
       border:1px solid rgba(255,180,92,.28);border-radius:999px;padding:3px 10px;background:rgba(255,180,92,.06)}
  .tag.dim{color:var(--muted);border-color:var(--line);background:transparent}
  h2{font-family:var(--serif);font-size:27px;line-height:1.25;margin:2px 0 4px;font-weight:600}

  .wave{width:100%;height:88px;display:block;margin:18px 0 10px;cursor:pointer;border-radius:6px}
  .transport{display:flex;align-items:center;gap:14px;flex-wrap:wrap}
  button.play{background:var(--amber);color:#1a1206;border:0;border-radius:999px;padding:11px 26px;
    font-family:var(--mono);font-size:12px;letter-spacing:.14em;text-transform:uppercase;cursor:pointer;font-weight:600}
  button.play:hover{background:#ffc27a}
  .time{color:var(--muted);font-size:12px;font-variant-numeric:tabular-nums}

  .seg{border-top:1px solid var(--line);padding:14px 0}
  .seg:first-of-type{border-top:0}
  .seg .name{font-size:10px;letter-spacing:.18em;text-transform:uppercase;color:var(--muted);margin-bottom:6px}
  .seg p{margin:0;font-family:var(--serif);font-size:16.5px;line-height:1.68;color:#e8edf3}
  .seg.piece p{font-size:18px}

  .rows{display:flex;flex-direction:column;gap:9px}
  .row{display:flex;justify-content:space-between;gap:14px;font-size:12.5px}
  .row span:first-child{color:var(--muted)}
  .chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px}
  .chip{border:1px solid var(--line);border-radius:6px;padding:4px 9px;font-size:12px;background:var(--panel2)}
  .chip.amber{border-color:rgba(255,180,92,.3);color:var(--amber)}
  .note{font-family:var(--serif);font-size:15px;line-height:1.6;color:#cfd6df;margin:0}
  .note.quote{border-left:2px solid var(--ember);padding-left:13px;color:#b9c2cd;font-size:14px}

  .meter{height:5px;border-radius:3px;background:#18202b;overflow:hidden;margin-top:5px}
  .meter i{display:block;height:100%;background:linear-gradient(90deg,var(--ember),var(--amber))}

  form.req{display:flex;flex-direction:column;gap:8px;margin-top:4px}
  input[type=text]{flex:1;min-width:0;background:var(--panel2);border:1px solid var(--line);color:var(--text);
    border-radius:8px;padding:10px 12px;font-family:var(--mono);font-size:13px}
  input[type=text]:focus{outline:none;border-color:rgba(255,180,92,.45)}
  .btns{display:flex;gap:8px}
  button.pin{flex:1;background:transparent;border:1px solid var(--line);color:var(--text);border-radius:8px;
    padding:10px 15px;font-family:var(--mono);font-size:12px;cursor:pointer}
  button.pin:hover:not(:disabled){border-color:rgba(255,180,92,.45);color:var(--amber)}
  button.pin.go{background:rgba(255,180,92,.1);border-color:rgba(255,180,92,.4);color:var(--amber);font-weight:600}
  button.pin.go:hover:not(:disabled){background:rgba(255,180,92,.18)}
  button.pin:disabled{opacity:.45;cursor:not-allowed}
  .hint{color:var(--muted);font-size:11.5px;margin-top:9px;line-height:1.5}
  .word{border:1px solid var(--line);border-radius:6px;padding:3px 9px;font-size:12px;background:var(--panel2)}
  .word.used{color:var(--muted);text-decoration:line-through;opacity:.65}
  .word.live{border-color:rgba(255,122,69,.42);color:var(--ember);text-decoration:none;opacity:1}

  /* The request line: a listener is watching this, so it narrates itself. */
  .live{margin-top:12px;border:1px solid rgba(255,122,69,.3);border-radius:10px;padding:13px;
        background:rgba(255,122,69,.05)}
  .live .stages{display:flex;flex-direction:column;gap:7px;margin-top:9px}
  .live .stage{display:flex;align-items:center;gap:9px;font-size:12px;color:var(--muted)}
  .live .stage b{width:7px;height:7px;border-radius:50%;background:#2b3745;flex:none}
  .live .stage.on{color:var(--amber)}
  .live .stage.on b{background:var(--amber);box-shadow:0 0 9px var(--amber);animation:pulse 1.4s ease-in-out infinite}
  .live .stage.done{color:var(--green)}
  .live .stage.done b{background:var(--green)}
  .live .said{font-family:var(--serif);font-size:14.5px;color:#cfd6df;margin:10px 0 0;line-height:1.6}

  .arch{display:flex;flex-direction:column;gap:2px;margin-top:4px}
  .arch button{display:flex;justify-content:space-between;gap:12px;width:100%;text-align:left;background:transparent;
    border:0;border-top:1px solid var(--line);color:var(--text);padding:11px 4px;cursor:pointer;font-family:var(--mono);font-size:13px}
  .arch button:hover{color:var(--amber)}
  .arch button.on{color:var(--amber)}
  .arch .when{color:var(--muted);font-size:11.5px;white-space:nowrap}

  footer{margin-top:36px;padding-top:20px;border-top:1px solid var(--line);color:var(--muted);font-size:12px;line-height:1.7}
  .empty{color:var(--muted);font-family:var(--serif);font-size:17px}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="brand">
      <div class="dial"></div>
      <div>
        <h1>__STATION__</h1>
        <div class="sub" id="tagline">broadcasting from __CITY__</div>
      </div>
    </div>
    <div class="onair"><span class="lamp"></span><span id="nextup">warming the valves</span></div>
  </header>

  <div class="grid">
    <div>
      <div class="card" id="nowplaying"><div class="empty">Tuning in…</div></div>
      <div class="card" id="script" hidden></div>
    </div>
    <div>
      <div class="card" id="score" hidden></div>
      <div class="card" id="context" hidden></div>
      <div class="card">
        <div class="label">The request line</div>
        <form class="req" id="reqform" autocomplete="off">
          <input type="text" id="word" maxlength="24" placeholder="one word" aria-label="One word">
          <input type="text" id="ded" maxlength="120" placeholder="dedicate it to someone (optional)" aria-label="Dedicate it to someone">
          <div class="btns">
            <button class="pin" type="button" id="pinbtn">Pin to board</button>
            <button class="pin go" type="submit" id="livebtn">Request live</button>
          </div>
        </form>
        <div class="hint" id="reqhint">Pin it and the next scheduled show answers it on air. Request it
          live and the station cuts you a dedication now — the schedule keeps running either way.</div>
        <div id="livebox"></div>
        <div class="chips" id="words"></div>
      </div>
      <div class="card" id="archivecard" hidden>
        <div class="label">Archive</div>
        <div class="arch" id="archive"></div>
      </div>
    </div>
  </div>

  <footer>
    <div>Nobody has to press play. Amazon EventBridge wakes an AWS Lambda on a schedule, the show is
    written and scored, Amazon Polly reads it, the music is synthesized in Python from the score, and the
    mix is published to Amazon S3 before anyone arrives. The request line is the one exception: it wakes
    the same producer asynchronously for a dedication, rationed in Amazon DynamoDB, and the schedule
    carries on regardless.</div>
    <div id="stamp" style="margin-top:8px"></div>
  </footer>
</div>

<script>
const $ = (id) => document.getElementById(id);
const audio = new Audio();
let data = null, current = 0, raf = 0;

const fmt = (s) => {
  if (!isFinite(s)) return "0:00";
  const m = Math.floor(s / 60), r = Math.floor(s % 60);
  return m + ":" + String(r).padStart(2, "0");
};
const esc = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, c => (
  {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const ago = (iso) => {
  const d = (Date.now() - new Date(iso).getTime()) / 1000;
  if (!isFinite(d)) return "";
  if (d < 3600) return Math.max(1, Math.round(d / 60)) + "m ago";
  if (d < 86400) return Math.round(d / 3600) + "h ago";
  return Math.round(d / 86400) + "d ago";
};

async function load() {
  const res = await fetch("api/station", { cache: "no-store" });
  data = await res.json();
  render();
}

function render() {
  const st = data.station, eps = data.episodes || [];
  $("tagline").textContent = "broadcasting from " + st.city + " · " + st.schedule;
  $("stamp").textContent = "Episode " + st.episode + " · script by " + st.writer +
    " · voice by Amazon Polly · music synthesized in Python";
  renderWords();
  if (!eps.length) {
    $("nowplaying").innerHTML = '<div class="empty">The station has not gone to air yet. ' +
      'The next scheduled broadcast will fill this space on its own.</div>';
    return;
  }
  if (current >= eps.length) current = 0;
  renderEpisode(eps[current]);
  renderArchive(eps);
  tick();
}

function renderEpisode(ep) {
  const played = audio.src && audio.src === ep.audio_url && !audio.paused;
  $("nowplaying").innerHTML = `
    <div class="eyebrow">
      <span class="tag">Episode ${ep.number}</span>
      <span class="tag dim">${esc(ep.form)}</span>
      <span class="tag dim">${esc(ep.trigger)}</span>
      <span class="tag dim">${ep.words} words</span>
    </div>
    <h2>${esc(ep.title)}</h2>
    <div class="time">${ago(ep.at)} · ${fmt(ep.duration)}</div>
    <canvas class="wave" id="wave"></canvas>
    <div class="transport">
      <button class="play" id="playbtn">${played ? "Pause" : "Play"}</button>
      <span class="time" id="clock">0:00 / ${fmt(ep.duration)}</span>
      <a class="time" href="${esc(ep.audio_url)}" download>download wav</a>
    </div>`;
  $("playbtn").onclick = () => toggle(ep);
  const cv = $("wave");
  cv.onclick = (e) => {
    if (audio.src !== ep.audio_url) return;
    const r = cv.getBoundingClientRect();
    audio.currentTime = ((e.clientX - r.left) / r.width) * (audio.duration || ep.duration);
  };
  drawWave(ep, 0);

  $("script").hidden = false;
  $("script").innerHTML = '<div class="label">Transcript</div>' + (ep.segments || []).map(s =>
    `<div class="seg ${s.key === "piece" ? "piece" : ""}">
       <div class="name">${esc(s.label)}</div><p>${esc(s.text)}</p></div>`).join("");

  const sc = ep.score || {}, tape = sc.tape || {}, tex = sc.texture || {};
  $("score").hidden = false;
  $("score").innerHTML = `
    <div class="label">Tonight's score</div>
    <div class="rows">
      <div class="row"><span>key</span><span>${esc(sc.key)} ${esc(sc.mode)}</span></div>
      <div class="row"><span>tempo</span><span>${esc(sc.bpm)} bpm</span></div>
      <div class="row"><span>pad</span><span>${esc(tex.pad || "warm")}</span></div>
      <div class="row"><span>percussion</span><span>${esc(tex.percussion || "brush")}</span></div>
    </div>
    <div class="chips">${(sc.progression || []).map(p => `<span class="chip amber">${esc(p)}</span>`).join("")}</div>
    ${meter("tape hiss", tape.hiss)}${meter("tape drive", tape.drive)}${meter("weather in the mix", sc.rain)}
    ${sc.note ? `<p class="note quote" style="margin-top:14px">${esc(sc.note)}</p>` : ""}`;

  const w = ep.weather || {}, mood = ep.mood || {};
  $("context").hidden = false;
  $("context").innerHTML = `
    <div class="label">The sky &amp; the note</div>
    <div class="rows">
      <div class="row"><span>over ${esc(ep.city)}</span><span>${esc(w.summary)}</span></div>
      <div class="row"><span>temperature</span><span>${w.temp_c == null ? "—" : esc(w.temp_c) + "°C"}</span></div>
      <div class="row"><span>wind</span><span>${w.wind_kmh == null ? "—" : esc(w.wind_kmh) + " km/h"}</span></div>
      ${mood.sentiment ? `<div class="row"><span>Comprehend reads</span><span>${esc(mood.sentiment.toLowerCase())}</span></div>` : ""}
      <div class="row"><span>request answered</span><span>${ep.request ? esc(ep.request) : "none pinned"}</span></div>
      ${ep.dedication ? `<div class="row"><span>dedicated to</span><span>${esc(ep.dedication)}</span></div>` : ""}
    </div>
    ${ep.answers_note ? `<div class="label" style="margin-top:18px">It was told to fix</div>
      <p class="note quote">${esc(ep.answers_note)}</p>` : ""}
    <div class="label" style="margin-top:18px">It left itself this note</div>
    <p class="note">${esc(ep.producer_note)}</p>`;
}

function meter(name, v) {
  const pct = Math.round(Math.max(0, Math.min(1, Number(v) || 0)) * 100);
  return `<div style="margin-top:11px"><div class="row"><span>${name}</span><span>${pct}%</span></div>
          <div class="meter"><i style="width:${pct}%"></i></div></div>`;
}

function renderArchive(eps) {
  $("archivecard").hidden = eps.length < 2;
  $("archive").innerHTML = eps.map((ep, i) =>
    `<button class="${i === current ? "on" : ""}" data-i="${i}">
       <span>${String(ep.number).padStart(3, "0")} · ${esc(ep.title)}</span>
       <span class="when">${ago(ep.at)}</span></button>`).join("");
  [...$("archive").querySelectorAll("button")].forEach(b => {
    b.onclick = () => { current = +b.dataset.i; audio.pause(); renderEpisode(data.episodes[current]); renderArchive(data.episodes); };
  });
}

function renderWords() {
  const rs = data.requests || [];
  $("words").innerHTML = rs.length
    ? rs.map(r => {
        const live = r.mode === "live";
        const cls = live ? "live" : (r.used ? "used" : "");
        const title = live
          ? `requested live${r.episode ? " · episode " + r.episode : ""}`
          : (r.used ? "answered by a scheduled show" : "waiting for the next scheduled show");
        return `<span class="word ${cls}" title="${esc(title)}">${live ? "&#9679; " : ""}${esc(r.word)}</span>`;
      }).join("")
    : '<span class="hint">The board is empty.</span>';
  if (data.station && data.station.live_requests === false) {
    $("livebtn").disabled = true;
    $("livebtn").textContent = "Line closed";
  }
}

function toggle(ep) {
  if (audio.src !== ep.audio_url) { audio.src = ep.audio_url; audio.currentTime = 0; }
  if (audio.paused) { audio.play(); } else { audio.pause(); }
  $("playbtn").textContent = audio.paused ? "Play" : "Pause";
  cancelAnimationFrame(raf);
  const step = () => {
    const ep2 = data.episodes[current];
    drawWave(ep2, audio.duration ? audio.currentTime / audio.duration : 0);
    const c = $("clock");
    if (c) c.textContent = fmt(audio.currentTime) + " / " + fmt(audio.duration || ep2.duration);
    if (!audio.paused) raf = requestAnimationFrame(step);
    else { const b = $("playbtn"); if (b) b.textContent = "Play"; }
  };
  step();
}

function drawWave(ep, progress) {
  const cv = $("wave");
  if (!cv) return;
  const dpr = window.devicePixelRatio || 1;
  const w = cv.clientWidth, h = cv.clientHeight;
  cv.width = w * dpr; cv.height = h * dpr;
  const g = cv.getContext("2d");
  g.scale(dpr, dpr);
  g.clearRect(0, 0, w, h);
  const peaks = ep.peaks || [];
  if (!peaks.length) return;
  const bw = w / peaks.length;
  peaks.forEach((p, i) => {
    const bh = Math.max(1.5, p * (h * 0.92));
    g.fillStyle = (i / peaks.length) <= progress ? "#ffb45c" : "#2b3745";
    g.fillRect(i * bw, (h - bh) / 2, Math.max(1, bw - 1.1), bh);
  });
}

function tick() {
  const next = data && data.station && data.station.next_broadcast;
  if (!next) { $("nextup").textContent = "on air"; return; }
  const left = new Date(next).getTime() - Date.now();
  $("nextup").textContent = left <= 0
    ? "next broadcast due"
    : "next broadcast in " + fmt(left / 1000);
}

// ------------------------------------------------------------- request line
// A dedication takes 40-90s to write, score, speak and mix. Rather than spin a
// blank spinner at the listener, poll the request record and say which of those
// the station is actually doing.
const STAGES = [
  ["accepted", "on the line"],
  ["writing",  "writing your dedication"],
  ["scoring",  "scoring and speaking it"],
  ["on-air",   "on air"],
];
let polling = 0;

function busy(on) {
  $("livebtn").disabled = on;
  $("pinbtn").disabled = on;
  $("livebtn").textContent = on ? "On the line…" : "Request live";
}

function renderLive(req) {
  const at = STAGES.findIndex(s => s[0] === req.status);
  if (req.status === "failed") {
    $("livebox").innerHTML = `<div class="live"><div class="label" style="margin:0">The line dropped</div>
      <p class="said">${esc(req.error || "The station could not finish that one. Your word is still on the board.")}</p></div>`;
    return;
  }
  $("livebox").innerHTML = `<div class="live">
    <div class="label" style="margin:0">Cutting a dedication · "${esc(req.word)}"</div>
    <div class="stages">${STAGES.map(([key, text], i) =>
      `<div class="stage ${i < at ? "done" : i === at ? "on" : ""}"><b></b><span>${text}</span></div>`).join("")}</div>
    ${req.status === "on-air" && req.title ? `<p class="said">"${esc(req.title)}" is playing now.</p>` : ""}
  </div>`;
}

async function poll(id, tries) {
  const res = await fetch("api/request?id=" + encodeURIComponent(id), { cache: "no-store" });
  const req = await res.json();
  if (req.error) { busy(false); return; }
  renderLive(req);

  if (req.status === "on-air") {
    busy(false);
    await load();
    const i = (data.episodes || []).findIndex(e => e.number === req.episode);
    if (i >= 0) { current = i; renderEpisode(data.episodes[i]); renderArchive(data.episodes); }
    return;
  }
  if (req.status === "failed" || tries <= 0) { busy(false); return; }
  polling = setTimeout(() => poll(id, tries - 1), 3000);
}

async function send(live) {
  const word = $("word").value.trim();
  if (!word) return;
  clearTimeout(polling);
  busy(true);

  const res = await fetch("api/request", {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ word, dedication: $("ded").value.trim(), live }),
  });
  const out = await res.json();

  if (out.error) {
    $("reqhint").textContent = out.error;
    $("livebox").innerHTML = "";
    busy(false);
    return;
  }

  $("word").value = "";
  if (!live) {
    $("ded").value = "";
    $("livebox").innerHTML = "";
    busy(false);
    $("reqhint").textContent = `"${out.word}" is on the board. The next scheduled broadcast will take it.`;
    load();
    return;
  }

  $("reqhint").textContent = "The producer is awake. This takes about a minute.";
  renderLive({ status: "accepted", word: out.word });
  // ~4 minutes of patience, comfortably past the producer's 300s ceiling.
  poll(out.id, 80);
}

$("pinbtn").onclick = () => send(false);
$("reqform").onsubmit = (e) => { e.preventDefault(); send(true); };

window.addEventListener("resize", () => { const ep = data && data.episodes && data.episodes[current]; if (ep) drawWave(ep, audio.duration ? audio.currentTime / audio.duration : 0); });
audio.addEventListener("ended", () => { const b = $("playbtn"); if (b) b.textContent = "Play"; });
setInterval(tick, 1000);
setInterval(load, 60000);
load();
</script>
</body>
</html>
"""


def station_html() -> str:
    return _PAGE.replace("__STATION__", os.environ.get("STATION_NAME", "Nocturne FM")).replace(
        "__CITY__", os.environ.get("CITY_NAME", "Karachi")
    )
