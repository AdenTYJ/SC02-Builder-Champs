# Minecraft Mochi

Mochi the cat joins your Minecraft Java world as a player. It follows you,
fights hostile mobs, gathers resources, eats when hungry and hands you items.
You talk to it in the normal Minecraft chat.

- **Free:** following, fighting, gathering and eating are plain code. Gemini is only
  used when you chat in your own words, and simple commands never use it.
- **Separate:** reads only `minecraft_mochi/.env`, has its own Gemini key setting
  (`MINECRAFT_GEMINI_API_KEY`), its own chat memory, and never uses Ollama.
- **Safe for builds:** Mochi never breaks blocks while walking. It only digs the
  exact blocks you ask it to gather.

## How it connects

```
You (Minecraft 26.3) ──────────────────────────► Your world (local server, 26.3, port 25565)
Mochi bot (speaks 26.1) ──► ViaProxy (port 25568) ──┘   (translates 26.1 to 26.3)
```

The bot library (Mineflayer) currently supports up to Minecraft 26.1, so ViaProxy
translates for it. Your world stays on 26.3.

## One-time setup (Windows)

1. **Node.js:** install the LTS version from https://nodejs.org. Check with `node --version`.
2. **Java:** install a recent Java (Temurin, https://adoptium.net). 26.x servers need a
   new Java; if the server says `UnsupportedClassVersionError`, install a newer one.
3. **Make a local server for your world** (outside the project folder, e.g. `C:\Users\<you>\MochiServer`):
   1. Download the **26.3** `server.jar` from https://www.minecraft.net/download/server
   2. Run it once: `java -Xmx2G -jar server.jar nogui`. It stops and creates `eula.txt`.
      Open `eula.txt` and change `eula=false` to `eula=true`.
   3. Open `server.properties` and set:
      ```
      online-mode=false
      spawn-protection=0
      server-port=25565
      ```
      (`online-mode=false` lets Mochi join without an account. Only do this on your
      own computer, don't open the port to the internet.)
   4. **Copy** (don't move) your singleplayer world from
      `%APPDATA%\.minecraft\saves\<World name>` into the server folder, and rename the
      copy to `world`. Your original singleplayer world stays untouched.
      Note: your inventory and position from singleplayer may not carry over, because
      servers store each player separately.
4. **ViaProxy:** download the latest `ViaProxy-*.jar` from
   https://github.com/ViaVersion/ViaProxy/releases and double click it. Set
   - Server address: `127.0.0.1:25565`
   - Server version: `26.3` (if it isn't listed, use a newer ViaProxy build)
   - Authentication: none / offline

   then press **Start**. It listens on port `25568`.
5. **Mochi's settings:** in this folder, copy `.env.example` to `.env` and set
   `MINECRAFT_OWNER` to your Minecraft username. For AI chat, make a new project in
   Google AI Studio, create a key there, and put it in `MINECRAFT_GEMINI_API_KEY`.
6. **Install Mochi:** in a terminal inside `minecraft_mochi`, run `npm install`.

## Every time you play

1. Start the server: `java -Xmx2G -jar server.jar nogui` (in the server folder)
2. Start ViaProxy and press **Start**
3. Open Minecraft 26.3 → Multiplayer → Direct Connection → `localhost`
4. In a terminal inside `minecraft_mochi`: `npm start`

Mochi appears next to the world spawn and walks over to you.

## Talking to Mochi

Start a chat message with "mochi". Simple commands (no AI needed):

| Say | Mochi does |
|---|---|
| `mochi follow` / `mochi come` | follows you |
| `mochi stay` / `mochi stop` | waits where it is (cancels jobs) |
| `mochi guard` | fights hostile mobs near you (on by default) |
| `mochi calm` | only fights back if something is right next to it |
| `mochi get 10 wood` | gathers wood, stone, coal, iron, copper, dirt, sand or gravel (or an exact block like `oak_log`) |
| `mochi give me wood` / `mochi give me everything` | throws the items to you (keeps its tools and armour) |
| `mochi eat` | eats food from its inventory |
| `mochi status` | health, hunger, what it's doing, what it's carrying |
| `mochi help` | lists commands |

Anything else, like "mochi can you grab some logs for the house?", goes to Gemini,
which replies in character and picks one of the actions above.

Give Mochi tools and food by throwing them at it (press Q while looking at it).
It needs a pickaxe for stone and ores.

## Limits

- Mochi can't craft, build, swim well or use bows. It walks around obstacles rather
  than digging through them, so ores deep inside rock may be out of reach.
- It doesn't fight ghasts, phantoms, endermen or piglins (to avoid starting fights).
- Free Gemini keys have small daily limits. When the limit is hit, Mochi takes a
  10 minute break from AI chat but still understands every simple command.

## Tests

`npm test` (no Minecraft or Gemini needed).
