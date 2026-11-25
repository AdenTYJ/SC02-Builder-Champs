// No DOM or audio dependencies: times are seconds since the song's first beat.

// How Mochi dances on an ordinary day: [points, chance] for Perfect (100), Good (70), Okay (40) and a miss (0).
// The game makes it sloppier or sharper from Mochi's mood and how the round is going (petOdds).
export const PET_ODDS = [[100, .4], [70, .33], [40, .15], [0, .12]];
export function oddsFor(sloppy = 1) {  // sloppy 1 = ordinary, 2 = twice the misses, 0.5 = half
  const miss = Math.min(.45, .12 * sloppy), okay = Math.min(.3, .15 * Math.sqrt(sloppy));
  const rest = 1 - miss - okay, perfectShare = Math.max(.25, Math.min(.85, .55 / Math.sqrt(sloppy)));
  return [[100, rest * perfectShare], [70, rest * (1 - perfectShare)], [40, okay], [0, miss]];
}
export class RhythmEngine {
  // petOdds(engine): Mochi's odds for the next note (see oddsFor). random: a seeded one for tests.
  constructor(song, chart, {petOdds = () => PET_ODDS, random = Math.random} = {}) {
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
    this.petMisses = 0;
    this.petOdds = petOdds;
    this.random = random;
    this.petWaiting = false;  // true while you've stopped playing: Mochi waits for you
  }
  petGrade() {  // Mochi's own timing: mostly good, with the odd slip
    let roll = this.random();
    for (const [points, chance] of this.petOdds(this)) {
      if ((roll -= chance) < 0) return points;
    }
    return 0;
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
    this.notes.forEach((note) => {
      const due = this.noteTime(note);
      if (!note.petJudged && seconds >= due) {
        note.petJudged = true;
        if (this.petWaiting) { events.push({who:"pet", grade:null, waiting:true, note}); return; }
        const grade = this.petGrade();
        this.petScore += grade;
        if (!grade) this.petMisses++;
        events.push({who:"pet", grade, note});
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
      hits: this.hits, total: this.notes.length, misses: this.misses, petMisses: this.petMisses
    };
  }
}
