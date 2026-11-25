# SC02-Builder-Champs

### Mochi feelings and emotions

Run `uv run python pet_emotions.py` for an offline pet simulation (no API key).
Run `uv run python gemini_chat.py` for Gemini chat with Mochi's current state.

Commands: `/stats`, `/feed`, `/play`, `/pet`, `/sleep`, `/celebrate`, `/exit`.
The offline demo also supports `/chat` to simulate a conversation interaction.
In Gemini chat, sending a message increases social connection and happiness before
Mochi replies, even if the API request fails. `/reset` clears conversation history
and its memory summary while keeping pet stats.

Energy, fullness, happiness, social connection, and curiosity range from 0 to 100.
Lower fullness means greater hunger. Every complete simulated minute applies the
hourly decay rates with independent random multipliers of 0.7–1.3. Baseline losses
are energy 7, fullness 12, happiness 3, and social 8: about 30 points combined per
hour before hunger modifiers or stats reaching zero. Curiosity grows by about 3
points per hour separately. Partial minutes
are retained across reads and saves. Absence effects are capped at four hours.
Fullness below 30 increases energy loss by 50%. Curiosity rises during inactivity.

Action effects are sampled directly from explicit `(minimum, maximum)` ranges
in `EFFECTS`, then adjusted by the mood before the action. For example, play
gains 10–20 happiness and costs 7–13 energy before mood modifiers. Sleepy
Mochi loses more energy and gains less enjoyment from play, but recovers more from
sleep. Hungry Mochi enjoys play less and benefits more from feeding. Playful Mochi
gets more happiness and social benefit from play; curious Mochi satisfies more
curiosity through play; quiet Mochi gets more social benefit from petting and chat.
`/sleep` gives an immediate boost rather than starting timed sleep.

Mood is selected locally using weighted randomness: social need favors quiet,
lower happiness favors composed, high energy/fullness/happiness/social favors
playful, and curiosity favors curious. Content is the relaxed baseline. Energy
below 25 overrides this with sleepy; otherwise fullness below 25 selects hungry.
The mood stays stable between interactions and five-minute simulation updates.
Checking stats does not reroll the mood. Animation hints include sleep,
look_for_food, sit, run_around, explore, and idle; actual sprite rendering is future work.

Gemini receives the current stats, mood, and tone guidance with each reply.
Low energy/fullness reduce excitement and playfulness; curiosity encourages gentle
questions about the user's activity. These are fictional pet feelings, not an
assessment of the user's emotions.

Conversation memory keeps the latest 20 complete user–Mochi exchanges (about 40
messages), plus the current pending input. Stored messages contain only the actual
conversation; each request adds Mochi's personality, the latest pet state, and a
rolling memory summary separately. Old stat snapshots are not retained.

When exchanges leave the window, an additional Gemini request updates a single
summary of preferences, tasks, important facts, and unresolved questions, capped
at 2,000 characters. Recent exchanges remain verbatim; older minor details may be
lost. If summarization fails or returns no text, the previous summary remains and
older exchanges are still discarded, with a notice. Chat and summary memory last
only for the current run. Failed or empty chat replies do not commit new messages.

Idle replies attach to the latest exchange; a check-in before any user message is
kept separately until the first compaction. Check-in application events never enter
stored history or summaries. Both normal replies and check-ins use the same memory.
This limits exchange count rather than exact tokens; long individual messages or
replies can still produce large requests.

While Gemini chat is running, Mochi attempts one short check-in after ten minutes
without nonempty input, then waits for user activity before another attempt.
Check-ins use the conversation history but do not impersonate user messages or
increase social stats. A failed check-in is not repeatedly retried. Requests run
serially; input received during a reply is queued. Standard terminal output may
interrupt a partially typed line; the input is retained.

Stats, cached mood, and simulation timing persist atomically in `.pet_state.json`
(excluded from Git), including on clean exit and Ctrl+C. Existing stats files load
without migration. Random generator state is not persisted, so future random draws
can differ after restarting.

Tuning constants are at the top of `pet_emotions.py`: `RATES`, `EFFECTS`,
`STEP_SECONDS`, `MAX_ABSENCE_SECONDS`, `MOOD_STEPS`, and `DECAY_VARIATION`. `gemini_chat.py` defines `IDLE_SECONDS` (600) and
`POLL_SECONDS` (0.25), `HISTORY_EXCHANGE_LIMIT` (20), and
`SUMMARY_MAX_CHARACTERS` (2000). No additional dependencies are required.

Run checks with `uv run python -m unittest discover -s tests`.


# SET UP STEPS

### Requirements
- Python 3.14+ 
- UV package Manager
- Google Gemini API Key (Put in .env file)

### Setup Virtual Environment
- In your search bar, after installing python
    - ">select interpreter" > Python: Select        Interpreter
    - Create Virtual Environment
    - Quick Create
    - Copy the command to open your venv [for me (ON MAC) its (source "/Users/aokden/School Stuff/Year 1/SC02-Builder-Champs/.venv/bin/activate")]

### Setup UV manager
- Either install locally on your computer or just install in your venv
- Locally: Refer to documentation (https://docs.astral.sh/uv/getting-started/installation/)
- In Venv: pip install uv (assume you have pip install already)
- After installing, in terminal, enter and run "uv init"

### Setup Env File
- Copy .env.example to a .env file
- Fill in the API Keys

### Install all packages
#### MAKE SURE YOUR VENV IS UP
![Terminal Example](Files/image.png)
- In terminal, run "uv sync" - installs all needed libraries to your venv (MAKE SURE YOUR VENV IS RUNNING)

#### UV Cheatsheet
- uv run -> runs your selected file
- uv sync -> syncs your packages with the uv.lock file, similar to pip install requirements.txt, always run after removing/adding libraries and packages
- uv add ____package name____ -> basically pip install ____
- uv remove ____package name____ -> removes the selected package
- uv init -> initialises uv in your package

## Desktop pet (web page + desktop Mochi)
Supports Windows and macOS. On macOS, `uv run` automatically installs the Qt
renderer used for a transparent desktop pet; no separate Tkinter install is needed.
Windows uses Tkinter, which must be included in your Python installation.
On Mac, use right click or Control-click to open the pet menu. Optional screen
peeking requires Screen Recording permission in System Settings > Privacy & Security
for the app running Python (such as Terminal or your IDE).

Run `uv run python desktop_pet.py`. A Mochi window opens with:
- Mochi on a stage (upload your own background picture), with a thought bubble showing the suggested animation
- Feed, Play, Pet, Sleep and Celebrate buttons, plus a chat box (uses Gemini if `GEMINI_API_KEY` is set, otherwise offline replies)
- Live stats on the side, and Mochi's picture changes to match the mood
- A cat picker (beige, black, blue, brown, grey) and desktop settings

Minimize the window and Mochi hops out onto your desktop. Pick **Wander**, **Sit** or **Follow cursor**. On the desktop: drag to move, click to pet, double click to reopen the page, right click for a menu (actions, hide, quit).

**Throw Mochi around:** grab Mochi and fling it. It flies at the speed of your swing, bounces off the edges and top of the screen, and lands on the taskbar a bit dizzy. Let go without moving to just put it down, and click it mid-air to catch it. A few throws count as playtime, but throw it too much and it gets grumpy. Stop everything with Ctrl+C in the terminal or "Quit Mochi" in the right click menu.

Mood to picture: playful = happy, content = reassuring, curious = scared (wide eyes), hungry = stressed, sleepy = stern, quiet/subdued = sad, fullness under 10 = angry, energy under 10 = fearful. Change `MOOD_EMOTION` in `pet_app/hub.py` to remap.

Adding a new cat: put a sheet with the same 4 x 2 layout in `Cat_pics`, then run
`uv run --with pillow --with scipy python pet_app/tools/slice_cats.py`.

**Peek (optional, off by default):** turn on "Let Mochi peek at my screen" on the page or in the desktop right click menu. While Mochi is out on the desktop, it takes a screenshot every 1/3/5/10 minutes, sends it to Gemini, and shows a tiny comment in its thought bubble (also added to the chat). Screenshots stay in memory and are never saved, but they are sent to Google, so switch it off around private stuff. Needs `GEMINI_API_KEY` and Pillow (installed automatically by `uv run`).

Page settings and the uploaded background are saved in `.pet_app_data/` (excluded from Git).

## Minecraft Mochi
Mochi can also join your Minecraft Java world as a companion that follows you, gathers and fights. It lives in `minecraft_mochi/` (Node.js), has its own settings file and Gemini key, and never touches the desktop pet or Ollama. See `minecraft_mochi/README.md` for setup.

## Camera Mochi (webcam AR)
Run `uv run python camera_pet.py`. Mochi appears on your webcam: it walks around, can go behind you (your body hides it) or in front of you, sits on laptops and books, eats food you show it and pounces on balls.

- Stroke Mochi with your hand to pet it, poke it with a finger (too many pokes and it gets grumpy)
- Pinch it to pick it up. Lift it, swing fast and let go to throw it: it spins, leaves a trail, bounces off the edges and lands dizzy. Throws use your fastest moment of the swing, and if your hand blurs out of view mid-swing that counts as letting go
- Swat it with a fast open hand (sideways) to knock it flying
- Hold it up to your mouth and open wide to eat it (it escapes a few seconds later)
- Open palm: Mochi comes over. Wave: it says hi. Thumbs up: celebrate. Peace sign: hide and seek
- Point with one finger: a red laser dot appears on your fingertip and Mochi chases it (bring it to the floor and it pounces)
- Closed fist = a pretend treat: Mochi begs under it. Open your hand to give it the treat
- Make a heart with both hands for hearts. Clap to startle it, clap twice for a party dance. Thumbs down: it sulks
- Face: pucker for a kiss, wink and it winks back, smile big and it notices
- Keys: F feed, P play, S sleep, C celebrate, N next cat, D debug view (shows what the camera detects), H help, Q quit
- Use `--camera 1` for another webcam, or `--source video.mp4` to try it on a video

It uses the same stats and cat as desktop Mochi. Vision runs locally with MediaPipe (person cut-out, hand gestures, object detection); camera frames are never saved or sent anywhere. The four small models (about 17 MB) download to `.pet_app_data/models` on first run.

## Dance with Mochi (rhythm game)

Open the Mochi page and choose **Dance** in the Games card (it's also on the Games page). The short, English four-arrow game
runs in an iframe; the parent page keeps its presence heartbeat and uses the
currently selected cat sprite. At the end of a completed round, the game sends
the result to the page and triggers the existing `play` pet action once.
Closing or pausing mid-song does not grant the action. No new Python packages
are needed.

The game lives in `pet_app/web/rhythm/`: `song.js` holds music metadata and
a beat-indexed chart, `engine.js` judges notes and scores the scripted pet,
`audio.js` owns the Web Audio clock and the current synthesised placeholder,
and `game.js` renders the game and sends the result. The local server serves
only the listed game files and music in `rhythm/music/`; the parent page
communicates with the game through same-origin messages.

To replace the placeholder, add a licensed original OGG, MP3 or WAV file in
`pet_app/web/rhythm/music/`, then set `SONG.audioUrl` in `song.js` to
`/rhythm/music/filename.ogg`. Set `bpm`, `totalBeats`, and
`firstBeatOffsetSeconds` (the seconds from the start of the file to beat 0).
The chart is `{beat, lane}`, where lanes 0, 1, 2, 3 mean left, down, up,
right. Keep one stable tempo and a clear 4/4 beat for the first track; the
current demo is 120 BPM and about 40 seconds long. Adjust the chart alongside
the new music. Its current synthesis needs no audio asset or network call.

## Mochi Dash / Pet Race

Run `uv run python desktop_pet.py` and click **Mochi Dash** in the Games card on the Mochi page (it's also on the Games page). Pick **Easy** or **Hard Survival**, then click **Start race**. The player races the selected Mochi cat, controlled by a small local obstacle decision algorithm. Mochi starts with its existing pet stats, and like the other games its slips come from how it feels (`pet_app/web/mochi-feel.js`): sleepy, nervous or upset Mochi trips more, and it goes easy on you when it's far ahead. No Gemini API key or extra dependency is needed for the race.

- **Space / Up**: jump over crates; **Down / S**: slide under gates; **P**: pause.
- Food and energy are collected automatically during the run in **both** levels. Food raises fullness; energy also raises social and happiness.
- Easy has fewer obstacles and no survival gate. Hard adds more obstacles, energy drain, and mood requirements. Both racers need at least two food and two energy pickups, energy >= 20, fullness >= 30, social and happiness >= 55, anger and sadness <= 55 before either can cross the finish line.
- The first eligible racer across ends the game. Score = progress (up to 500) + 3 per successful dodge + 3 per pickup + 120 for the winner. The result shows who finished first and the point difference.
- The race uses temporary match stats. At the end it triggers Mochi's existing Play action once; match status is not persisted into the pet's energy/fullness values.
- Quick check without a browser: `node tests/race_smoke.cjs`.

## Games with Mochi
Click "🎮 Play games with Mochi" on the Mochi page (or go to http://127.0.0.1:8765/games while the app runs) to open the games list. Mochi plays as the cat you picked, with its emotion faces.

- **Ember & Cat**: pick who you play with "You play", Ember (fire, orange door) or the Cat (water, blue door). Mochi plays the other one. Move with arrow keys or WASD. Co-op: the blue door is behind a gold gate, so whoever plays Ember usually holds the gold plate while the Cat goes through. Race: first to the far door wins, and you can give yourself a head start.
- Gemini decides what Mochi does (rush to its door, follow you, or wait) and what it says in its thought bubble. A route-finder works out the actual running and jumping. Gemini is only asked when something happens (start, gate, death, win or lose) or every few seconds at most, so one game uses just a handful of requests.
- No `GEMINI_API_KEY`, or the free limit runs out? Mochi still plays using simple rules.
- Co-op teamwork: when Mochi is the Cat, hold the gold plate and Mochi goes through the gate. Wait by the gate for a second and Mochi runs back to hold the plate for you. If you're at your door while Mochi is stuck, it asks you to go back to the plate. When Mochi is Ember, it holds the plate for you until you reach the blue door, then goes home.
- Mochi plays like a friend, not a robot. Its small mistakes (hesitating, a wrong step, a silly hop) come from how it feels in the app: sleepy when its energy is low, nervous when it's stressed or keeps dying, bouncy when it's happy. It goes easy on you when it keeps winning and tries harder when you're beating it. Mistakes are tested first so they never walk Mochi into lava or water. The game shows how Mochi is feeling.
- It waits for you: Mochi doesn't start until you move. If you stop, it stops too ("You there?"), and if you stay still a while it comes over and hops around you, then carries on when you do. In Dance, if you stop pressing keys Mochi stops scoring and bounces around waiting for you.
- Winning or losing a game counts as play time for Mochi's stats.

To add another game, put its HTML page in `pet_app/games/` and add it to the `GAMES` list in `pet_app/games/__init__.py`. The original files in `games/` are kept as they were.

