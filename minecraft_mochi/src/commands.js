// Turns chat like "mochi get 10 wood" into an action, with no AI needed.
// Anything this can't understand is passed to Gemini instead.

export const ACTIONS = ['follow', 'stay', 'gather', 'guard', 'calm', 'eat', 'give', 'status', 'help', 'none']

// Things Mochi knows how to gather. Plain block names (e.g. "oak_log") also work.
export const KINDS = {
  wood: { blocks: (n) => n.endsWith('_log') && !n.startsWith('stripped_'), items: (n) => n.endsWith('_log'), tool: 'axe' },
  stone: { blocks: (n) => ['stone', 'cobblestone', 'deepslate', 'cobbled_deepslate'].includes(n), items: (n) => ['cobblestone', 'cobbled_deepslate'].includes(n), tool: 'pickaxe' },
  coal: { blocks: (n) => n === 'coal_ore' || n === 'deepslate_coal_ore', items: (n) => n === 'coal', tool: 'pickaxe' },
  iron: { blocks: (n) => n === 'iron_ore' || n === 'deepslate_iron_ore', items: (n) => n === 'raw_iron', tool: 'pickaxe' },
  copper: { blocks: (n) => n === 'copper_ore' || n === 'deepslate_copper_ore', items: (n) => n === 'raw_copper', tool: 'pickaxe' },
  dirt: { blocks: (n) => n === 'dirt' || n === 'grass_block', items: (n) => n === 'dirt', tool: 'shovel' },
  sand: { blocks: (n) => n === 'sand', items: (n) => n === 'sand', tool: 'shovel' },
  gravel: { blocks: (n) => n === 'gravel', items: (n) => n === 'gravel' || n === 'flint', tool: 'shovel' },
}

const SYNONYMS = {
  wood: ['wood', 'woods', 'log', 'logs', 'tree', 'trees', 'timber'],
  stone: ['stone', 'stones', 'cobble', 'cobblestone', 'rock', 'rocks'],
  coal: ['coal', 'coals'],
  iron: ['iron', 'irons', 'iron ore'],
  copper: ['copper'],
  dirt: ['dirt', 'soil'],
  sand: ['sand'],
  gravel: ['gravel', 'flint'],
}

export function kindFromWord(word) {
  if (!word) return null
  const w = word.toLowerCase().trim()
  for (const [kind, words] of Object.entries(SYNONYMS)) if (words.includes(w)) return kind
  if (/^[a-z_]+$/.test(w) && w.includes('_')) return w // exact block name like oak_log
  return null
}

const NUMBER_WORDS = { a: 1, an: 1, one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10, some: 8, few: 4, lots: 32, stack: 64 }

/** Strip "mochi," / "@mochi" etc. Returns the rest, or null if not talking to Mochi. */
export function addressedTo(name, message) {
  const text = message.trim()
  const re = new RegExp(`^@?${name}\\b[\\s,:!.-]*`, 'i')
  if (re.test(text)) return text.replace(re, '').trim()
  if (new RegExp(`\\b${name}\\b`, 'i').test(text)) return text // mentioned somewhere
  return null
}

/**
 * Parse a simple command. Returns {action, kind?, amount?} or null when it
 * needs the AI to understand it.
 */
export function parseCommand(text) {
  const t = text.toLowerCase().replace(/[!?.]+$/g, '').trim()
  if (!t) return { action: 'status' }
  if (/^(help|commands|what can you do)$/.test(t)) return { action: 'help' }
  if (/^(follow( me)?|come( here| with me)?|let'?s go|heel)$/.test(t)) return { action: 'follow' }
  if (/^(stay|stop|wait|sit|stay here|wait here|halt|cancel)$/.test(t)) return { action: 'stay' }
  if (/^(guard( me)?|fight|protect( me)?|attack|defend( me)?|fight mode)( on)?$/.test(t)) return { action: 'guard' }
  if (/^(calm|peace|don'?t fight|stop fighting|guard off|fight off|no fighting)$/.test(t)) return { action: 'calm' }
  if (/^(eat|eat something|are you hungry)$/.test(t)) return { action: 'eat' }
  if (/^(status|stats|how are you|inventory|inv|hp|health)$/.test(t)) return { action: 'status' }

  let m = t.match(/^(?:get|gather|collect|mine|chop|dig|bring me|fetch)\s+(?:me\s+)?(\d+|[a-z]+)?\s*(?:of\s+)?([a-z_ ]+?)$/)
  if (m) {
    let [, count, what] = m
    let amount = Number(count) || NUMBER_WORDS[count]
    if (!amount && count) what = `${count} ${what}` // "get iron ore"
    const kind = kindFromWord(what) ?? kindFromWord(what.split(' ').pop())
    if (kind) return { action: 'gather', kind, amount: clampAmount(amount || 8) }
  }
  m = t.match(/^give(?:\s+me)?\s+(?:(\d+|all|everything|your)\s+)?(?:the\s+)?([a-z_ ]+)$/)
  if (m) {
    const what = m[2].trim()
    if (['everything', 'stuff', 'items', 'all'].includes(what)) return { action: 'give', kind: 'all' }
    const kind = kindFromWord(what)
    if (kind) return { action: 'give', kind }
  }
  if (/^give( me)?( (it|them|everything|all|your stuff))?$/.test(t)) return { action: 'give', kind: 'all' }
  return null
}

export function clampAmount(n) {
  const v = Math.round(Number(n) || 8)
  return Math.max(1, Math.min(64, v))
}

export const HELP_TEXT = [
  'I understand: follow, stay, guard / calm, get <amount> <wood|stone|coal|iron|copper|dirt|sand|gravel>,',
  'give me <thing|everything>, eat, status. Or just talk to me normally!',
]
