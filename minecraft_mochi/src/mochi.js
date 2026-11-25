// Mochi's behaviour in Minecraft: follow the owner, fight hostile mobs,
// gather resources, eat when hungry and hand items over. Plain code, no AI:
// Gemini only decides *which* of these to do when you chat in your own words.

import pathfinderPkg from 'mineflayer-pathfinder'
import { KINDS, HELP_TEXT, addressedTo, parseCommand } from './commands.js'

const { pathfinder, Movements, goals } = pathfinderPkg

const HOSTILES = new Set([
  'zombie', 'zombie_villager', 'husk', 'drowned', 'skeleton', 'stray', 'bogged', 'wither_skeleton',
  'spider', 'cave_spider', 'creeper', 'witch', 'slime', 'magma_cube', 'pillager', 'vindicator',
  'evoker', 'ravager', 'vex', 'blaze', 'silverfish', 'endermite', 'guardian', 'elder_guardian',
  'hoglin', 'zoglin', 'piglin_brute', 'breeze', 'creaking', 'warden',
])
const NEVER_TARGET = new Set(['ghast', 'phantom', 'enderman', 'zombified_piglin', 'piglin', 'warden'])
const BAD_FOOD = new Set(['rotten_flesh', 'spider_eye', 'poisonous_potato', 'pufferfish', 'chorus_fruit', 'suspicious_stew'])
const TIERS = ['netherite', 'diamond', 'iron', 'stone', 'copper', 'golden', 'wooden']
const KEEP_WHEN_GIVING = /(_sword|_axe|_pickaxe|_shovel|_hoe|_helmet|_chestplate|_leggings|_boots|^shield$)/

const tierRank = (name) => {
  const i = TIERS.findIndex((t) => name.startsWith(t + '_'))
  return i === -1 ? TIERS.length : i
}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

export function bestItem(items, suffixes) {
  const matches = items.filter((i) => suffixes.some((s) => i.name.endsWith(s)))
  matches.sort((a, b) => tierRank(a.name) - tierRank(b.name) || suffixes.findIndex((s) => a.name.endsWith(s)) - suffixes.findIndex((s) => b.name.endsWith(s)))
  return matches[0] ?? null
}

export function kindSpec(kind) {
  if (KINDS[kind]) return KINDS[kind]
  // A raw block name such as "oak_log" or "diamond_ore".
  const tool = /log|wood|planks/.test(kind) ? 'axe' : /dirt|sand|gravel|clay|snow|mud/.test(kind) ? 'shovel' : 'pickaxe'
  return { blocks: (n) => n === kind, items: (n) => n === kind || n === kind.replace(/^(deepslate_)?(.*)_ore$/, '$2'), tool }
}

export class Mochi {
  constructor(bot, { owner, brain, desktop = async () => false, log = console.log }) {
    this.bot = bot
    this.owner = owner
    this.brain = brain
    this.desktop = desktop
    this.log = log
    this.mode = 'follow' // follow | stay | gather
    this.guarding = true
    this.target = null
    this.job = 0 // bumps to cancel the running gather/give job
    this.busy = null // description of current job
    this.eating = false
    this.lastAttack = 0
    this.lastNag = {}
    this.goalKey = null
    this.diedRecently = false

    bot.loadPlugin(pathfinder)
    bot.once('spawn', () => this.onFirstSpawn())
    bot.on('spawn', () => {
      if (this.diedRecently) this.say('I fainted... but I\'m back! *shakes fur*')
      this.diedRecently = false
    })
    bot.on('death', () => {
      this.diedRecently = true
      this.target = null
    })
    bot.on('chat', (user, msg) => this.onChat(user, msg))
    bot.on('whisper', (user, msg) => this.onChat(user, `${bot.username} ${msg}`))
  }

  // ---------- setup ----------
  onFirstSpawn() {
    const moves = new Movements(this.bot)
    moves.canDig = false // never break blocks while walking, so builds stay safe
    moves.allow1by1towers = false
    moves.scafoldingBlocks = []
    moves.allowSprinting = true
    this.moves = moves
    this.bot.pathfinder.setMovements(moves)
    this.say(`Mrrp! Mochi is here. Say "${this.bot.username} help" to see what I can do.`)
    this.timer = setInterval(() => this.tick().catch((e) => this.log('tick error:', e.message)), 400)
    this.bot.once('end', () => clearInterval(this.timer))
  }

  say(text) {
    if (!text) return
    for (let i = 0; i < text.length && i < 500; i += 250) this.bot.chat(text.slice(i, i + 250))
  }

  nag(key, text, everyMs = 120_000) {
    const t = Date.now()
    if (t - (this.lastNag[key] || 0) > everyMs) {
      this.lastNag[key] = t
      this.say(text)
    }
  }

  ownerEntity() {
    return this.bot.players[this.owner]?.entity ?? null
  }

  setGoal(key, goal, dynamic = false) {
    if (this.goalKey === key) return
    this.goalKey = key
    this.bot.pathfinder.setGoal(goal, dynamic)
  }

  // ---------- main loop ----------
  async tick() {
    const bot = this.bot
    if (!bot.entity || this.eating) return

    if (bot.food <= 14 || (bot.health < 12 && bot.food < 20)) {
      await this.eat(false)
      return
    }

    // Fighting comes first (always defend itself, guard the owner if guarding).
    if (this.updateTarget()) {
      this.fight()
      return
    }
    if (this.mode === 'gather' || this.busy) return // the job drives the pathfinder

    const owner = this.ownerEntity()
    if (this.mode === 'follow') {
      if (owner) this.setGoal(`follow:${owner.id}`, new goals.GoalFollow(owner, 2.5), true)
      else this.nag('lost', `${this.owner}, where are you? I can't see you!`, 60_000)
    } else if (this.mode === 'stay') {
      this.setGoal('stay', null)
    }
  }

  isHostile(e) {
    if (!e || e === this.bot.entity || NEVER_TARGET.has(e.name)) return false
    return HOSTILES.has(e.name) || e.type === 'hostile'
  }

  updateTarget() {
    const bot = this.bot
    if (bot.health <= 6) {
      // Too hurt: stop fighting and run to the owner.
      if (this.target) this.nag('hurt', 'Ow ow ow! Help me!', 20_000)
      this.target = null
      return false
    }
    if (this.target && (!bot.entities[this.target.id] || !this.target.isValid || bot.entity.position.distanceTo(this.target.position) > 20)) {
      this.target = null
      this.goalKey = null
      this.desktop('play')
    }
    if (this.target) return true
    const owner = this.ownerEntity()
    let best = null
    let bestDist = Infinity
    for (const e of Object.values(bot.entities)) {
      if (!this.isHostile(e)) continue
      const dMe = bot.entity.position.distanceTo(e.position)
      const dOwner = owner ? owner.position.distanceTo(e.position) : Infinity
      const inRange = dMe <= 4.5 || (this.guarding && (dMe <= 12 || dOwner <= 10))
      if (inRange && dMe < bestDist) {
        best = e
        bestDist = dMe
      }
    }
    if (best) {
      this.target = best
      this.goalKey = null
      this.equipWeapon()
    }
    return Boolean(best)
  }

  fight() {
    const bot = this.bot
    const target = this.target
    const dist = bot.entity.position.distanceTo(target.position)
    this.setGoal(`fight:${target.id}`, new goals.GoalFollow(target, 2), true)
    if (dist < 3.4 && Date.now() - this.lastAttack > 650) {
      this.lastAttack = Date.now()
      bot.lookAt(target.position.offset(0, target.height * 0.8, 0), true).catch(() => {})
      bot.attack(target)
    }
  }

  async equipWeapon() {
    const weapon = bestItem(this.bot.inventory.items(), ['_sword', '_axe'])
    if (weapon && this.bot.heldItem?.name !== weapon.name) await this.bot.equip(weapon, 'hand').catch(() => {})
  }

  // ---------- eating ----------
  async eat(asked) {
    const bot = this.bot
    if (bot.food >= 20) {
      if (asked) this.say("I'm full already, hehe.")
      return
    }
    const foods = bot.registry.foodsByName || {}
    const options = bot.inventory.items().filter((i) => foods[i.name] && !BAD_FOOD.has(i.name))
    if (!options.length) {
      this.nag('food', `${this.owner}, I'm hungry... can you throw me some food?`, asked ? 0 : 180_000)
      return
    }
    options.sort((a, b) => (foods[b.name].foodPoints || 0) - (foods[a.name].foodPoints || 0))
    this.eating = true
    try {
      await bot.equip(options[0], 'hand')
      await bot.consume()
      this.desktop('feed')
      if (asked) this.say(`Nom nom, ${options[0].name.replace(/_/g, ' ')}!`)
    } catch (e) {
      this.log('eat failed:', e.message)
    } finally {
      this.eating = false
      this.equipWeapon()
    }
  }

  // ---------- commands ----------
  cancelJob() {
    this.job++
    this.busy = null
    this.goalKey = null
    try {
      this.bot.pathfinder.stop()
      this.bot.stopDigging()
    } catch {}
  }

  async run(decision, reply) {
    const { action } = decision
    if (reply) this.say(reply)
    switch (action) {
      case 'follow':
        this.cancelJob()
        this.mode = 'follow'
        if (!reply) this.say('Coming!')
        break
      case 'stay':
        this.cancelJob()
        this.mode = 'stay'
        if (!reply) this.say("Okay, I'll wait here.")
        break
      case 'guard':
        this.guarding = true
        if (!reply) this.say("I'll protect you! Claws out.")
        break
      case 'calm':
        this.guarding = false
        this.target = null
        this.goalKey = null
        if (!reply) this.say("Okay, I'll only fight if something attacks me.")
        break
      case 'eat':
        await this.eat(true)
        break
      case 'status':
        this.say(this.statusLine())
        break
      case 'help':
        HELP_TEXT.forEach((line) => this.say(line))
        break
      case 'gather':
        this.cancelJob()
        if (!reply) this.say(`On it! Getting ${decision.amount} ${decision.kind.replace(/_/g, ' ')}.`)
        this.gather(decision.kind, decision.amount)
        break
      case 'give':
        this.cancelJob()
        this.give(decision.kind)
        break
      default:
        break
    }
  }

  async onChat(user, message) {
    if (user === this.bot.username || user !== this.owner) return
    const text = addressedTo(this.bot.username, message)
    if (text === null) return
    this.log(`${user}: ${message}`)
    const quick = parseCommand(text)
    if (quick) return this.run(quick, null)

    const decision = await this.brain.think(user, text, this.situation())
    if (decision.error) {
      this.log('Gemini not used:', decision.error)
      const why = decision.error === 'no-key'
        ? 'Meow? (No AI key set, so I only know simple commands. Say "help".)'
        : 'Mrrp? My brain is tired right now. Try a simple command like "follow" or "get 8 wood".'
      this.say(why)
      return
    }
    this.desktop('chat')
    return this.run(decision, decision.reply)
  }

  statusLine() {
    const bot = this.bot
    const items = this.inventorySummary(4)
    const doing = this.busy ?? (this.mode === 'stay' ? 'waiting here' : 'following you')
    return `HP ${Math.round(bot.health)}/20, food ${bot.food}/20, ${doing}, guard ${this.guarding ? 'on' : 'off'}. Carrying: ${items || 'nothing'}`
  }

  inventorySummary(limit = 8) {
    const counts = {}
    for (const i of this.bot.inventory.items()) counts[i.name] = (counts[i.name] || 0) + i.count
    return Object.entries(counts)
      .sort((a, b) => b[1] - a[1])
      .slice(0, limit)
      .map(([n, c]) => `${c} ${n.replace(/_/g, ' ')}`)
      .join(', ')
  }

  situation() {
    const bot = this.bot
    const owner = this.ownerEntity()
    const hostiles = Object.values(bot.entities)
      .filter((e) => this.isHostile(e) && bot.entity.position.distanceTo(e.position) < 16)
      .map((e) => e.name)
    return {
      health: Math.round(bot.health),
      food: bot.food,
      doing: this.busy ?? this.mode,
      guarding: this.guarding,
      owner_distance: owner ? Math.round(bot.entity.position.distanceTo(owner.position)) : 'unknown',
      nearby_hostiles: [...new Set(hostiles)].slice(0, 6),
      inventory: this.inventorySummary(8),
      daytime: bot.time?.isDay ?? null,
    }
  }

  // ---------- jobs ----------
  async goto(goal, timeoutMs = 20_000) {
    let timer
    try {
      await Promise.race([
        this.bot.pathfinder.goto(goal),
        new Promise((_, reject) => (timer = setTimeout(() => reject(new Error('timeout')), timeoutMs))),
      ])
    } finally {
      clearTimeout(timer)
    }
  }

  async waitWhileFighting(job) {
    while (this.target && this.job === job) await sleep(300)
    this.goalKey = null
  }

  async gather(kind, amount) {
    const bot = this.bot
    const job = ++this.job
    const spec = kindSpec(kind)
    const ids = Object.values(bot.registry.blocksByName).filter((b) => spec.blocks(b.name)).map((b) => b.id)
    if (!ids.length) {
      this.say(`Hmm, I don't know what "${kind}" is.`)
      return
    }
    const label = kind.replace(/_/g, ' ')
    this.mode = 'gather'
    this.busy = `getting ${label}`
    const skipped = new Set()
    let dug = 0
    let failures = 0
    try {
      while (dug < amount && this.job === job) {
        await this.waitWhileFighting(job)
        if (this.job !== job) return
        if (bot.inventory.emptySlotCount() === 0) {
          this.say('My bag is full! Say "give me everything" to take my stuff.')
          break
        }
        const positions = bot.findBlocks({ matching: ids, maxDistance: 48, count: 40 })
          .filter((p) => !skipped.has(p.toString()))
          .sort((a, b) => a.distanceTo(bot.entity.position) - b.distanceTo(bot.entity.position))
        if (!positions.length) {
          this.say(dug ? `That's all the ${label} I can find nearby (got ${dug}).` : `I can't find any ${label} near here...`)
          break
        }
        const pos = positions[0]
        try {
          await this.goto(new goals.GoalLookAtBlock(pos, bot.world, { reach: 4 }))
          if (this.job !== job) return
          const block = bot.blockAt(pos)
          if (!block || !ids.includes(block.type)) {
            skipped.add(pos.toString())
            continue
          }
          const tool = bestItem(bot.inventory.items(), [`_${spec.tool}`])
          if (tool) await bot.equip(tool, 'hand')
          if (!block.canHarvest(bot.heldItem ? bot.heldItem.type : null)) {
            this.say(`I need a better ${spec.tool} to get ${label}. Can you give me one?`)
            break
          }
          await bot.dig(block)
          dug++
          failures = 0
          await this.collectDrops(pos, job)
        } catch (e) {
          if (this.target) continue // interrupted by a fight, not stuck
          skipped.add(pos.toString()) // unreachable, try another one
          if (++failures >= 6) {
            this.say(`I keep getting stuck trying to reach the ${label}. Lead me somewhere easier?`)
            break
          }
        }
      }
      if (this.job === job && dug >= amount) this.say(`Done! I got ${dug} ${label}. Say "give me ${kind}" to take it.`)
    } finally {
      if (this.job === job) {
        this.busy = null
        this.mode = 'follow'
        this.goalKey = null
        this.equipWeapon()
      }
    }
  }

  async collectDrops(pos, job) {
    await sleep(400)
    const drops = Object.values(this.bot.entities).filter((e) => e.name === 'item' && e.position.distanceTo(pos) < 6)
    for (const drop of drops) {
      if (this.job !== job || !this.bot.entities[drop.id]) continue
      try {
        await this.goto(new goals.GoalNear(drop.position.x, drop.position.y, drop.position.z, 0.6), 5000)
      } catch {}
    }
  }

  async give(kind) {
    const bot = this.bot
    const job = ++this.job
    this.busy = 'bringing you items'
    try {
      const owner = this.ownerEntity()
      if (!owner) {
        this.say("I can't see you, come closer!")
        return
      }
      if (bot.entity.position.distanceTo(owner.position) > 3) {
        await this.goto(new goals.GoalFollow(owner, 2), 15_000).catch(() => {})
      }
      if (this.job !== job) return
      const spec = kind === 'all' ? null : kindSpec(kind)
      const items = bot.inventory.items().filter((i) => (spec ? spec.items(i.name) : !KEEP_WHEN_GIVING.test(i.name)))
      if (!items.length) {
        this.say(kind === 'all' ? "I don't have anything to give you." : `I don't have any ${kind.replace(/_/g, ' ')}.`)
        return
      }
      await bot.lookAt(owner.position.offset(0, owner.height, 0), true)
      for (const item of items) {
        if (this.job !== job) return
        await bot.tossStack(item)
        await sleep(150)
      }
      this.say('Here you go!')
    } finally {
      if (this.job === job) {
        this.busy = null
        this.goalKey = null
      }
    }
  }
}
