# SC02-Builder-Champs

### Mochi feelings and emotions

Run `uv run python pet_emotions.py` for an offline pet simulation (no API key).
Run `uv run python gemini_chat.py` for Gemini chat with Mochi's current state.

Commands: `/stats`, `/feed`, `/play`, `/pet`, `/sleep`, `/celebrate`, `/exit`.
The offline demo also supports `/chat` to simulate a conversation interaction.
In Gemini chat, successful replies automatically increase social connection and happiness.
`/reset` clears conversation history while keeping pet stats.

Energy, fullness, happiness, social connection, and curiosity range from 0 to 100.
Elapsed time slowly changes these stats; interactions adjust them immediately.
Absence effects are capped at four hours. Mood and a suggested animation are
derived locally from the stats; rendering animations is a future step.
`/sleep` currently gives an immediate rest boost rather than starting a timed sleep.
Stats persist in `.pet_state.json` (excluded from Git). Gemini receives the current
stats with each message so its tone can reflect Mochi's mood. These are fictional
pet feelings, not an assessment of the user's emotions.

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

Minimize the Mochi page so the desktop cat is active. Pick **Wander**, **Sit**, **Follow cursor** or **ADHD mode**. In **Sit** mode, a Chrome extension watches for YouTube tabs. When one is opened or selected, Mochi runs quickly to the screen's top-right. As soon as Mochi pauses there, the extension closes the YouTube tab. Mochi then runs to the bottom-left and slowly pulls out the “Lock in, no youtube lil bro” box on the desktop. The prompt does not animate on the Mochi menu page. You must keep the Mochi desktop app running; double-clicking Chrome alone cannot start Mochi or let it inspect tabs.

To set this up in Chrome:
1. Start Mochi with `uv run python desktop_pet.py` and select **Sit**. Leave its terminal running.
2. In Chrome, open `chrome://extensions`.
3. Turn on **Developer mode**.
4. Click **Load unpacked** and select this repo's `browser_extension/youtube_guard` folder.
5. Keep the extension enabled. Now you can open Chrome and visit YouTube while Mochi is running in Sit mode. After changing the extension files, click its **Reload** button on this page; restart Mochi after changing its Python files.

**Wander** keeps its original movement behavior. ADHD mode sends Mochi sprinting around the whole screen and starts with a brief full-screen red warning that says “ANGRY MEOW MOEW IS HERE” and “CLICK THE ANGRY MEOW MOEWS TO GET RID OF THEM.” After the warning, a grass field fills the screen behind Mochi and the popups. The Angry Meow Moew image appears at a randomized size from about 0.83 to 1.67 times its original size, roughly one third of its previous size. It reappears half a second after each round. Cat emojis pop up every 0.7 seconds and disappear after two seconds; click one to dismiss it sooner. Five seconds after the grass field appears, the background changes to a rainy grass field and clickable Angry Meow Moew images rain from the top every 0.5 seconds for five seconds. If the face is not clicked within five seconds, a full-screen glitch background appears; after five seconds Mochi opens its page. On the desktop: drag to move, click to pet, double click to reopen the page, right click for a menu (actions, hide, quit). Stop everything with Ctrl+C in the terminal or "Quit Mochi" in the right click menu.

Mood to picture: playful = happy, content = reassuring, curious = scared (wide eyes), hungry = stressed, sleepy = stern, quiet/subdued = sad, fullness under 10 = angry, energy under 10 = fearful. Change `MOOD_EMOTION` in `pet_app/hub.py` to remap.

Adding a new cat: put a sheet with the same 4 x 2 layout in `Cat_pics`, then run
`uv run --with pillow --with scipy python pet_app/tools/slice_cats.py`.

**Peek (optional, off by default):** turn on "Let Mochi peek at my screen" on the page or in the desktop right click menu. While Mochi is out on the desktop, it takes a screenshot every 1/3/5/10 minutes, sends it to Gemini, and shows a tiny comment in its thought bubble (also added to the chat). Screenshots stay in memory and are never saved, but they are sent to Google, so switch it off around private stuff. Needs `GEMINI_API_KEY` and Pillow (installed automatically by `uv run`).

Page settings and the uploaded background are saved in `.pet_app_data/` (excluded from Git).
