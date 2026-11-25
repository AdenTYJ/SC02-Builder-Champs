// Minecraft Mochi: a cat companion that joins your world as a player.
// Run from this folder with:  npm start
// Settings come ONLY from minecraft_mochi/.env (kept separate from the
// desktop pet's .env and from any other AI tools on this computer).

import path from 'node:path'
import { fileURLToPath } from 'node:url'
import dotenv from 'dotenv'
import mineflayer from 'mineflayer'
import { Brain } from './src/brain.js'
import { makeDesktopLink } from './src/desktop_link.js'
import { Mochi } from './src/mochi.js'

const here = path.dirname(fileURLToPath(import.meta.url))
const env = {}
dotenv.config({ path: path.join(here, '.env'), processEnv: env, quiet: true })
const setting = (key, fallback = '') => (env[key] ?? fallback).trim()

const config = {
  host: setting('MINECRAFT_HOST', '127.0.0.1'),
  port: Number(setting('MINECRAFT_PORT', '25568')),
  version: setting('MINECRAFT_BOT_VERSION', '1.21.11'),
  username: setting('BOT_NAME', 'Mochi'),
  owner: setting('MINECRAFT_OWNER'),
}

if (!config.owner || config.owner === 'YourMinecraftName') {
  console.error('Set MINECRAFT_OWNER in minecraft_mochi/.env to your Minecraft username first.')
  process.exit(1)
}

const brain = new Brain({
  apiKey: setting('MINECRAFT_GEMINI_API_KEY').replace(/^YOUR_.*$/, ''),
  model: setting('MINECRAFT_GEMINI_MODEL', 'gemini-3.5-flash-lite'),
  maxPerHour: Number(setting('MAX_AI_CALLS_PER_HOUR', '60')),
})
const desktop = makeDesktopLink(setting('MOCHI_DESKTOP_URL'))

console.log(`Gemini: ${brain.enabled ? `on (${brain.model}, max ${brain.maxPerHour}/hour)` : 'off, simple commands only'}`)

let retries = 0
function connect() {
  console.log(`Connecting ${config.username} to ${config.host}:${config.port} (as ${config.version}), owner ${config.owner}...`)
  const bot = mineflayer.createBot({
    host: config.host,
    port: config.port,
    username: config.username,
    version: config.version,
    auth: 'offline', // no Microsoft account needed on your own offline-mode server
  })
  new Mochi(bot, { owner: config.owner, brain, desktop })
  bot.once('spawn', () => {
    retries = 0
    console.log('Mochi joined the world! Talk to it in chat, e.g. "mochi follow".')
  })
  bot.on('kicked', (reason) => console.log('Kicked:', typeof reason === 'string' ? reason : JSON.stringify(reason)))
  bot.on('error', (err) => console.log('Connection problem:', err.message))
  bot.once('end', () => {
    const wait = Math.min(60, 5 * ++retries)
    console.log(`Disconnected. Trying again in ${wait}s (Ctrl+C to stop).`)
    setTimeout(connect, wait * 1000)
  })
}

connect()
