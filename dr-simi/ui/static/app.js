// Dr. Simi touchscreen: draws one screen from the brain's state; taps go back as commands.
// The physical buttons sit to the RIGHT of the screen, the camera UP-RIGHT, the pill tray BELOW.
"use strict";

const S = { state: null, today: null, settings: null, brain: "unknown", view: "main", connected: false, lastTouch: 0 };
const params = new URLSearchParams(location.search);
const kiosk = params.has("kiosk");
if (["today", "settings", "demo"].includes(params.get("view"))) S.view = params.get("view");   // handy for testing
if (kiosk) document.body.classList.add("kiosk");

const socket = io({ transports: ["websocket", "polling"] });
socket.on("connect", () => { S.connected = true; render(); });
socket.on("disconnect", () => { S.connected = false; render(); });
socket.on("state", (s) => { S.state = s; if (s && !["IDLE", "SNOOZED"].includes(s.state)) S.view = "main"; render(); });
socket.on("today", (t) => { S.today = t; render(); });
socket.on("settings", (s) => { S.settings = s; render(); });
socket.on("brain_status", (b) => { S.brain = b; render(); });

function send(cmd, extra = {}) { socket.emit("command", { cmd, ...extra }); }

// any touch keeps the screen awake (and wakes it if the brain turned the backlight off)
document.addEventListener("pointerdown", () => {
  const now = Date.now();
  if (now - S.lastTouch > 3000) { S.lastTouch = now; send("wake"); }
}, { capture: true });
document.addEventListener("contextmenu", (e) => e.preventDefault());

// ---------- helpers ----------
const esc = (x) => String(x ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const pad = (n) => String(n).padStart(2, "0");
const hm = (d) => `${pad(d.getHours())}:${pad(d.getMinutes())}`;
const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
function until(ts) {
  const s = Math.max(0, Math.round(ts - Date.now() / 1000));
  if (s < 60) return `in ${plural(s, "second")}`;
  const m = Math.round(s / 60);
  if (m < 60) return `in ${plural(m, "minute")}`;
  return `in ${Math.floor(m / 60)} h ${pad(m % 60)} min`;
}
const pill = (c) => `<span class="pill" style="background:${esc(c)}"></span>`;
const medRows = (dose, cls = "") => `<div class="meds ${cls}">${(dose?.meds || []).map((m) =>
  `<div class="med">${pill(m.color)}${esc(m.name)}<span class="count">× ${m.pills}</span></div>`).join("")}</div>`;
const medChips = (dose) => `<div class="chips">${(dose?.meds || []).map((m) =>
  `<span class="chip">${pill(m.color)}${esc(m.name)} × ${m.pills}</span>`).join("")}</div>`;
const btn = (label, onclick, cls = "") => ({ label, onclick, cls });
const snoozeLabel = () => `Snooze ${S.settings?.snooze_min ?? 5} min`;

// ---------- screens: return [html, buttons] ----------
function idle(s) {
  const now = new Date();
  const date = now.toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric" });
  const n = s?.next_dose;
  const next = n
    ? `<div class="next"><div class="next-head">Next · <b>${hm(new Date(n.due * 1000))}</b> · ${until(n.due)} · ${esc(n.name || cap(n.user))}</div>${medChips(n)}</div>`
    : `<div class="next"><div class="next-head">No more doses today</div></div>`;
  const snoozed = (s?.snoozed || []).map((z) =>
    `<div class="banner"><span class="bell"></span>${esc(z.name || cap(z.user))}'s dose snoozed — reminder at ${hm(new Date(z.until * 1000))}</div>`).join("");
  return [`<div class="idle"><div class="clock">${hm(now)}</div><div class="date">${esc(date)}</div>${next}${snoozed}</div>`,
          [btn("Start demo", () => go("demo"), "primary"), btn("Today's schedule", () => go("today")),
           btn("Settings", () => go("settings"), "quiet")]];
}

function doseDue(s) {
  return [`<div class="panel teal"><h1>Hi ${esc(s.name)}</h1><div class="sub">Time for your</div>${medRows(s.dose)}
           <div class="hint">Look at the camera <span class="arrow">↗</span></div></div>`,
          [btn(snoozeLabel(), () => send("snooze"), "quiet"), btn("Check my face", () => send("retry"), "primary")]];
}

function verifying(s) {
  return [`<div class="panel teal"><h1>Hi ${esc(s.name)}</h1>${medRows(s.dose, "compact")}
           <div class="hint looking"><span class="ring"></span>Checking… look at the camera <span class="arrow">↗</span></div></div>`,
          [btn(snoozeLabel(), () => send("snooze"), "quiet")]];
}

function awaitConfirm(s) {
  const left = s.seconds_left != null ? `<div class="countdown">Waiting ${Math.max(0, Math.round(s.seconds_left))} s</div>` : "";
  return [`<div class="panel green"><h1>Thanks, ${esc(s.name)}!</h1>${medRows(s.dose, "compact")}
           <div class="press"><span class="knob"></span><span>Press the <b>green button</b><br><small>on the right of the screen</small></span>
             <span class="arrow">→</span></div>${left}</div>`,
          [btn(snoozeLabel(), () => send("snooze"), "quiet")]];
}

function verifyFailed(s) {
  const r = s.reason;
  const [title, sub] =
    r === "wrong_user" ? [`This dose is for ${s.name}`, s.seen_user ? `I see ${s.seen_name || cap(s.seen_user)}.` : ""] :
    r === "no_face" ? ["I couldn't see you", "Stand in front of the box and look at the camera."] :
    r === "unknown_face" ? ["I don't recognize you", `Only ${s.name} can take this dose.`] :
    ["not_enrolled", "no_users"].includes(r) ? [`I don't know ${s.name}'s face yet`, "Please ask for help to add it."] :
    ["The camera isn't ready", "Try again in a moment."];
  return [`<div class="panel red"><h1>${esc(title)}</h1><div class="sub">${esc(sub)}</div>${medRows(s.dose, "compact")}</div>`,
          [btn(snoozeLabel(), () => send("snooze"), "quiet"), btn("Try again", () => send("retry"), "primary")]];
}

function dispensing(s) {
  const rows = (s.dose?.meds || []).map((m) => {
    const p = s.progress?.[String(m.gate)] || { done: 0, total: m.pills };
    const pct = p.total ? Math.round(100 * p.done / p.total) : 0;
    return `<div class="prow">${pill(m.color)}<span class="name">${esc(m.name)}</span><span class="num">${p.done}/${p.total}</span>
            <span></span><span class="bar"><i style="width:${pct}%"></i></span></div>`;
  }).join("");
  return [`<div class="panel teal"><h1>Here come your pills</h1><div class="progress">${rows}</div></div>`, []];
}

function done(s) {
  if (s.reason) {
    return [`<div class="panel red"><h1>Something went wrong</h1><div class="sub">Please ask for help. Check the tray below.</div>
             <div class="sub">(${esc(s.reason)})</div></div>`, []];
  }
  return [`<div class="panel green"><div class="big-check">✓</div><h1>All done, ${esc(s.name)}!</h1>
           <div class="hint">Your pills are in the tray <span class="arrow">↓</span></div></div>`, []];
}

function missed(s) {
  const meds = (s.dose?.meds || []).map((m) => m.name).join(", ");
  const at = s.dose ? hm(new Date(s.dose.due * 1000)) : "";
  return [`<div class="panel"><h1>Dose missed</h1><div class="sub">${esc(s.name)}'s ${esc(meds)} from ${at} wasn't taken.</div></div>`, []];
}

const LABELS = { taken: "Taken ✓", missed: "Missed", failed: "Problem", snoozed: "Snoozed", now: "Now", waiting: "Waiting",
                 upcoming: "Upcoming", not_recorded: "—" };
function todayView() {
  const t = S.today;
  const rows = (t?.doses || []).map((d) =>
    `<div class="row"><span class="t">${esc(d.time)}</span><span class="who">${esc(d.name)}</span>${medChips(d)}
     <span class="status ${esc(d.status)}">${esc(LABELS[d.status] || d.status)}</span></div>`).join("");
  return [`<h2>${t?.demo ? "Demo schedule" : "Today"}</h2><div class="list">${rows || `<div class="empty">No doses today.</div>`}</div>`,
          [btn("← Back", () => go("main"), "small")]];
}

function settingsView() {
  const st = S.settings || { demo: false, snooze_min: 5 };
  return [`<h2>Settings</h2>
    <div class="setting"><div><div class="label">Demo mode</div><div class="help">Fast clock: doses a few seconds apart</div></div>
      <button class="toggle ${st.demo ? "on" : ""}" data-act="demo">${st.demo ? "On" : "Off"}</button></div>
    <div class="setting"><div><div class="label">Snooze length</div><div class="help">When the red button is pressed</div></div>
      <div class="stepper"><button data-act="minus">−</button><span class="val">${st.snooze_min} min</span><button data-act="plus">+</button></div></div>`,
    [btn("← Back", () => go("main"), "small")]];
}

// pick who the demo dose is for; it starts right away (the brain queues it if a dose is in progress)
function demoView() {
  const people = S.today?.people || [];
  const rows = people.map((p) =>
    `<button class="person" data-user="${esc(p.user)}"><span class="pname">${esc(p.name)}</span>
       <span class="chips">${(p.meds || []).map((m) => `<span class="chip">${pill(m.color)}${esc(m.name)} × ${m.pills}</span>`).join("")}</span></button>`).join("");
  return [`<h2>Start a demo dose for…</h2><div class="people">${rows || `<div class="empty">No people in the schedule.</div>`}</div>`,
          [btn("← Back", () => go("main"), "small")]];
}

const cap = (u) => (u ? u[0].toUpperCase() + u.slice(1) : "");

// ---------- render ----------
let backTimer = null;
function go(view) {
  S.view = view;
  clearTimeout(backTimer);
  if (view !== "main") backTimer = setTimeout(() => go("main"), 60000);   // wander back to the clock
  render();
}

const last = { html: null, buttons: null };
function render() {
  const s = S.state;
  let html, buttons;
  if (S.view === "today") [html, buttons] = todayView();
  else if (S.view === "settings") [html, buttons] = settingsView();
  else if (S.view === "demo") [html, buttons] = demoView();
  else {
    const view = { DOSE_DUE: doseDue, VERIFYING: verifying, AWAIT_CONFIRM: awaitConfirm, VERIFY_FAILED: verifyFailed,
                   DISPENSING: dispensing, DONE: done, MISSED: missed }[s?.state] || idle;
    [html, buttons] = view(s);
  }
  // only touch the DOM when something changed, so a tap is never lost to a redraw
  if (html !== last.html) {
    last.html = html;
    document.getElementById("screen").innerHTML = html;
    for (const el of document.querySelectorAll("[data-act]")) el.addEventListener("click", () => settingAction(el.dataset.act));
    for (const el of document.querySelectorAll("[data-user]")) el.addEventListener("click", () => {
      send("demo_dose", { user: el.dataset.user });
      go("main");
    });
  }
  const key = S.view + "|" + (s?.state || "") + "|" + buttons.map((b) => b.label + b.cls).join("|");
  if (key !== last.buttons) {
    last.buttons = key;
    const bar = document.getElementById("actions");
    bar.innerHTML = "";
    for (const b of buttons) {
      const el = document.createElement("button");
      el.textContent = b.label;
      if (b.cls) el.className = b.cls;
      el.addEventListener("click", b.onclick);
      bar.appendChild(el);
    }
  }

  const now = new Date();
  document.getElementById("bar-time").textContent = S.view === "main" && (!s || ["IDLE", "SNOOZED"].includes(s.state)) ? "Dr. Simi" : hm(now);
  const alerts = [];
  if (s?.services?.eyes === "offline") alerts.push("Camera offline");
  if (s?.services?.hands === "offline") alerts.push("Dispenser offline");
  if (S.settings?.demo) alerts.push("Demo mode");
  document.getElementById("bar-alerts").innerHTML = alerts.map((a) => `<span class="alert">${esc(a)}</span>`).join("");
  document.getElementById("offline").hidden = S.connected && S.brain !== "offline";
}

function settingAction(act) {
  const st = S.settings || { demo: false, snooze_min: 5 };
  if (act === "demo") send("settings", { demo: !st.demo });
  if (act === "minus") send("settings", { snooze_min: st.snooze_min - 1 });
  if (act === "plus") send("settings", { snooze_min: st.snooze_min + 1 });
}

setInterval(render, 1000);       // clock, countdowns, "in 5 minutes"
render();
