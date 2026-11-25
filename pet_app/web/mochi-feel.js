/* How Mochi feels right now, for its games. Mochi's mistakes and moods aren't a difficulty
   setting: they come from its real stats in the app (tired, hungry, happy, stressed...) and from
   how the games are going, like a friend who goes easy on you when it keeps winning. */
(() => {
  const NERVOUS = ["stressed", "scared", "fearful", "sad"];
  const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));

  async function load() {
    try {
      const s = await (await fetch("/api/state")).json();
      return { stats: s.stats || {}, emotion: s.emotion || "reassuring", cat: s.settings?.cat || "brown" };
    } catch {
      return { stats: {}, emotion: "reassuring", cat: "brown" };
    }
  }

  /* game: { mochiAhead: >0 when Mochi has been winning (wins in a row, or score lead),
             <0 when you have, deaths, minutes played } */
  function feel(state, game = {}) {
    const st = state?.stats || {}, emo = game.emotion || state?.emotion || "reassuring";
    const energy = st.energy ?? 70, fullness = st.fullness ?? 70, happiness = st.happiness ?? 70;
    const tired = clamp((45 - energy) / 45 + (game.minutes || 0) * 0.04);
    const hungry = clamp((35 - fullness) / 35);
    const nervous = clamp((NERVOUS.includes(emo) ? 0.55 : 0) + (game.deaths || 0) * 0.08);
    const playful = clamp((happiness - 40) / 60) * (emo === "happy" || emo === "reassuring" ? 1 : 0.6);
    const focused = emo === "angry" || emo === "stern" ? 0.4 : 0;   // competitive mood: fewer slips
    const ahead = game.mochiAhead || 0;
    const easyOnYou = clamp(ahead / 3), tryHarder = clamp(-ahead / 3);
    // how many mistakes compared with an ordinary day (1 = a few small ones)
    const sloppy = clamp(1 + tired * 1.4 + hungry * 0.5 + nervous + easyOnYou * 1.2 - tryHarder * 0.6 - focused, 0.35, 3.2);
    const label = tired > 0.5 ? "sleepy" : nervous > 0.5 ? "nervous" : easyOnYou > 0.6 ? "going easy on you"
      : tryHarder > 0.6 ? "trying its best" : hungry > 0.5 ? "hungry" : playful > 0.6 ? "hyper" : focused ? "focused" : "chill";
    return { tired, hungry, nervous, playful, sloppy, label,
      // which kind of slip fits the mood
      slipWeights: { hesitate: 0.3 + tired * 1.5 + nervous * 0.6, wrongStep: 0.3 + nervous, hop: 0.2 + playful * 1.3, overrun: 0.3 + playful * 0.5 } };
  }

  function pick(weights) {
    let r = Math.random() * Object.values(weights).reduce((a, b) => a + b, 0);
    for (const [k, w] of Object.entries(weights)) if ((r -= w) < 0) return k;
    return Object.keys(weights)[0];
  }

  window.MochiFeel = { load, feel, pick };
})();
