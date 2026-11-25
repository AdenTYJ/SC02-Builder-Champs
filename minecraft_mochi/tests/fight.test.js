import test from 'node:test'
import assert from 'node:assert/strict'
import { EventEmitter } from 'node:events'
import { Mochi } from '../src/mochi.js'

const vec = (x, y, z) => ({ x, y, z, distanceTo: (o) => Math.hypot(x - o.x, y - o.y, z - o.z), offset: (a, b, c) => vec(x + a, y + b, z + c) })

function fakeBot() {
  const bot = new EventEmitter()
  Object.assign(bot, {
    username: 'Mochi', health: 20, food: 20, players: {}, registry: { foodsByName: { bread: { foodPoints: 5 } } },
    entity: { id: 1, position: vec(0, 64, 0) }, heldItem: null, attacks: [], goals: [], chats: [],
    inventory: { items: () => bot.items ?? [] },
    loadPlugin() { bot.pathfinder = { setGoal: (g) => bot.goals.push(g), stop() {} } },
    attack: (e) => bot.attacks.push(e.name),
    lookAt: async () => {}, equip: async (item) => { bot.heldItem = item }, consume: async () => { bot.food = 20 },
    chat: (m) => bot.chats.push(m), stopDigging() {},
  })
  return bot
}

test('attacks a nearby zombie, ignores endermen, stops when calm', async () => {
  const bot = fakeBot()
  const mochi = new Mochi(bot, { owner: 'Jin', brain: {}, log: () => {} })
  const zombie = { id: 7, name: 'zombie', type: 'hostile', isValid: true, height: 1.9, position: vec(2, 64, 0) }
  const enderman = { id: 8, name: 'enderman', type: 'hostile', isValid: true, height: 2.9, position: vec(1, 64, 0) }
  bot.entities = { 1: bot.entity, 7: zombie, 8: enderman }
  bot.items = [{ name: 'iron_sword' }]
  await mochi.tick()
  assert.equal(mochi.target, zombie)
  assert.deepEqual(bot.attacks, ['zombie'])
  zombie.isValid = false // zombie died
  delete bot.entities[7]
  await mochi.tick()
  assert.equal(mochi.target, null)

  await mochi.run({ action: 'calm' }, null)
  const far = { id: 9, name: 'skeleton', type: 'hostile', isValid: true, height: 2, position: vec(9, 64, 0) }
  bot.entities[9] = far
  await mochi.tick()
  assert.equal(mochi.target, null) // calm: only fights things right next to it
  far.position = vec(3, 64, 0)
  await mochi.tick()
  assert.equal(mochi.target, far) // still defends itself
})

test('eats when hungry and runs away when badly hurt', async () => {
  const bot = fakeBot()
  const mochi = new Mochi(bot, { owner: 'Jin', brain: {}, log: () => {} })
  bot.entities = { 1: bot.entity }
  bot.food = 10
  bot.items = [{ name: 'rotten_flesh' }, { name: 'bread' }]
  await mochi.tick()
  assert.equal(bot.heldItem.name, 'bread')
  assert.equal(bot.food, 20)

  bot.health = 5
  bot.entities[7] = { id: 7, name: 'zombie', type: 'hostile', isValid: true, height: 1.9, position: vec(1, 64, 0) }
  await mochi.tick()
  assert.equal(mochi.target, null) // too hurt to start a fight
})
