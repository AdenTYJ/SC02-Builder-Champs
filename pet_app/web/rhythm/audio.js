// The audio clock is the single source of truth for rendering and key judgement.
export class BeatAudio {
  constructor() { this.context = null; this.source = null; this.beatZero = 0; }
  async start(song) {
    await this.stop();
    const AudioContextType = window.AudioContext || window.webkitAudioContext;
    if (!AudioContextType) throw new Error("Web Audio is unavailable in this browser.");
    this.context = new AudioContextType();
    await this.context.resume();
    let decoded = null;
    if (song.audioUrl) {
      const response = await fetch(song.audioUrl);
      if (!response.ok) throw new Error("Could not load the music file.");
      decoded = await this.context.decodeAudioData(await response.arrayBuffer());
    }
    const audioStart = this.context.currentTime + 1.5;
    this.beatZero = audioStart + (song.firstBeatOffsetSeconds || 0);
    if (decoded) {
      this.source = this.context.createBufferSource();
      this.source.buffer = decoded;
      this.source.connect(this.context.destination);
      this.source.start(audioStart);
    } else this.scheduleDemo(song, audioStart);
    return this.beatZero;
  }
  tone(time, pitch, duration, volume, type="sine", end=pitch) {
    const ctx = this.context, oscillator=ctx.createOscillator(), gain=ctx.createGain();
    oscillator.type = type;
    oscillator.frequency.setValueAtTime(pitch,time);
    if (end !== pitch) oscillator.frequency.exponentialRampToValueAtTime(end,time+duration);
    gain.gain.setValueAtTime(Math.max(volume,.0001),time);
    gain.gain.exponentialRampToValueAtTime(.0001,time+duration);
    oscillator.connect(gain); gain.connect(ctx.destination);
    oscillator.start(time); oscillator.stop(time+duration+.01);
  }
  scheduleDemo(song, start) {
    const interval = 60 / song.bpm;
    for (let beat=0; beat<song.totalBeats; beat++) {
      const t = start + beat * interval;
      if (beat%4 === 0) this.tone(t,140,.18,.17,"sine",48);
      else if (beat%4 === 2) this.tone(t,180,.08,.055,"triangle",70);
      else this.tone(t,720,.035,.015,"square",600);
      this.tone(t+interval/2,720,.025,.012,"square",600);
      if (beat%2 === 0) this.tone(t,[98,110,87,131][Math.floor(beat/8)%4],.2,.038,"triangle");
    }
  }
  elapsed() { return this.context.currentTime - this.beatZero; }
  async pause() { if (this.context) await this.context.suspend(); }
  async resume() { if (this.context) await this.context.resume(); }
  async stop() {
    if (!this.context) return;
    if (this.source) { try { this.source.stop(); } catch {} }
    this.source = null;
    const context = this.context; this.context = null;
    await context.close();
  }
}
