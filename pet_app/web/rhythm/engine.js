// No DOM or audio dependencies: times are seconds since the song's first beat.
export class RhythmEngine {
  constructor(song, chart) {
    if (!Number.isFinite(song.bpm) || song.bpm <= 0 ||
        !Number.isFinite(song.totalBeats) || song.totalBeats <= 0 ||
        !Array.isArray(chart) || !chart.length) throw new Error("Invalid song or chart.");
    this.song = song;
    this.notes = chart.map((note, index) => {
      if (!Number.isFinite(note.beat) || note.beat < 0 ||
          note.beat >= song.totalBeats || !Number.isInteger(note.lane) ||
          note.lane < 0 || note.lane > 3) throw new Error("Invalid note " + index);
      return {beat: note.beat, lane: note.lane, judged: false, petJudged: false};
    });
    this.notes.sort((a,b) => a.beat - b.beat);
    this.playerScore = 0;
    this.petScore = 0;
    this.hits = 0;
    this.combo = 0;
    this.misses = 0;
  }
  noteTime(note) { return note.beat * 60 / this.song.bpm; }
  press(lane, seconds) {
    if (!Number.isInteger(lane) || lane < 0 || lane > 3 || seconds < 0) return null;
    const nearby = this.notes.filter(n => !n.judged && Math.abs(seconds - this.noteTime(n)) <= .26)
      .sort((a,b) => Math.abs(seconds-this.noteTime(a)) - Math.abs(seconds-this.noteTime(b)));
    if (!nearby.length) return null;
    const note = nearby.find(n => n.lane === lane) || nearby[0];
    note.judged = true;
    if (note.lane !== lane) return this.recordMiss(note, "Wrong arrow");
    const offset = Math.abs(seconds - this.noteTime(note));
    const grade = offset <= .09 ? "Perfect" : offset <= .18 ? "Good" : "Okay";
    this.playerScore += {Perfect:100, Good:70, Okay:40}[grade];
    this.combo++;
    this.hits++;
    return {grade, note};
  }
  recordMiss(note, grade="Miss") {
    this.combo = 0;
    this.misses++;
    return {grade, note};
  }
  advance(seconds) {
    const events = [];
    const petGrades = [70,70,100,40,70,0,100,70]; // friendly, repeatable opponent
    this.notes.forEach((note, index) => {
      const due = this.noteTime(note);
      if (!note.petJudged && seconds >= due) {
        note.petJudged = true;
        this.petScore += petGrades[index % petGrades.length];
        events.push({who:"pet", grade:petGrades[index % petGrades.length], note});
      }
      if (!note.judged && seconds > due + .26) {
        note.judged = true;
        events.push({who:"player", ...this.recordMiss(note)});
      }
    });
    return events;
  }
  isFinished(seconds) { return seconds > this.song.totalBeats * 60 / this.song.bpm + .5; }
  result() {
    return {
      winner: this.playerScore > this.petScore ? "player" : this.playerScore < this.petScore ? "pet" : "tie",
      playerScore: this.playerScore, petScore: this.petScore,
      hits: this.hits, total: this.notes.length, misses: this.misses
    };
  }
}
