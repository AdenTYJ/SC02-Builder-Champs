// The rhythm chart is data. Swap audioUrl for an original song without changing the game.
export const SONG = {
  bpm: 120,
  firstBeatOffsetSeconds: 0,
  totalBeats: 80,
  audioUrl: null, // e.g. "/rhythm/music/mochi-dance.ogg"
};
const PHRASES = [
  [0,null,1,null,2,null,3,null], [0,1,2,3,3,2,1,0],
  [0,null,2,1,3,null,1,2], [0,0,1,2,3,3,2,1],
  [2,null,1,3,0,null,3,1], [0,2,1,3,2,0,3,1],
  [3,null,2,1,0,null,1,2], [0,1,2,3,0,1,3,2],
  [1,2,3,2,1,0,1,3],
];
export const CHART = PHRASES.flatMap((phrase, p) =>
  phrase.flatMap((lane, i) => lane === null ? [] : [{beat: 4 + p * 8 + i, lane}])
);
