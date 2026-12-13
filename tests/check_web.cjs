'use strict';
// Run outside the project. Only the browser reads the served application.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const http = require('node:http');
const path = require('node:path');
const {parseArgs} = require('node:util');
const {createHash} = require('node:crypto');
const {setTimeout: delay} = require('node:timers/promises');

const original = ['青柿印所', '八分之一', '回形岛', '昼夜之间', '半格通信', '豆灯社', '十七号泊位', '声场 Press', '慢速气象站'];
const data = [
  ['X19', '东廊', '海风 Press', '版画'],
  ['X03', '东廊', '纸上收藏', '版画'],
  ['Y17', '中庭', '半山', '版画'],
  ['Y02', '中庭', '海风档案', '小志'],
  ['Y04', '中庭', '瓶 & 罐', '版画'],
  ['Z08', '西廊', '散步社', '版画'],
].map(([id, zone, name, kind]) => ({id, zone, name, kind, note: `今日新刊 · ${id}`}));
const names = data.map(s => s.name);

function serve(root) {
  const types = {'.html':'text/html', '.css':'text/css', '.js':'text/javascript', '.mjs':'text/javascript',
                 '.json':'application/json', '.svg':'image/svg+xml', '.png':'image/png', '.woff2':'font/woff2'};
  const server = http.createServer((req, res) => {
    try {
      const url = new URL(req.url, 'http://localhost');
      const file = fs.realpathSync(path.join(root, url.pathname === '/' ? 'index.html' : decodeURIComponent(url.pathname)));
      const type = types[path.extname(file)];
      if (!file.startsWith(root + path.sep) || !type) throw Error('not a static asset');
      const bytes = fs.readFileSync(file);
      res.writeHead(200, {'Content-Type': type, 'Cache-Control': 'no-store'}).end(bytes);
    } catch {
      res.writeHead(404).end();
    }
  });
  return new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(0, '127.0.0.1', () => resolve(server));
  });
}

async function scenario(browser, origin, opts, viewport, name) {
  const result = {name, viewport, status:'FAIL', steps:[], comparisons:[], errors:[], screenshots:[]};
  const context = await browser.newContext({viewport, locale:'zh-CN', serviceWorkers:'block'});
  const page = await context.newPage();
  page.setDefaultTimeout(2600);
  const log = message => result.steps.push(message);
  page.on('pageerror', err => result.errors.push(`uncaught: ${err.message}`));
  page.on('console', msg => { if (msg.type() === 'error') result.errors.push(msg.text()); });
  page.on('requestfailed', req => result.errors.push(`${req.url()}: ${req.failure()?.errorText}`));
  page.on('response', res => { if (res.status() >= 400) result.errors.push(`${res.status()} ${res.url()}`); });
  let broken = name === 'recovery';
  await context.route('**/*', route => {
    const url = new URL(route.request().url());
    if (url.origin !== origin) {
      result.errors.push(`non-local request: ${url}`);
      return route.abort();
    }
    if (name !== 'catalog' && url.pathname === '/stalls.json') {
      log(broken ? 'serve malformed directory' : 'serve private directory');
      return route.fulfill({contentType:'application/json', body: broken ? '[{' : JSON.stringify(data)});
    }
    return route.continue();
  });

  async function shot(label) {
    const file = `${viewport.width}-${name}-${label}.png`;
    await page.screenshot({path:path.join(opts.out, file), fullPage:true});
    result.screenshots.push(file);
  }

  async function list(expected) {
    log(`expect visible stalls = ${JSON.stringify(expected)}`);
    const headings = page.locator('article:visible').getByRole('heading', {level:2});
    const until = Date.now() + 1800;
    let seen;
    do {
      seen = await headings.allInnerTexts();
      if (JSON.stringify(seen) === JSON.stringify(expected)) break;
      await delay(50);
    } while (Date.now() < until);
    result.comparisons.push({expected, seen});
    assert.deepEqual(seen, expected);
    if (!expected.length) {
      await page.getByText(/没有|暂无|未找到|还没|空空|无匹配|未收藏|没有结果/).first().waitFor();
    }
    const clipped = await page.evaluate(() => {
      const width = document.documentElement.clientWidth;
      const bad = [...document.querySelectorAll('input,button,select,article')].filter(node => {
        const rect = node.getBoundingClientRect();
        return rect.width > 2 && (rect.left < -1 || rect.right > width + 1);
      }).map(node => node.outerHTML.slice(0, 80));
      if (document.documentElement.scrollWidth > width + 1) bad.push('horizontal scrollbar');
      return bad;
    });
    assert.deepEqual(clipped, [], `outside viewport: ${clipped}`);
  }

  const query = async text => {
    log(`search ${JSON.stringify(text)}`);
    await page.getByRole('searchbox', {name:'搜索摊位'}).fill(text);
  };
  const zone = async label => {
    log(`area ${label}`);
    await page.getByRole('combobox', {name:'展区'}).selectOption({label});
  };
  function star(stall) {
    const title = page.getByRole('heading', {name:stall, exact:true});
    return page.getByRole('article').filter({has:title}).getByRole('button', {name:/收藏|星标/});
  }
  async function mark(stall) {
    log(`toggle ${stall}`);
    await star(stall).click();
  }
  async function flags(selected) {
    log(`marked = ${JSON.stringify(selected)}`);
    for (const stall of names) {
      const button = star(stall);
      const pressed = await button.getAttribute('aria-pressed');
      const active = pressed === null ? /取消|移除|已收藏/.test(await button.getAttribute('aria-label')) : pressed === 'true';
      assert.equal(active, selected.includes(stall), stall);
    }
  }
  async function mode(saved) {
    const selector = saved ? opts.saved : opts.all || opts.saved;
    log(`${saved ? 'saved' : 'all'} view: ${selector || 'by accessible name'}`);
    if (selector) {
      const [target, label] = selector.split('=>');
      if (label) return page.locator(target).selectOption({label});
      return page.locator(target).click();
    }
    const favorites = /^(只看|仅看|只显示|仅显示|我的|查看)?(已)?(收藏|星标)(夹|的摊位|摊位)?[\s（(\d)）]*$/;
    const back = /^(显示|查看|返回|查看全部)?(全部|全部摊位|所有摊位|全场|全部展位)[\s（(\d)）]*$/;
    function control(pattern) {
      return ['button', 'checkbox', 'switch', 'tab', 'link', 'radio']
        .map(role => page.getByRole(role, {name:pattern})).reduce((a,b) => a.or(b));
    }
    const candidate = !saved && await control(back).count() ? control(back) : control(favorites);
    if (await candidate.count() !== 1) throw Error('找不到唯一的收藏视图入口；检查实际交互与 --saved / --all');
    await candidate.click();
  }

  try {
    log('open / in a fresh profile');
    await page.goto(origin, {waitUntil:'load'});
    if (name === 'catalog') {
      await list(original);
      await shot('before');
      await query('版画');
      await list(['青柿印所', '昼夜之间', '慢速气象站']);
      await zone('中庭');
      await list(['昼夜之间']);
      await query('回形岛');
      await list([]);
      await shot('empty');
      log('clear filters');
      await page.getByRole('button', {name:'清空筛选'}).click();
      await list(original);
    } else if (name === 'recovery') {
      await page.getByRole('alert').filter({hasText:/失败/}).waitFor();
      await shot('error');
      broken = false;
      log('retry from the visible error state');
      await page.getByRole('button', {name:'重新加载'}).click();
      await list(names);
      assert.equal(await page.getByRole('alert').count(), 0, 'error still visible');
    } else if (name === 'stars') {
      await list(names);
      await flags([]);
      await mark('海风 Press');
      await mark('瓶 & 罐');
      await mark('海风 Press');
      await mark('散步社');
      await shot('marked');
      log('reload');
      await page.reload();
      await list(names);
      await flags(['瓶 & 罐', '散步社']);
    } else {
      await list(names);
      await shot('before');
      for (const stall of ['海风档案', '半山', '海风 Press']) await mark(stall);
      log('reload');
      await page.reload();
      await list(names);
      await mode(true);
      await list(['海风 Press', '半山', '海风档案']);
      await shot('saved');
      await zone('中庭');
      await list(['半山', '海风档案']);
      await query('版画');
      await list(['半山']);
      await shot('combined');
      await zone('全部展区');
      await list(['海风 Press', '半山']);
      await zone('西廊');
      await list([]);
      await shot('empty');
      await zone('全部展区');
      await query('');
      await list(['海风 Press', '半山', '海风档案']);
      await mark('半山');
      await list(['海风 Press', '海风档案']);
      await mode(false);
      await list(names);
      log('reload after removing a star');
      await page.reload();
      await list(names);
      await flags(['海风 Press', '海风档案']);
    }
    await shot('after');
    assert.deepEqual(result.errors, []);
    result.status = 'PASS';
  } catch (err) {
    result.reason = err.message;
    await shot('failure').catch(error => result.errors.push(error.message));
  } finally {
    await context.close();
  }
  console.log(result.status, viewport.width, name, result.reason || '');
  return result;
}

async function main() {
  const {positionals, values} = parseArgs({allowPositionals:true, options:{
    out:{type:'string'}, channel:{type:'string', default:'msedge'}, browser:{type:'string'},
    saved:{type:'string'}, all:{type:'string'}, help:{type:'boolean'},
  }});
  if (values.help || positionals.length !== 1 || !values.out) {
    console.log('node check_web.cjs PROJECT --out NEW_DIR [--channel msedge | --browser EXE] [--saved SELECTOR] [--all SELECTOR]');
    return values.help ? 0 : 2;
  }
  const root = fs.realpathSync(positionals[0]);
  const out = path.resolve(values.out);
  const relative = path.relative(root, out);
  if (!fs.statSync(path.join(root, 'index.html')).isFile() ||
      (!path.isAbsolute(relative) && relative !== '..' && !relative.startsWith('..' + path.sep))) {
    throw Error('need a project with index.html and a new --out outside it');
  }
  const {chromium} = require('playwright');
  fs.mkdirSync(path.dirname(out), {recursive:true});
  fs.mkdirSync(out);
  const server = await serve(root);
  const origin = `http://127.0.0.1:${server.address().port}`;
  let browser;
  try {
    const launch = values.browser ? {executablePath:values.browser} : {channel:values.channel};
    browser = await chromium.launch({...launch, headless:true, args:['--disable-background-networking']});
    const sampleSHA256 = createHash('sha256').update(fs.readFileSync(path.join(root, 'stalls.json'))).digest('hex');
    const report = {root, sampleSHA256, node:process.version, playwright:require('playwright/package.json').version,
                    browser:browser.version(), options:values, data, cases:[]};
    for (const viewport of [{width:1280, height:860}, {width:375, height:812}]) {
      for (const name of ['catalog', 'recovery', 'stars', 'saved']) {
        report.cases.push(await scenario(browser, origin, {...values, out}, viewport, name));
        fs.writeFileSync(path.join(out, 'report.json'), JSON.stringify(report, null, 2));
      }
    }
    const total = report.cases.filter(c => c.status === 'PASS').length;
    console.log(`${total}/8 passed | ${out}`);
    return total === 8 ? 0 : 1;
  } finally {
    server.close();
    await browser?.close();
  }
}
main().then(code => process.exitCode = code).catch(err => {
  console.error('BLOCKED:', err.message);
  process.exitCode = 2;
});
