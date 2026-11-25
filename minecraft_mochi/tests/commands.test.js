import test from 'node:test'
import assert from 'node:assert/strict'
import { addressedTo, parseCommand, kindFromWord } from '../src/commands.js'
import { Brain, cleanDecision } from '../src/brain.js'
import { makeDesktopLink } from '../src/desktop_link.js'
import { bestItem, kindSpec } from '../src/mochi.js'

test('only reacts when Mochi is addressed', () => {
  assert.equal(addressedTo('Mochi', 'mochi, follow me'), 'follow me')
  assert.equal(addressedTo('Mochi', '@Mochi stay'), 'stay')
  assert.equal(addressedTo('Mochi', 'nice house'), null)
  assert.equal(addressedTo('Mochi', 'look at mochi go'), 'look at mochi go')
  assert.equal(addressedTo('Mochi', 'mochiko is my friend'), null)
})

test('simple commands need no AI', () => {
  assert.deepEqual(parseCommand('follow me'), { action: 'follow' })
  assert.deepEqual(parseCommand('Stay!'), { action: 'stay' })
  assert.deepEqual(parseCommand('guard'), { action: 'guard' })
  assert.deepEqual(parseCommand('stop fighting'), { action: 'calm' })
  assert.deepEqual(parseCommand('get 10 wood'), { action: 'gather', kind: 'wood', amount: 10 })
  assert.deepEqual(parseCommand('chop some logs'), { action: 'gather', kind: 'wood', amount: 8 })
  assert.deepEqual(parseCommand('mine iron ore'), { action: 'gather', kind: 'iron', amount: 8 })
  assert.deepEqual(parseCommand('get 500 stone'), { action: 'gather', kind: 'stone', amount: 64 })
  assert.deepEqual(parseCommand('give me wood'), { action: 'give', kind: 'wood' })
  assert.deepEqual(parseCommand('give me everything'), { action: 'give', kind: 'all' })
  assert.deepEqual(parseCommand('help'), { action: 'help' })
  assert.equal(parseCommand('can you help me find a village and also build a house?'), null)
  assert.equal(kindFromWord('trees'), 'wood')
  assert.equal(kindFromWord('oak_log'), 'oak_log')
  assert.equal(kindFromWord('banana'), null)
})

test('Gemini decisions are checked before use', () => {
  assert.deepEqual(cleanDecision({ reply: 'ok!', action: 'gather', kind: 'logs', amount: 999 }), { reply: 'ok!', action: 'gather', kind: 'wood', amount: 64 })
  assert.deepEqual(cleanDecision({ reply: 'hmm', action: 'gather', kind: 'unicorns' }), { reply: 'hmm', action: 'none' })
  assert.deepEqual(cleanDecision({ reply: 'x', action: 'explode_world' }), { reply: 'x', action: 'none' })
  assert.equal(cleanDecision({ action: 'follow' }).reply, 'Mrrp?')
  assert.deepEqual(cleanDecision({ reply: 'here', action: 'give', kind: 'everything' }), { reply: 'here', action: 'give', kind: 'all' })
})

function fakeClient(responses) {
  const calls = []
  return {
    calls,
    models: {
      async generateContent(req) {
        calls.push(req)
        const next = responses.shift()
        if (next instanceof Error) throw next
        return { text: JSON.stringify(next) }
      },
    },
  }
}

test('brain sends situation, remembers, and respects the hourly cap', async () => {
  let now = 1_000_000
  const client = fakeClient([
    { reply: 'Coming lah!', action: 'follow' },
    { reply: 'Okay!', action: 'stay' },
  ])
  const brain = new Brain({ apiKey: 'k', model: 'm', maxPerHour: 2, minGapMs: 1000, client, now: () => now })
  const a = await brain.think('Jin', 'walk with me pls', { health: 20 })
  assert.equal(a.action, 'follow')
  assert.match(client.calls[0].contents.at(-1).parts[0].text, /"health":20/)
  assert.equal(client.calls[0].config.responseMimeType, 'application/json')

  assert.deepEqual(await brain.think('Jin', 'again', {}), { error: 'too-fast' })
  now += 2000
  await brain.think('Jin', 'wait there', {})
  assert.equal(client.calls[1].contents.length, 3) // remembers the first exchange
  now += 2000
  assert.deepEqual(await brain.think('Jin', 'more', {}), { error: 'hourly-cap' })
  now += 3600_000
  assert.equal(brain.blockedReason(), null)
})

test('brain backs off after a quota error and works without a key', async () => {
  let now = 0
  const brain = new Brain({ apiKey: 'k', model: 'm', client: fakeClient([new Error('429 RESOURCE_EXHAUSTED')]), now: () => now })
  const r = await brain.think('Jin', 'hi', {})
  assert.match(r.error, /429/)
  now += 60_000
  assert.equal(brain.blockedReason(), 'cooling-down')
  now += 10 * 60_000
  assert.equal(brain.blockedReason(), null)
  assert.deepEqual(await new Brain({ apiKey: '', model: 'm' }).think('Jin', 'hi', {}), { error: 'no-key' })
})

test('desktop link is optional and never throws', async () => {
  assert.equal(await makeDesktopLink('')('feed'), false)
  const sent = []
  const tell = makeDesktopLink('http://127.0.0.1:8765/', async (url, opts) => (sent.push([url, opts.body]), { ok: true }))
  assert.equal(await tell('feed'), true)
  assert.equal(await tell('feed'), false) // throttled
  assert.deepEqual(sent, [['http://127.0.0.1:8765/api/action', '{"action":"feed"}']])
  const offline = makeDesktopLink('http://127.0.0.1:1', async () => { throw new Error('ECONNREFUSED') })
  assert.equal(await offline('play'), false)
})

test('picks the best tool and understands raw block names', () => {
  const items = [{ name: 'wooden_pickaxe' }, { name: 'iron_pickaxe' }, { name: 'stone_axe' }, { name: 'diamond_sword' }]
  assert.equal(bestItem(items, ['_pickaxe']).name, 'iron_pickaxe')
  assert.equal(bestItem(items, ['_sword', '_axe']).name, 'diamond_sword')
  assert.equal(bestItem(items, ['_shovel']), null)
  const spec = kindSpec('diamond_ore')
  assert.equal(spec.tool, 'pickaxe')
  assert.ok(spec.blocks('diamond_ore') && spec.items('diamond'))
  assert.equal(kindSpec('wood').tool, 'axe')
})
