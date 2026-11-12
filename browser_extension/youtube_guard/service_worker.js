const SERVER = "http://127.0.0.1:8765";
const handledTabs = new Set();

function isYoutube(url = "") {
  try {
    const host = new URL(url).hostname.toLowerCase().replace(/^www\./, "");
    return host === "youtube.com" || host.endsWith(".youtube.com") || host === "youtu.be";
  } catch {
    return false;
  }
}

async function handleTab(tab) {
  if (!tab?.id || !isYoutube(tab.url) || handledTabs.has(tab.id)) return;
  handledTabs.add(tab.id);
  try {
    const stateResponse = await fetch(`${SERVER}/api/state`);
    if (!stateResponse.ok) {
      handledTabs.delete(tab.id);
      return;
    }
    const state = await stateResponse.json();
    if (state.settings?.behaviour !== "sit") {
      handledTabs.delete(tab.id);
      return;
    }

    const win = await chrome.windows.get(tab.windowId);
    const response = await fetch(`${SERVER}/api/youtube-detected`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        url: tab.url,
        title: tab.title || "YouTube",
        left: win.left || 0,
        top: win.top || 0,
        width: win.width || 0
      })
    });
    if (!response.ok) {
      handledTabs.delete(tab.id);
      return;
    }
    const event = await response.json();
    const deadline = Date.now() + 30000;
    let ready = false;
    while (Date.now() < deadline) {
      const statusResponse = await fetch(`${SERVER}/api/state`);
      if (!statusResponse.ok) break;
      const state = await statusResponse.json();
      if (state.youtube_event?.id !== event.id) break;
      if (state.youtube_event.close_ready) {
        ready = true;
        break;
      }
      await new Promise((resolve) => setTimeout(resolve, 250));
    }
    if (!ready) {
      handledTabs.delete(tab.id);
      return;
    }
    try {
      const current = await chrome.tabs.get(tab.id);
      if (isYoutube(current.url)) await chrome.tabs.remove(tab.id);
    } catch { /* The user may already have closed the tab. */ }
    try {
      await fetch(`${SERVER}/api/youtube-closed`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id: event.id })
      });
    } catch { /* The local app may have closed while the tab was being handled. */ }
  } catch {
    handledTabs.delete(tab.id);
    // Retry on the next browser tab event if the local app is unavailable.
  }
}

chrome.tabs.onCreated.addListener((tab) => handleTab(tab));
chrome.tabs.onUpdated.addListener((_id, change, tab) => {
  if (change.url || change.status === "complete") handleTab(tab);
});
chrome.tabs.onActivated.addListener(async ({ tabId }) => {
  try { handleTab(await chrome.tabs.get(tabId)); } catch { /* tab closed */ }
});
chrome.runtime.onInstalled.addListener(() => chrome.tabs.query({}, (tabs) => tabs.forEach(handleTab)));
chrome.runtime.onStartup.addListener(() => chrome.tabs.query({}, (tabs) => tabs.forEach(handleTab)));
chrome.tabs.query({}, (tabs) => tabs.forEach(handleTab));
chrome.tabs.onRemoved.addListener((tabId) => handledTabs.delete(tabId));
chrome.tabs.onUpdated.addListener((tabId, change) => {
  if (change.url && !isYoutube(change.url)) handledTabs.delete(tabId);
});
