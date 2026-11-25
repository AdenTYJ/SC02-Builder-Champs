// Optional: tell the desktop Mochi app what happened in Minecraft, so its
// stats change too (eating -> feed, fighting -> play, chatting -> chat).
// Only talks to the desktop app's local web page. Turned off when
// MOCHI_DESKTOP_URL is empty, and silently ignored if the app isn't running.

export function makeDesktopLink(url, fetchImpl = globalThis.fetch) {
  const base = (url || '').replace(/\/$/, '')
  let lastSent = {}
  return async function tell(action) {
    if (!base) return false
    const now = Date.now()
    if (now - (lastSent[action] || 0) < 60_000) return false // at most once a minute each
    lastSent[action] = now
    try {
      const res = await fetchImpl(`${base}/api/action`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action }),
        signal: AbortSignal.timeout(2000),
      })
      return res.ok
    } catch {
      return false // desktop app not running, that's fine
    }
  }
}
