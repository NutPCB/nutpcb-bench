// Render the task catalog cards and task detail pages without a browser or a network dependency.
import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';

const read = path => fs.readFileSync(new URL('../docs/'+path, import.meta.url), 'utf8');
const {tasks} = JSON.parse(read('data/routing-tasks.json'));
for (const lang of ['zh', 'en']) {
  const context = vm.createContext({
    window: {}, document: {body:{dataset:{page:'challenges'}}},
    location: {search:'?lang='+lang}, URLSearchParams,
    icon: () => '', btn: (k,href) => `<a href="${href}">${k}</a>`, copy: value => value,
    console: {warn: msg => assert.fail(msg)}
  });
  for (const js of ['config.js','assets/i18n/zh.js','assets/i18n/en.js',
                    'assets/js/i18n.js','assets/js/challenges.js','assets/js/task.js']) {
    vm.runInContext(read(js), context);
  }
  const extra = JSON.parse(read('data/routing-extension.json')).tasks;
  const shelf = context.extensionBank(extra);
  assert.equal(shelf.match(/data-extension=/g).length,12);
  for (const e of extra) {
    assert.ok(shelf.includes(e[lang].title));
    assert.ok(shelf.includes(e.commit));
    assert.ok(shelf.includes('scripts/16_extension.py '+e.id));
  }
  const incomplete = context.extensionBank([{id:'absent',pads:null}]);
  assert.ok(incomplete.includes('<dd>—</dd>'));
  assert.ok(!/PASS|FAIL|undefined/.test(incomplete));
  const render = data => context.routingBank(data);
  const renderDetail = (task, list) => context.renderTaskDetail(task, list);

  // Main task card list: 9 cards, detail links, lightbox triggers, bilingual titles, no inline provenance column.
  const html = render(tasks);
  assert.equal(html.match(/class="panel rt-card"/g).length, tasks.length);
  for (const task of tasks) {
    assert.ok(html.includes(task[lang].title));
    assert.ok(html.includes(`href="task.html?id=${task.id}"`));
    assert.ok(html.includes(`data-lightbox-src="assets/img/tasks/${task.id}.webp"`));
    assert.ok(!html.includes(task.commit), 'commit hash belongs in detail page provenance section, not main card');
  }
  assert.ok(!html.includes('rt-source'), 'provenance block must be moved off main card list');

  // Detail pages: all 9 reachable, full provenance (url, commit, license, author), command, online submit pending, lightbox.
  for (const task of tasks) {
    const dHtml = renderDetail(task, tasks);
    assert.ok(dHtml.includes(task[lang].title), `detail missing title for ${task.id}`);
    assert.ok(dHtml.includes(task.url), `detail missing repo url for ${task.id}`);
    assert.ok(dHtml.includes(task.commit), `detail missing commit for ${task.id}`);
    assert.ok(dHtml.includes(task.license), `detail missing license for ${task.id}`);
    assert.ok(dHtml.includes(task.author), `detail missing author for ${task.id}`);
    assert.ok(dHtml.includes('09_routing_tasks.py '+task.id), `detail missing fetch command for ${task.id}`);
    assert.ok(dHtml.includes(`data-lightbox-src="assets/img/tasks/${task.id}.webp"`), `detail missing zoom trigger for ${task.id}`);
    assert.ok(dHtml.includes('id="provenance"'), `detail missing provenance section for ${task.id}`);
    assert.ok(dHtml.includes(context.t('tdOnlinePending')), `detail missing online pending label for ${task.id}`);
  }
  // Missing / unknown task id fails closed gracefully.
  const missingHtml = renderDetail(null, tasks);
  assert.ok(missingHtml.includes(context.t('tdNotFound')));
  assert.ok(!missingHtml.includes('undefined') && !missingHtml.includes('null'));

  const {cards}=JSON.parse(read('data/task-cards.json'));
  assert.equal(Object.keys(cards).length,21);
  for(const task of [...tasks,...extra]){
    const card=cards[task.id];
    const item={...task,task_card:card};
    const views=tasks.includes(task)?[render([item]),renderDetail(item,[item])]:[context.extensionBank([item])];
    for(const view of views){
      assert.ok(view.includes('data-task-card="'+task.id+'"'));
      for(const key of ['check_focus','selection_reason','difficulty_basis']){
        assert.ok(view.includes(vm.runInContext('esc',context)(card[key][lang])),task.id+' '+key);
      }
      assert.ok(view.includes('<b>'+card.constraints.minima_mm.min_via_diameter_mm+'</b>'));
    }
    const bad=structuredClone(item);
    bad.task_card.constraints.minima_mm.min_track_mm=null;
    delete bad.task_card.difficulty_basis[lang];
    bad.task_card.check_focus[lang]='<img onerror=1>';
    const failed=context.taskCardBody(bad);
    assert.match(failed,/<b>—<\/b>/);
    assert.doesNotMatch(failed,/undefined|null|<img/);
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
  assert.doesNotMatch(broken, /L1|L2|L3|L4|oracle/);
  assert.doesNotMatch(broken, /09_routing_tasks|economy|MIT|undefined|null/);
  assert.doesNotMatch(render(undefined), /rt-card/);
}
console.log('Both languages passed routing card + detail page + provenance checks, including 48 numeric field mutations.');
