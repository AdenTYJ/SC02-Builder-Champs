import {SONG, CHART} from "./song.js";
import {RhythmEngine, oddsFor} from "./engine.js";
import {BeatAudio} from "./audio.js";

const $ = id => document.getElementById(id);
const symbols = ["←","↓","↑","→"];
const lanes = {ArrowLeft:0, ArrowDown:1, ArrowUp:2, ArrowRight:3};
const targetKeys = [...document.querySelectorAll(".targets span")];
let engine = null, audio = null, status = "ready", frameId = 0;
let noteElements = new Map();
// Mochi's mood (from the app) and how the round is going decide how well it dances
let mochiState = null, lastPress = 0, wasWaiting = false;
const WAIT_LINES = ["You there?", "I'll wait for youuu", "Let's dance together!", "Hehe, your turn!", "Come back~"];
const feelNow = () => window.MochiFeel.feel(mochiState, {
  // Mochi goes easy when it's ahead, tries harder when you're ahead
  mochiAhead: engine ? (engine.petScore - engine.playerScore) / 400 : 0 });
const showFeel = () => { if (mochiState) $("feel").textContent = "Mochi is feeling " + feelNow().label; };
window.MochiFeel.load().then(st => { mochiState = st; showFeel(); });

function scoreText() {
  $("player-score").textContent = (engine?.playerScore || 0).toLocaleString();
  $("pet-score").textContent = (engine?.petScore || 0).toLocaleString();
  $("combo").textContent = (engine?.combo || 0) + " combo";
}
function overlay(title, message, primary, secondary) {
  $("title").textContent = title;
  $("message").textContent = message;
  $("primary").textContent = primary;
  $("secondary").hidden = !secondary;
  if (secondary) $("secondary").textContent = secondary;
  $("overlay").hidden = false;
}
function movePet() {
  const pet = $("pet-image");
  pet.classList.remove("bounce");
  void pet.offsetWidth;
  pet.classList.add("bounce");
  setTimeout(() => pet.classList.remove("bounce"), 160);
}
function removeNote(note) {
  const el = noteElements.get(note);
  if (el) { el.remove(); noteElements.delete(note); }
}
function updateEvents(events) {
  for (const event of events) {
    if (event.who === "player") {
      removeNote(event.note);
      $("feedback").textContent = event.grade + "!";
    } else {
      if (event.waiting) { if (Math.random() < .35) $("pet-feedback").textContent = WAIT_LINES[Math.floor(Math.random() * WAIT_LINES.length)]; }
      else $("pet-feedback").textContent = {100: "Perfect!", 70: "Nice move!", 40: "Close one..."}[event.grade] || "Oops, missed!";
      movePet();
    }
  }
  scoreText();
}
function renderFrame() {
  if (status !== "playing") return;
  const elapsed = audio.elapsed();
  const countdown = $("countdown");
  countdown.hidden = elapsed >= 0;
  if (elapsed < 0) countdown.textContent = Math.max(1, Math.ceil(-elapsed));
  // you've stopped pressing for a while: Mochi stops scoring and bounces around waiting for you
  engine.petWaiting = elapsed > 3 && elapsed - lastPress > 2.5;
  if (engine.petWaiting !== wasWaiting) {
    wasWaiting = engine.petWaiting;
    $("pet-feedback").textContent = wasWaiting ? WAIT_LINES[0] : "Yay, you're back!";
    $("pet-image").classList.toggle("waiting", wasWaiting);
  }
  updateEvents(engine.advance(elapsed));
  const height = $("highway").clientHeight, line = height - 90;
  for (const note of engine.notes) {
    if (note.judged) { removeNote(note); continue; }
    const delta = engine.noteTime(note) - elapsed;
    if (delta > 1.8 || delta < -.26) continue;
    let el = noteElements.get(note);
    if (!el) {
      el = document.createElement("div");
      el.className = "note lane" + note.lane;
      el.textContent = symbols[note.lane];
      el.style.left = ((note.lane + .5) * 25) + "%";
      $("notes").appendChild(el);
      noteElements.set(note, el);
    }
    const y = line - delta / 1.8 * (line + 50);
    el.style.transform = "translateY(" + (y - 25) + "px)";
  }
  if (engine.isFinished(elapsed)) { finish(); return; }
  frameId = requestAnimationFrame(renderFrame);
}
async function cleanup() {
  cancelAnimationFrame(frameId);
  if (audio) await audio.stop();
  audio = null;
  noteElements.clear();
  $("notes").replaceChildren();
}
async function start() {
  await cleanup();
  mochiState = await window.MochiFeel.load();
  engine = new RhythmEngine(SONG, CHART, {petOdds: () => oddsFor(feelNow().sloppy)});
  lastPress = 0; wasWaiting = false; showFeel();
  audio = new BeatAudio();
  scoreText();
  $("feedback").textContent = "Ready?";
  $("pet-feedback").textContent = "Let's dance!";
  $("summary").textContent = "";
  $("primary").disabled = true;
  try {
    await audio.start(SONG);
    status = "playing";
    $("overlay").hidden = true;
    renderFrame();
  } catch (error) {
    status = "ready";
    await cleanup();
    overlay("Music unavailable", error.message, "Try again", "Back to Mochi");
  } finally { $("primary").disabled = false; }
}
async function pause() {
  if (status !== "playing") return;
  status = "paused";
  cancelAnimationFrame(frameId);
  await audio.pause();
  overlay("Paused", "Ready for the next beat?", "Resume", "Back to Mochi");
}
async function resume() {
  if (status !== "paused") return;
  await audio.resume();
  status = "playing";
  $("overlay").hidden = true;
  renderFrame();
}
function finish() {
  status = "finished";
  const result = engine.result();
  const title = result.winner === "player" ? "You win!" :
    result.winner === "pet" ? "Mochi wins!" : "It's a tie!";
  $("summary").textContent = "You: " + result.playerScore + " · Mochi: " +
    result.petScore + " · Notes hit: " + result.hits + "/" + result.total + " · Mochi missed " + result.petMisses +
    " · Mochi was feeling " + feelNow().label;
  overlay(title, "Mochi wants to dance again.", "Dance again", "Back to Mochi");
  audio.stop();
  if (window.parent !== window)
    window.parent.postMessage({type:"mochi:rhythm:finished", result}, window.location.origin);
  else  // opened on its own (from the Games page): still counts as playtime for Mochi
    fetch("/api/action", {method:"POST", headers:{"Content-Type":"application/json"},
      body: JSON.stringify({action:"play"})}).catch(() => {});
}
async function close() {
  status = "closed";
  await cleanup();
  if (window.parent !== window)
    window.parent.postMessage({type:"mochi:rhythm:close"}, window.location.origin);
  else window.location.assign(document.referrer.includes("/games") ? "/games" : "/");
}
$("primary").addEventListener("click", () => status === "paused" ? resume() : start());
$("secondary").addEventListener("click", close);
$("back").addEventListener("click", close);
window.addEventListener("keydown", event => {
  if (Object.prototype.hasOwnProperty.call(lanes,event.key)) {
    event.preventDefault();
    if (event.repeat || status !== "playing") return;
    const lane = lanes[event.key];
    targetKeys[lane].classList.add("pressed");
    lastPress = audio.elapsed();
    const judgement = engine.press(lane,audio.elapsed());
    if (judgement) updateEvents([{who:"player",...judgement}]);
  } else if (event.code === "Space") {
    event.preventDefault();
    if (!event.repeat) (status === "playing" ? pause() : status === "paused" ? resume() : null);
  }
});
window.addEventListener("keyup", event => {
  if (Object.prototype.hasOwnProperty.call(lanes,event.key))
    targetKeys[lanes[event.key]].classList.remove("pressed");
});
document.addEventListener("visibilitychange", () => { if (document.hidden) pause(); });
window.addEventListener("pagehide", () => { if (audio) audio.stop(); });
fetch("/api/state").then(response => response.json()).then(data => {
  $("pet-image").src = "/sprites/" + encodeURIComponent(data.settings.cat) + "/happy.png";
}).catch(() => { $("pet-image").alt = "Mochi"; });
