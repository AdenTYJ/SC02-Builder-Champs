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
`SUMMARY_MAX_CHARACTERS` (2000). Changing these needs no extra dependencies.

Run checks with `uv run python -m unittest discover -s tests`.


## Quick start on macOS (Apple Silicon M3)

These steps were verified on an M3 Mac (`arm64`) with uv 0.12 and Python 3.14.
They also work on M1/M2/M4 Macs. You do not need to install Python manually,
create a virtual environment in VS Code, or install Tkinter: uv downloads a
native arm64 Python and installs the macOS arm64 Qt packages from `uv.lock`.

### 1. Install uv (once per Mac)

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Or with Homebrew: `brew install uv`.

Close and reopen the terminal (or run `exec $SHELL -l`) so `uv` is on your
`PATH`, then check it with `uv --version`.

### 2. Open the project folder

```sh
cd ~/Downloads/SC02-Builder-Champs   # change this if you cloned it elsewhere
```

### 3. Install Python and packages

```sh
uv python install 3.14
uv sync
```

`uv sync` reads `.python-version` (3.14) and `uv.lock`, creates/uses the local
`.venv`, and installs every dependency needed on macOS, including
`pyside6-essentials` for the transparent desktop window. You do **not** need to
activate the venv: every `uv run` command below uses it automatically. Having a
venv active in your editor is fine too, but is not required.

Confirm you are running native Apple Silicon Python (this should print `arm64`):

```sh
uv run python -c "import platform; print(platform.machine())"
```

### 4. Add a Gemini API key (optional)

```sh
cp .env.example .env
```

Open `.env` in any text editor and set `GEMINI_API_KEY=your_key_here`. The key is
only needed for `gemini_chat.py`, chat inside the desktop pet, and the optional
screen-peek feature. `pet_emotions.py`, the tests, and the desktop UI work
without it (chat replies fall back to offline responses).

### 5. Run it

```sh
uv run python pet_emotions.py                 # offline pet simulation
uv run python gemini_chat.py                  # chat with Mochi (needs API key)
uv run python desktop_pet.py                  # web page + desktop Mochi
uv run python -m unittest discover -s tests   # checks (43 tests)
```

Run `desktop_pet.py` from a normal Terminal session on the Mac desktop, not over
SSH. It starts a local page at http://127.0.0.1:8765 and, if Chrome or Edge is
installed, opens it in an app-style window; otherwise it uses your default
browser. Press `Ctrl+C` in the terminal to stop everything. Useful flags:
`--no-desktop` (page only), `--no-browser` (don't open the page), and
`--port 8767` (if 8765 is already in use).

### macOS desktop notes

- Qt/PySide6 is installed automatically by `uv sync` as an arm64 wheel. There is
  no Tkinter, XQuartz, or Xcode requirement for the desktop pet.
- Minimize the Mochi page and Mochi hops out onto the desktop. Choose **Wander**,
  **Sit**, or **Follow cursor**; drag to move, click to pet, and double-click to
  reopen the page.
- Open the desktop menu with a right-click, **Control-click**, or a two-finger
  click. Use **Quit Mochi** there or `Ctrl+C` in the terminal to stop.
- Optional screen peek needs Screen Recording permission: go to System Settings
  → Privacy & Security → Screen Recording, enable the terminal or IDE you launch
  the app from (Terminal, iTerm, VS Code, etc.), then restart that app.
  Screenshots stay in memory and are never saved, but they are sent to Google.
- Settings and the uploaded background live in `.pet_app_data/`; pet stats live
  in `.pet_state.json`. Both are git-ignored.

### If something goes wrong

- **`uv: command not found`** — reopen the terminal, or run
  `export PATH="$HOME/.local/bin:$PATH"`. Homebrew installs uv elsewhere; check
  `brew --prefix uv`.
- **Wrong architecture or Python import errors** — check `uname -m` (it must say
  `arm64`). If Terminal is running under Rosetta, quit it, turn off "Open using
  Rosetta" in Finder → Get Info, then rebuild the environment with
  `rm -rf .venv && uv sync`. This keeps `.pet_state.json` and your settings.
- **PySide6/Qt errors after an upgrade** — run
  `uv sync --reinstall-package pyside6-essentials`.
- **"Address already in use"** — choose another port:
  `uv run python desktop_pet.py --port 8767`.
- **Gemini errors** — check that `.env` has a valid key. Offline commands still work.

#### uv cheatsheet

- `uv run <command>` — run using the project's environment (no activation needed)
- `uv sync` — sync packages with `uv.lock`; run again after changing dependencies
- `uv add <package>` / `uv remove <package>` — add or remove a dependency

## Desktop pet details (macOS)

`uv run python desktop_pet.py` opens a Mochi window with:
- Mochi on a stage (upload your own background picture), with a thought bubble showing the suggested animation
- Feed, Play, Pet, Sleep and Celebrate buttons, plus a chat box (uses Gemini if `GEMINI_API_KEY` is set, otherwise offline replies)
- Live stats on the side, and Mochi's picture changes to match the mood
- A cat picker (beige, black, blue, brown, grey) and desktop settings

Mood to picture: playful = happy, content = reassuring, curious = scared (wide eyes), hungry = stressed, sleepy = stern, quiet/subdued = sad, fullness under 10 = angry, energy under 10 = fearful. Change `MOOD_EMOTION` in `pet_app/hub.py` to remap.

Adding a new cat: put a sheet with the same 4 x 2 layout in `Cat_pics`, then run
`uv run --with pillow --with scipy python pet_app/tools/slice_cats.py`.

**Peek (optional, off by default):** turn on "Let Mochi peek at my screen" on the page or in the desktop menu (Control-click). While Mochi is out on the desktop, it takes a screenshot every 1/3/5/10 minutes, sends it to Gemini, and shows a tiny comment in its thought bubble (also added to the chat). Screenshots stay in memory and are never saved, but they are sent to Google, so switch it off around private stuff. Needs `GEMINI_API_KEY`, Screen Recording permission, and Pillow (installed by `uv sync`).
