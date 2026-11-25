import {SONG, CHART} from "./song.js";
import {RhythmEngine} from "./engine.js";
import {BeatAudio} from "./audio.js";

const $ = id => document.getElementById(id);
const symbols = ["←","↓","↑","→"];
const lanes = {ArrowLeft:0, ArrowDown:1, ArrowUp:2, ArrowRight:3};
const targetKeys = [...document.querySelectorAll(".targets span")];
let engine = null, audio = null, status = "ready", frameId = 0;
let noteElements = new Map();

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
      $("pet-feedback").textContent = event.grade ? "Nice move!" : "Oops!";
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
  engine = new RhythmEngine(SONG, CHART);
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
    result.petScore + " · Notes hit: " + result.hits + "/" + result.total;
  overlay(title, "Mochi wants to dance again.", "Dance again", "Back to Mochi");
  audio.stop();
  if (window.parent !== window)
    window.parent.postMessage({type:"mochi:rhythm:finished", result}, window.location.origin);
}
async function close() {
  status = "closed";
  await cleanup();
  if (window.parent !== window)
    window.parent.postMessage({type:"mochi:rhythm:close"}, window.location.origin);
  else window.location.assign("/");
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
