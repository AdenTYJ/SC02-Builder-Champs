const fs = require('fs');
const vm = require('vm');
const assert = require('assert');
const html = fs.readFileSync('pet_app/web/race/index.html', 'utf8');
const code = html.match(/<script>([\s\S]*?)<\/script>/)[1];
const nodes = new Map();
const node = id => {
  if (!nodes.has(id)) nodes.set(id, { hidden: false, textContent: '', attrs: {}, setAttribute(key, val) { this.attrs[key] = val; }, getContext() { return new Proxy({}, { get: (_, name) => name === 'measureText' ? () => ({ width: 0 }) : () => {} }); } });
  return nodes.get(id);
};
let callback, now = 0;
const events = {};
const context = {
  document: { getElementById: node, addEventListener(name, handler) { events[name] = handler; }, hidden: false },
  window: { addEventListener(name, handler) { events[name] = handler; } },
  location: { origin: 'http://localhost' },
  Image: class {},
  fetch: () => Promise.reject(new Error('offline')),
  requestAnimationFrame(fn) { callback = fn; return 1; },
  cancelAnimationFrame() { callback = null; },
};
context.window.parent = context.window;
vm.runInNewContext(code, context);
for (const mode of ['easy', 'hard']) {
  if (mode === 'hard') node('hard').onclick();
  node('start').onclick();
  let frames = 0;
  while (callback && frames++ < 2000) { const fn = callback; callback = null; now += 16; fn(now); }
  assert(frames < 2000, `${mode} race never ended`);
  assert(node('overlay').hidden === false, `${mode} result not visible`);
  assert(node('result-title').textContent.includes('win'), `${mode} winner missing`);
  assert(node('result-score').textContent.includes('points'), `${mode} points missing`);
  assert(/Food [2-9]/.test(node('player-stats').textContent), `${mode} food not collected`);
  assert(/Energy pickups [2-9]/.test(node('player-stats').textContent), `${mode} energy not collected`);
  console.log(mode, node('result-title').textContent, node('result-score').textContent);
}
node('easy').onclick();
node('start').onclick();
const obstacles = [[340, 'Space'], [700, 'ArrowDown'], [1110, 'Space'], [1510, 'ArrowDown']];
const pressed = new Set();
let frames = 0;
while (callback && frames++ < 2000) {
  const distance = Number(node('player-stats').textContent.match(/Distance (\d+)/)[1]);
  for (let i = 0; i < obstacles.length; i++) {
    if (!pressed.has(i) && obstacles[i][0] - distance < 65 && obstacles[i][0] > distance) {
      events.keydown({ code: obstacles[i][1], repeat: false, preventDefault() {} });
      pressed.add(i);
    }
  }
  const fn = callback; callback = null; now += 16; fn(now);
}
assert(frames < 2000, 'perfect run never ended');
assert(node('result-title').textContent.includes('You win'), 'perfect player should be able to win');
console.log('perfect easy', node('result-title').textContent, node('result-score').textContent);
