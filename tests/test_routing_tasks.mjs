// Render the task catalog without a browser or a network dependency.
import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';

const read = path => fs.readFileSync(new URL('../docs/'+path, import.meta.url), 'utf8');
const {tasks} = JSON.parse(read('data/routing-tasks.json'));
for (const lang of ['zh', 'en']) {
  const context = vm.createContext({
    window: {}, document: {body:{dataset:{page:'challenges'}}},
    location: {search:'?lang='+lang}, URLSearchParams,
    icon: () => '', btn: () => '', copy: value => value,
    console: {warn: msg => assert.fail(msg)}
  });
  for (const js of ['config.js','assets/i18n/zh.js','assets/i18n/en.js',
                    'assets/js/i18n.js','assets/js/challenges.js']) {
    vm.runInContext(read(js), context);
  }
  const render = data => context.routingBank(data);
  const html = render(tasks);
  assert.equal(html.match(/class="panel rt-card"/g).length, tasks.length);
  for (const task of tasks) {
    assert.ok(html.includes(task[lang].title));
    assert.ok(html.includes(task.commit));
    assert.ok(html.includes('09_routing_tasks.py '+task.id));
  }
  const base = tasks[0];
  for (const key of ['pads','nets','parts','layers']) {
    for (const value of [null, undefined, String(base[key]), false, -1, NaN]) {
      const card = render([{...base, [key]:value}]);
      assert.equal(card.match(/<dd>—<\/dd>/g).length, 1);
      assert.ok(card.includes(base[lang].title));
    }
  }
  const broken = render([{...base, level:null, id:null, url:null, oracle:null,
                          fab_tier:null, license:null, ic_refs:null}]);
  assert.ok(broken.includes(base[lang].title));
  assert.match(broken, /L1 — · L2 —<br>\s*L3 — · L4 —/);
  assert.doesNotMatch(broken, /09_routing_tasks|economy|MIT|undefined|null/);
  assert.doesNotMatch(render(undefined), /rt-card/);
}
console.log('Both languages passed routing catalog checks, including 48 numeric field mutations.');
