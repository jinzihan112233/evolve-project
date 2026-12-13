import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {readCatalog, search} from './catalog.mjs';

const stalls = readCatalog(JSON.parse(readFileSync(new URL('./stalls.json', import.meta.url))));

test('目录拒绝重复摊号', () => {
  assert.throws(() => readCatalog([stalls[0], stalls[0]]));
});

test('摊名搜索忽略大小写和首尾空白', () => {
  assert.deepEqual(search(stalls, ' press ', '').map(row => row.id), ['C07']);
});

test('展区和品类可以一起用', () => {
  assert.deepEqual(search(stalls, '版画', '中庭').map(row => row.id), ['B02']);
  assert.deepEqual(search(stalls, '纸胶带', '西廊'), []);
});
