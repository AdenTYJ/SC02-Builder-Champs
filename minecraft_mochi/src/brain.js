// Mochi's Gemini "brain". Only called when you chat to Mochi with something
// the simple command parser doesn't understand, to save free-tier requests.
// Uses its own key (MINECRAFT_GEMINI_API_KEY). Never uses Ollama.

import { ACTIONS, clampAmount, kindFromWord } from './commands.js'

const SYSTEM = `You are Mochi, a small, cute, slightly cheeky cat who is the player's companion inside Minecraft.
You talk in short, playful chat lines (max 2 short sentences, under 180 characters), sometimes with a little Singlish like "lah" or "sia".
Never use emojis (Minecraft chat can't show them). Stay in character as a pet cat.
Each message, pick ONE action that fits what the player wants:
- follow: walk with the player
- stay: stop and wait where you are
- gather: collect a resource (set "kind" to one of wood, stone, coal, iron, copper, dirt, sand, gravel, and "amount" 1-64)
- guard: fight hostile mobs near the player
- calm: stop fighting mobs
- eat: eat food from your inventory
- give: give items to the player (set "kind" to a resource name, or "all")
- status: tell the player how you're doing
- none: just chat, change nothing
If the player asks for something you can't do (crafting, building, flying), say so cutely and pick "none".`

const SCHEMA = {
  type: 'OBJECT',
  properties: {
    reply: { type: 'STRING' },
    action: { type: 'STRING', enum: ACTIONS },
    kind: { type: 'STRING', nullable: true },
    amount: { type: 'INTEGER', nullable: true },
  },
  required: ['reply', 'action'],
}

export class Brain {
  /**
   * @param {object} opts
   * @param {string} opts.apiKey MINECRAFT_GEMINI_API_KEY (empty = commands only)
   * @param {string} opts.model e.g. gemini-3.5-flash-lite
   * @param {number} opts.maxPerHour hard cap on requests per hour
   * @param {object} [opts.client] injected GoogleGenAI-like client (tests)
   * @param {() => number} [opts.now]
   */
  constructor({ apiKey, model, maxPerHour = 60, minGapMs = 3000, client = null, now = Date.now }) {
    this.apiKey = apiKey
    this.model = model
    this.maxPerHour = maxPerHour
    this.minGapMs = minGapMs
    this.client = client
    this.now = now
    this.calls = [] // timestamps in the last hour
    this.history = [] // short memory of this Minecraft session only
    this.disabledUntil = 0
  }

  get enabled() {
    return Boolean(this.apiKey || this.client)
  }

  /** Why we can't call Gemini right now, or null if we can. */
  blockedReason() {
    if (!this.enabled) return 'no-key'
    const t = this.now()
    if (t < this.disabledUntil) return 'cooling-down'
    this.calls = this.calls.filter((c) => t - c < 3600_000)
    if (this.calls.length >= this.maxPerHour) return 'hourly-cap'
    const last = this.calls[this.calls.length - 1]
    if (last && t - last < this.minGapMs) return 'too-fast'
    return null
  }

  async getClient() {
    if (!this.client) {
      const { GoogleGenAI } = await import('@google/genai')
      this.client = new GoogleGenAI({ apiKey: this.apiKey })
    }
    return this.client
  }

  /**
   * Ask Gemini what to do. Returns {reply, action, kind?, amount?} or
   * {error} when Gemini can't be used (caller falls back to commands).
   */
  async think(playerName, message, situation) {
    const blocked = this.blockedReason()
    if (blocked) return { error: blocked }
    this.calls.push(this.now())
    const prompt = `Situation (JSON): ${JSON.stringify(situation)}\n${playerName} says: ${message}`
    const contents = [...this.history, { role: 'user', parts: [{ text: prompt }] }]
    try {
      const client = await this.getClient()
      const res = await client.models.generateContent({
        model: this.model,
        contents,
        config: {
          systemInstruction: SYSTEM,
          responseMimeType: 'application/json',
          responseSchema: SCHEMA,
          temperature: 0.8,
        },
      })
      const decision = cleanDecision(JSON.parse(res.text))
      this.remember(`${playerName} says: ${message}`, decision.reply)
      return decision
    } catch (err) {
      const text = String(err?.message || err)
      // Quota or rate limit: stop asking for a while instead of hammering the API.
      if (/429|RESOURCE_EXHAUSTED|quota/i.test(text)) this.disabledUntil = this.now() + 10 * 60_000
      return { error: text.slice(0, 200) }
    }
  }

  remember(userText, reply) {
    this.history.push({ role: 'user', parts: [{ text: userText }] }, { role: 'model', parts: [{ text: JSON.stringify({ reply }) }] })
    this.history = this.history.slice(-12) // last 6 exchanges
  }
}

export function cleanDecision(raw) {
  const action = ACTIONS.includes(raw?.action) ? raw.action : 'none'
  const reply = String(raw?.reply ?? '').replace(/\s+/g, ' ').trim().slice(0, 220) || 'Mrrp?'
  const out = { reply, action }
  if (action === 'gather') {
    const kind = kindFromWord(String(raw.kind ?? ''))
    if (!kind) return { reply, action: 'none' }
    out.kind = kind
    out.amount = clampAmount(raw.amount ?? 8)
  }
  if (action === 'give') {
    const k = String(raw.kind ?? 'all').toLowerCase()
    out.kind = ['all', 'everything', ''].includes(k) ? 'all' : (kindFromWord(k) ?? 'all')
  }
  return out
}
