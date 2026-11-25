const STAT_COLORS = {
  energy: "#60a5fa",
  fullness: "#f59e0b",
  happiness: "#f472b6",
  social: "#34d399",
  curiosity: "#a78bfa",
};
const $ = (id) => document.getElementById(id);
let state = null;
let chatBubbleUntil = 0;
let seenPeek = null;

async function api(path, options = {}) {
  const res = await fetch(path, options);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
  return data;
}
const post = (path, body) =>
  api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

function toast(text) {
  const el = $("toast");
  el.textContent = text;
  el.classList.add("show");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => el.classList.remove("show"), 2600);
}

const sprite = (emotion, cat = state.settings.cat) => `/sprites/${cat}/${emotion}.png`;

// ---------- render ----------
function render(next) {
  const catChanged = !state || state.settings.cat !== next.settings.cat;
  state = next;
  const { stats, settings } = state;

  const src = sprite(state.emotion);
  if (!$("cat").src.endsWith(src)) $("cat").src = src;
  if (catChanged) {
    $("logo").src = sprite("happy");
    document.querySelectorAll(".msg.mochi img").forEach((img) => (img.src = sprite("happy")));
  }
  $("cat-wrap").className = `cat-wrap anim-${state.animation}`;
  if (Date.now() > chatBubbleUntil) {
    $("bubble").classList.remove("chatting");
    $("bubble-text").textContent = state.bubble;
  }

  $("mood-pill").textContent = state.mood;
  $("mood-text").textContent = `${state.mood} (${state.emotion})`;
  $("anim-text").textContent = state.animation.replaceAll("_", " ");
  $("status-line").textContent = state.camera
    ? "Mochi is on your camera"
    : state.desktop_visible ? "Mochi is out on your desktop" : "Mochi is here on the page";
  $("camera-btn").textContent = state.camera ? "Close camera" : "📷 Open camera";
  $("camera-btn").classList.toggle("on", Boolean(state.camera));
  $("ai-badge").textContent = state.gemini ? "Gemini" : "Offline (no API key)";

  $("stats").innerHTML = Object.entries(stats)
    .map(
      ([key, value]) => `
      <div class="stat-row">
        <span>${key[0].toUpperCase() + key.slice(1)}</span>
        <div class="bar"><div style="width:${value}%;background:${STAT_COLORS[key] || "#999"}"></div></div>
        <b>${Math.round(value)}</b>
      </div>`
    )
    .join("");

  if (catChanged || $("cat-picker").children.length !== state.cats.length) {
    $("cat-picker").innerHTML = state.cats
      .map((cat) => `<button data-cat="${cat}"><img src="${sprite("happy", cat)}" alt="">${cat}</button>`)
      .join("");
  }
  document.querySelectorAll("#cat-picker button").forEach((b) => b.classList.toggle("selected", b.dataset.cat === settings.cat));
  document.querySelectorAll(".seg").forEach((seg) =>
    seg.querySelectorAll("button").forEach((b) => b.classList.toggle("active", String(settings[seg.dataset.setting]) === b.dataset.value))
  );
  $("peek-options").style.display = settings.peek ? "" : "none";

  // show what Mochi noticed while peeking (only new ones)
  const peek = state.last_peek;
  if (peek && seenPeek !== null && peek.at !== seenPeek) addMessage("mochi", `👀 ${peek.text}`, "peek");
  seenPeek = peek ? peek.at : 0;

  const stage = $("stage");
  if (settings.background_type) {
    const url = `url("/background?v=${settings.background_version}")`;
    if (stage.style.backgroundImage !== url) stage.style.backgroundImage = url;
    stage.classList.add("has-bg");
  } else {
    stage.style.backgroundImage = "";
    stage.classList.remove("has-bg");
  }
}

async function refresh() {
  try {
    render(await api("/api/state"));
  } catch {
    $("status-line").textContent = "Lost connection. Is desktop_pet.py still running?";
  }
}

// ---------- effects ----------
function burst(emojis, count = 10) {
  const rect = $("cat").getBoundingClientRect();
  const stage = $("stage").getBoundingClientRect();
  for (let i = 0; i < count; i++) {
    const span = document.createElement("span");
    span.textContent = emojis[i % emojis.length];
    span.style.left = `${rect.left - stage.left + rect.width / 2 - 12 + (Math.random() - 0.5) * 60}px`;
    span.style.top = `${rect.top - stage.top - 10}px`;
    span.style.setProperty("--dx", `${(Math.random() - 0.5) * 220}px`);
    span.style.setProperty("--rot", `${(Math.random() - 0.5) * 90}deg`);
    span.style.animationDelay = `${i * 60}ms`;
    $("fx").appendChild(span);
    setTimeout(() => span.remove(), 2200);
  }
}
const EFFECTS = {
  feed: ["🍣", "🐟", "😋"],
  play: ["🧶", "✨"],
  pet: ["💜", "💕"],
  sleep: ["💤", "🌙"],
  celebrate: ["🎉", "🎊", "⭐", "🥳"],
};

async function doAction(action) {
  try {
    render(await post("/api/action", { action }));
    burst(EFFECTS[action] || ["✨"], action === "celebrate" ? 18 : 6);
  } catch (err) {
    toast(err.message);
  }
}

// ---------- chat ----------
function addMessage(who, text, extra = "") {
  const div = document.createElement("div");
  div.className = `msg ${who} ${extra}`;
  if (who === "mochi") {
    const img = document.createElement("img");
    img.src = sprite("happy");
    div.appendChild(img);
  }
  const p = document.createElement("p");
  p.textContent = text;
  div.appendChild(p);
  $("messages").appendChild(div);
  $("messages").scrollTop = $("messages").scrollHeight;
  return div;
}

$("chat-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const input = $("chat-input");
  const message = input.value.trim();
  if (!message) return;
  input.value = "";
  addMessage("user", message);
  const typing = addMessage("mochi", "Mochi is typing...", "typing");
  const button = event.target.querySelector("button");
  button.disabled = true;
  try {
    const data = await post("/api/chat", { message });
    typing.remove();
    addMessage("mochi", data.reply);
    render(data.state);
    $("bubble").classList.add("chatting");
    $("bubble-text").textContent = data.reply.length > 70 ? data.reply.slice(0, 67) + "..." : data.reply;
    chatBubbleUntil = Date.now() + 6000;
  } catch (err) {
    typing.remove();
    addMessage("mochi", `(${err.message})`);
  } finally {
    button.disabled = false;
    input.focus();
  }
});

$("reset-chat").addEventListener("click", async () => {
  await post("/api/chat/reset", {});
  $("messages").innerHTML = "";
  addMessage("mochi", "Mrrp! Fresh start.");
});

// ---------- controls ----------
document.querySelectorAll(".actions button[data-action]").forEach((b) => b.addEventListener("click", () => doAction(b.dataset.action)));
$("cat").addEventListener("click", () => doAction("pet"));

$("cat-picker").addEventListener("click", async (event) => {
  const button = event.target.closest("button");
  if (button) render(await post("/api/settings", { cat: button.dataset.cat }));
});

document.querySelectorAll(".seg").forEach((seg) =>
  seg.addEventListener("click", async (event) => {
    const button = event.target.closest("button");
    if (!button) return;
    let value = button.dataset.value;
    if (value === "true" || value === "false") value = value === "true";
    else if (/^\d+$/.test(value)) value = Number(value);
    if (seg.dataset.setting === "peek" && value && !state.gemini) toast("Peeking needs GEMINI_API_KEY in .env");
    render(await post("/api/settings", { [seg.dataset.setting]: value }));
  })
);

$("bg-input").addEventListener("change", async (event) => {
  const file = event.target.files[0];
  if (!file) return;
  try {
    render(await api("/api/background", { method: "POST", headers: { "Content-Type": file.type || "image/png" }, body: file }));
    toast("Background updated");
  } catch (err) {
    toast(err.message);
  }
  event.target.value = "";
});
// ---------- dance battle (isolated in its own iframe) ----------
function closeRhythm() {
  $("rhythm-frame").src = "about:blank";
  $("rhythm-modal").hidden = true;
  refresh();
}
$("dance-button").addEventListener("click", () => {
  $("rhythm-modal").hidden = false;
  $("rhythm-frame").src = "/rhythm/";
  $("rhythm-frame").focus();
});
$("rhythm-close").addEventListener("click", closeRhythm);
window.addEventListener("message", (event) => {
  if (event.origin !== window.location.origin || event.source !== $("rhythm-frame").contentWindow) return;
  if (event.data?.type === "mochi:rhythm:close") closeRhythm();
  if (event.data?.type === "mochi:rhythm:finished" &&
      ["player", "pet", "tie"].includes(event.data.result?.winner)) {
    doAction("play");
    toast(event.data.result.winner === "player" ? "You beat Mochi! Rematch?" :
      event.data.result.winner === "pet" ? "Mochi won! Dance again?" : "A perfect tie!");
  }
});

// ---------- Mochi Dash ----------
let raceReported = false;
function closeRace() {
  $("race-modal").hidden = true;
  $("race-frame").src = "about:blank";
  $("open-race").focus();
}
$("open-race").addEventListener("click", () => {
  raceReported = false;
  $("race-frame").src = "/race/";
  $("race-modal").hidden = false;
  $("race-close").focus();
});
$("race-close").addEventListener("click", closeRace);
window.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && !$("race-modal").hidden) closeRace();
});
window.addEventListener("message", (event) => {
  if (event.origin !== location.origin || event.source !== $("race-frame").contentWindow || $("race-modal").hidden) return;
  if (event.data?.type === "mochi:race:close") closeRace();
  if (event.data?.type === "mochi:race:finished" && !raceReported) {
    raceReported = true;
    const result = event.data.result;
    if (result?.winner !== "player" && result?.winner !== "pet") return;
    doAction("play");
    const difference = Math.abs(result.playerPoints - result.petPoints);
    toast(`${result.winner === "player" ? "You" : "Mochi"} won by ${difference} points!`);
  }
});

$("games-btn").addEventListener("click", () => {
  window.open("/games", "mochi-games", "width=1120,height=780");
});

$("camera-btn").addEventListener("click", async () => {
  const button = $("camera-btn");
  button.disabled = true;
  try {
    const opening = !state.camera;
    render(await post("/api/camera", { on: opening }));
    if (opening) toast("Opening the camera window... the first time can take a few seconds");
  } catch (err) {
    toast(err.message);
  } finally {
    button.disabled = false;
  }
});

$("bg-clear").addEventListener("click", async () => render(await api("/api/background", { method: "DELETE" })));

// ---------- presence: tells the desktop cat when to come out ----------
function sendPresence() {
  post("/api/presence", { visible: document.visibilityState === "visible" }).catch(() => {});
}
document.addEventListener("visibilitychange", () => {
  sendPresence();
  refresh();
});
window.addEventListener("pagehide", () =>
  navigator.sendBeacon("/api/presence", new Blob([JSON.stringify({ visible: false })], { type: "application/json" }))
);
setInterval(() => document.visibilityState === "visible" && sendPresence(), 2000);

sendPresence();
refresh().then(() => addMessage("mochi", "Meow! I'm Mochi. Talk to me, or press a button below."));
setInterval(refresh, 1500);
