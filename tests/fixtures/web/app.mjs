import {readCatalog, search} from './catalog.mjs';

const el = id => document.getElementById(id);
const storageKey = 'paper-isle:stars';
let stalls;
let stars = new Set();

try {
  stars = new Set(JSON.parse(localStorage.getItem(storageKey) || '[]'));
} catch {
  warn('无法读取收藏，当前只显示本次标记。');
}

function warn(message) {
  el('warning').textContent = message;
  el('warning').hidden = false;
}

function toggle(id) {
  if (stars.has(id)) stars.delete(id);
  else stars.add(id);
  try {
    localStorage.setItem(storageKey, JSON.stringify([...stars]));
    el('warning').hidden = true;
  } catch {
    warn('暂时无法保存收藏，刷新前请记下摊号。');
  }
  render();
  document.getElementById(`star-${id}`)?.focus({preventScroll: true});
}

function card(stall) {
  const node = el('card').content.firstElementChild.cloneNode(true);
  node.querySelector('b').textContent = stall.id;
  node.querySelector('.area').textContent = stall.zone;
  node.querySelector('h2').textContent = stall.name;
  node.querySelector('small').textContent = stall.kind;
  node.querySelector('p').textContent = stall.note;
  const star = node.querySelector('.star');
  star.id = `star-${stall.id}`;
  star.setAttribute('aria-label', `收藏 ${stall.name}`);
  star.setAttribute('aria-pressed', stars.has(stall.id));
  star.addEventListener('click', () => toggle(stall.id));
  return node;
}

function render() {
  if (!stalls) return;
  const visible = search(stalls, el('query').value, el('zone').value);
  el('list').replaceChildren(...visible.map(card));
  el('empty').hidden = visible.length !== 0;
  el('count').textContent = `${visible.length} 个摊位`;
  el('total').textContent = `已收藏 ${stalls.filter(row => stars.has(row.id)).length}`;
}

async function load() {
  el('failure').hidden = true;
  el('count').textContent = '正在读取目录…';
  try {
    const response = await fetch('./stalls.json', {cache: 'no-store'});
    if (!response.ok) throw new Error('读取失败');
    stalls = readCatalog(await response.json());
  } catch {
    el('count').textContent = '目录不可用';
    el('failure').hidden = false;
    return;
  }
  el('zone').length = 1;
  for (const zone of new Set(stalls.map(stall => stall.zone))) {
    el('zone').add(new Option(zone, zone));
  }
  render();
}

el('query').addEventListener('input', render);
el('zone').addEventListener('change', render);
el('clear').addEventListener('click', () => {
  el('query').value = '';
  el('zone').value = '';
  render();
});
el('retry').addEventListener('click', load);
load();
