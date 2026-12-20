#!/usr/bin/env node
/**
 * Automated missing-field fail-closed, rounding, Wilson CI, and copy hygiene test suite
 * for docs/assets/js/data.js and docs/assets/js/count-up.js.
 *
 * Run from repo root:
 *   node tests/test_docs_fail_closed.mjs
 */
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';

const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname), '..');
const DATA_JS = fs.readFileSync(path.join(ROOT, 'docs/assets/js/data.js'), 'utf8');
const COUNT_UP_JS = fs.readFileSync(path.join(ROOT, 'docs/assets/js/count-up.js'), 'utf8');
const RAW_DATA = JSON.parse(fs.readFileSync(path.join(ROOT, 'docs/data.json'), 'utf8'));
const RAW_BOARDS = JSON.parse(fs.readFileSync(path.join(ROOT, 'docs/data/boards.json'), 'utf8'));

function loadRuntime() {
  const ctx = {
    window: {},
    document: { body: { dataset: { page: 'leaderboard' } } },
    matchMedia: () => ({ matches: true }),
    t: k => k,
    chip: k => `[${k}]`,
    $$: () => [],
  };
  vm.createContext(ctx);
  vm.runInContext(COUNT_UP_JS, ctx);
  vm.runInContext(DATA_JS, ctx);
  return ctx;
}

const clone = x => JSON.parse(JSON.stringify(x));
const runtime = loadRuntime();

function build(rawObj, boardsObj = RAW_BOARDS) {
  const site = runtime.adaptFromDataJson(rawObj);
  if (boardsObj) runtime.enrichLeaderboardFromBoards(site, boardsObj);
  return site;
}

const base = build(clone(RAW_DATA), clone(RAW_BOARDS));
const findRow = (site, track, id) => site.leaderboard.tracks[track].rows.find(r => r.solver_id === id);
const findEfdp = (site, track, id) => site.efdp.per_solver.find(r => r.track === track && r.solver_id === id);

let passed = 0;
function test(name, fn) {
  fn();
  passed++;
  console.log(`[PASS] ${name}`);
}

// 1. Baseline integrity & single-pass unified rounding verification
test('Baseline intact numbers and single-pass unified rounding', () => {
  const frD2 = findRow(base, 'canonical', 'freerouting');
  const kctD2 = findRow(base, 'canonical', 'kct_negotiated');
  assert.equal(frD2.unconnected_zero.value, 7);
  assert.equal(frD2.drc_clean.value, 2);
  assert.equal(runtime.metric(frD2.mean_route_time_s, 'dash'), '<span class="num">4.07 s</span>');
  assert.equal(kctD2.unconnected_zero.value, 1);
  assert.equal(kctD2.drc_clean.value, 0);
  assert.equal(runtime.metric(kctD2.mean_route_time_s, 'dash'), '<span class="num">21.80 s</span>');

  const d4b = findRow(base, 'counterfactual', 'pcbroute');
  assert.equal(d4b.unconnected_zero.value, 3);
  assert.equal(d4b.raw_drc.value, 3);
  assert.equal(d4b.hard_gates.value, 3);
  assert.equal(d4b.joint_count.value, 1);
  assert.equal(runtime.metric(d4b.mean_route_time_s, 'dash'), '<span class="num">29.72 s</span>');
  assert.equal(Number(d4b.time_split.routed_mean_s).toFixed(2), '8.31');
  assert.equal(d4b.time_split.all_n, 5);
  assert.equal(d4b.time_split.fail_n, 2);
  assert.equal(d4b.time_split.routed_n, 3);
  assert.equal(Number(d4b.mean_len_mm.value).toFixed(1), '205.4');
  assert.equal(d4b.mean_vias.value, 0);
  assert.equal(runtime.metric(base.meta.api_cost_offpeak_usd), '<span class="num">$0.031</span>');

  const frD4 = findRow(base, 'counterfactual', 'freerouting');
  assert.equal(frD4.unconnected_zero.value, 5);
  assert.equal(Number(frD4.mean_len_mm.value).toFixed(1), '118.5');
  assert.equal(frD4.mean_vias.value, 4);
  assert.equal(runtime.metric(frD4.mean_cost_usd, 'dash'), '<span class="num">$13.71</span>');

  const kctClean = findRow(base, 'clean', 'kct_negotiated');
  assert.equal(kctClean.unconnected_zero.value, null);
  assert.equal(runtime.metric(kctClean.unconnected_zero, 'ratio'), '<span class="num">—</span>');
  assert.equal(kctClean.raw_drc.value, 0);
  assert.equal(kctClean.hard_gates.value, 0);
  assert.equal(kctClean.joint_count.value, 0);

  // Wilson 95% CIs
  assert.equal(findEfdp(base, 'D2', 'freerouting').wilson, null);
  assert.deepEqual({ ...findEfdp(base, 'D4', 'physics_oracle').wilson }, { lo: 0, hi: 43.4 });
  assert.deepEqual({ ...findEfdp(base, 'D4', 'freerouting').wilson }, { lo: 23.1, hi: 88.2 });
  assert.deepEqual({ ...findEfdp(base, 'D4', 'naive_unadapted').wilson }, { lo: 37.6, hi: 96.4 });
  const wD4b = { ...findEfdp(base, 'D4b', 'pcbroute').wilson };
  assert.deepEqual(wD4b, { lo: 20.8, hi: 93.9 });
  assert.equal(Math.round((wD4b.hi - wD4b.lo) * 10) / 10, 73.1);
});

// 2. P1 Original Counterexample 1: deleting/nulling/wrong-typing CF1 openpcb_evaluated
test('P1 Counterexample 1: missing/invalid CF1.openpcb_evaluated fails closed (not 2/5)', () => {
  for (const mode of ['delete', 'null', 'string']) {
    const raw = clone(RAW_DATA);
    const cf1 = raw.llm_agent_pilot.scenarios[1];
    if (mode === 'delete') delete cf1.openpcb_evaluated;
    else if (mode === 'null') cf1.openpcb_evaluated = null;
    else cf1.openpcb_evaluated = 'true';

    const s = build(raw);
    const row = findRow(s, 'counterfactual', 'pcbroute');
    assert.equal(row.unconnected_zero.value, null, `mode=${mode} must yield null, not 2`);
    assert.equal(runtime.metric(row.unconnected_zero, 'ratio'), '<span class="num">—</span>');
    // Unrelated metrics stay unchanged
    assert.equal(row.raw_drc.value, 3);
    assert.equal(row.hard_gates.value, 3);
    assert.equal(row.joint_count.value, 1);
    assert.equal(row.time_split.routed_n, 3);
    assert.equal(Number(row.time_split.routed_mean_s).toFixed(2), '8.31');
    assert.equal(runtime.metric(row.mean_route_time_s, 'dash'), '<span class="num">29.72 s</span>');
    assert.equal(Number(row.mean_len_mm.value).toFixed(1), '205.4');
    assert.equal(row.mean_vias.value, 0);
  }
});

// 3. P1 Original Counterexample 2: deleting/nulling/wrong-typing CF1 status
test('P1 Counterexample 2: missing/invalid CF1.status fails closed (not 2 routed / 7.2 s)', () => {
  for (const mode of ['delete', 'null', 'empty', 'number']) {
    const raw = clone(RAW_DATA);
    const cf1 = raw.llm_agent_pilot.scenarios[1];
    if (mode === 'delete') delete cf1.status;
    else if (mode === 'null') cf1.status = null;
    else if (mode === 'empty') cf1.status = '';
    else cf1.status = 123;

    const s = build(raw);
    const row = findRow(s, 'counterfactual', 'pcbroute');
    assert.equal(row.time_split.routed_n, null, `mode=${mode}: routed_n must be null, not 2`);
    assert.equal(row.time_split.fail_n, null, `mode=${mode}: fail_n must be null`);
    assert.equal(row.time_split.routed_mean_s, null, `mode=${mode}: routed_mean_s must be null, not 7.2`);
    assert.equal(row.mean_len_mm.value, null, `mode=${mode}: mean_len_mm must be null`);
    assert.equal(row.mean_vias.value, null, `mode=${mode}: mean_vias must be null`);
    // Unrelated metrics stay unchanged
    assert.equal(runtime.metric(row.mean_route_time_s, 'dash'), '<span class="num">29.72 s</span>');
    assert.equal(row.unconnected_zero.value, 3);
    assert.equal(row.joint_count.value, 1);
    assert.equal(row.raw_drc.value, 3);
    assert.equal(row.hard_gates.value, 3);
  }
});

// 4. D4b per-scenario numeric/boolean fields
test('D4b per-scenario fields: drc_unconnected, container_wall_s, wirelength_mm, via_count, kicad_raw_drc_passed, drc_passed', () => {
  // drc_unconnected missing on evaluated CF1
  {
    const raw = clone(RAW_DATA);
    delete raw.llm_agent_pilot.scenarios[1].drc_unconnected;
    const row = findRow(build(raw), 'counterfactual', 'pcbroute');
    assert.equal(row.unconnected_zero.value, null);
    assert.equal(row.raw_drc.value, 3);
  }
  // container_wall_s missing on CF0 (plan fail) -> overall mean & time_split null; wirelength unaffected
  {
    const raw = clone(RAW_DATA);
    delete raw.llm_agent_pilot.scenarios[0].container_wall_s;
    const row = findRow(build(raw), 'counterfactual', 'pcbroute');
    assert.equal(row.mean_route_time_s.value, null);
    assert.equal(row.time_split, null);
    assert.equal(Number(row.mean_len_mm.value).toFixed(1), '205.4');
  }
  // container_wall_s missing on CF2 (routed) -> overall & routed both fail closed
  {
    const raw = clone(RAW_DATA);
    raw.llm_agent_pilot.scenarios[2].container_wall_s = '5.996';
    const row = findRow(build(raw), 'counterfactual', 'pcbroute');
    assert.equal(row.mean_route_time_s.value, null);
    assert.equal(row.time_split, null);
  }
  // wirelength_mm missing on CF1 -> only mean_len_mm null, mean_vias stays 0
  {
    const raw = clone(RAW_DATA);
    delete raw.llm_agent_pilot.scenarios[1].wirelength_mm;
    const row = findRow(build(raw), 'counterfactual', 'pcbroute');
    assert.equal(row.mean_len_mm.value, null);
    assert.equal(row.mean_vias.value, 0);
  }
  // via_count wrong type on CF2 -> only mean_vias null, mean_len_mm stays 205.4
  {
    const raw = clone(RAW_DATA);
    raw.llm_agent_pilot.scenarios[2].via_count = '0';
    const row = findRow(build(raw), 'counterfactual', 'pcbroute');
    assert.equal(row.mean_vias.value, null);
    assert.equal(Number(row.mean_len_mm.value).toFixed(1), '205.4');
  }
  // kicad_raw_drc_passed missing -> only raw_drc null, hard_gates stays 3
  {
    const raw = clone(RAW_DATA);
    delete raw.llm_agent_pilot.scenarios[1].kicad_raw_drc_passed;
    const row = findRow(build(raw), 'counterfactual', 'pcbroute');
    assert.equal(row.raw_drc.value, null);
    assert.equal(row.hard_gates.value, 3);
  }
  // drc_passed wrong type -> only hard_gates null, raw_drc stays 3
  {
    const raw = clone(RAW_DATA);
    raw.llm_agent_pilot.scenarios[1].drc_passed = 'true';
    const row = findRow(build(raw), 'counterfactual', 'pcbroute');
    assert.equal(row.hard_gates.value, null);
    assert.equal(row.raw_drc.value, 3);
  }
});

// 5. D2 Canonical fields fail-closed (no rate->count back-derivation, no hardcoding kct)
test('D2 canonical fields fail closed without back-derivation', () => {
  {
    const raw = clone(RAW_DATA);
    delete raw.leaderboard_canonical[0].zero_unconn_count;
    const fr = findRow(build(raw), 'canonical', 'freerouting');
    assert.equal(fr.unconnected_zero.value, null);
    assert.equal(fr.drc_clean.value, 2);
  }
  {
    const raw = clone(RAW_DATA);
    delete raw.leaderboard_canonical[0].drc_clean_count;
    const fr = findRow(build(raw), 'canonical', 'freerouting');
    assert.equal(fr.drc_clean.value, null);
    assert.equal(fr.unconnected_zero.value, 7);
  }
  {
    const raw = clone(RAW_DATA);
    delete raw.leaderboard_canonical[0].hard_gate_pass_count;
    const ef = findEfdp(build(raw), 'D2', 'freerouting');
    assert.equal(ef.hard_gates_passed.value, null);
    assert.equal(ef.rate.value, null);
    assert.equal(ef.rate.lo, null);
    assert.equal(ef.wilson, null);
  }
  {
    const raw = clone(RAW_DATA);
    delete raw.leaderboard_canonical[1].hard_gate_pass_count;
    const ef = findEfdp(build(raw), 'D2', 'kct_negotiated');
    assert.equal(ef.hard_gates_passed.value, null);
    assert.equal(runtime.metric(ef.rate), '<span class="num">—</span>');
  }
  {
    const raw = clone(RAW_DATA);
    raw.leaderboard_canonical[0].mean_latency_s = null;
    assert.equal(findRow(build(raw), 'canonical', 'freerouting').mean_route_time_s.value, null);
  }
});

// 6. D4-v0.3 clean baseline fields fail-closed independently
test('D4-v0.3 clean baseline fields fail closed independently (kct never becomes 5/5)', () => {
  {
    const raw = clone(RAW_DATA);
    for (const sc of raw.signature_v030_clean_baseline.scenarios) delete sc.kct.failed_rules;
    const kct = findRow(build(raw), 'clean', 'kct_negotiated');
    assert.equal(kct.unconnected_zero.value, null);
    assert.equal(kct.raw_drc.value, 0);
  }
  {
    const raw = clone(RAW_DATA);
    delete raw.signature_v030_clean_baseline.solvers['physics_oracle_reference'].joint_pass_definite;
    const o = findRow(build(raw), 'clean', 'physics_oracle');
    assert.equal(o.joint_count.value, null);
    assert.equal(o.joint_pass.value, null);
    assert.equal(o.raw_drc.value, 5);
    assert.equal(o.hard_gates.value, 5);
  }
  {
    const raw = clone(RAW_DATA);
    delete raw.signature_v030_clean_baseline.solvers['naive_unadapted'].meta_audit_efdp.efdp_failures_n;
    const ef = findEfdp(build(raw), 'D4c', 'naive_unadapted');
    assert.equal(ef.efdp_failures.value, null);
    assert.equal(ef.rate.value, null);
    assert.equal(ef.wilson, null);
    assert.equal(runtime.metric(ef.rate), '<span class="num">—</span>');
  }
  {
    const raw = clone(RAW_DATA);
    raw.signature_v030_clean_baseline.scenarios[0].oracle.joint_passed = 'false';
    const cell = build(raw).leaderboard.tracks.clean.variants[0].cells.physics_oracle;
    assert.equal(cell.value, null);
  }
  {
    const raw = clone(RAW_DATA);
    delete raw.signature_v030_clean_baseline.scenarios[2].oracle.estimated_cost_usd;
    const o = findRow(build(raw), 'clean', 'physics_oracle');
    assert.equal(o.mean_cost_usd.value, null);
    assert.equal(o.joint_count.value, 5);
  }
});

// 7. Historical D4 + boards.json enrichment fail-closed (no shrinking denominator to 4/4)
test('Historical D4 & boards.json enrichment fail closed without shrinking denominator', () => {
  {
    const boards = clone(RAW_BOARDS);
    const target = boards.find(b => b.id === 'CF1-freerouting');
    delete target.stats.unconnected;
    const fr = findRow(build(clone(RAW_DATA), boards), 'counterfactual', 'freerouting');
    assert.equal(fr.unconnected_zero.value, null);
    assert.equal(Number(fr.mean_len_mm.value).toFixed(1), '118.5');
    assert.equal(fr.mean_vias.value, 4);
  }
  {
    const boards = clone(RAW_BOARDS);
    boards.find(b => b.id === 'CF2-freerouting').stats.track_len_mm.value = null;
    const fr = findRow(build(clone(RAW_DATA), boards), 'counterfactual', 'freerouting');
    assert.equal(fr.mean_len_mm.value, null);
    assert.equal(fr.unconnected_zero.value, 5);
    assert.equal(fr.mean_vias.value, 4);
  }
  {
    const raw = clone(RAW_DATA);
    delete raw.leaderboard_signature[1].efdp_audit_counts;
    const ef = findEfdp(build(raw), 'D4', 'freerouting');
    assert.equal(ef.hard_gates_passed.value, null);
    assert.equal(ef.efdp_failures.value, null);
    assert.equal(ef.rate.value, null);
    assert.equal(ef.wilson, null);
  }
});

// 8. Judge validation, funnel, human oracles, reevaluation flips, meta token totals
test('Judge validation, funnel, human oracles, reeval flips, and meta token totals fail closed', () => {
  const raw = clone(RAW_DATA);
  delete raw.judge_validation.mutations_detected;
  delete raw.data_funnel.funnels.open_schematics.dsn_routable_ready;
  delete raw.human_oracles.admitted_human_oracles[0].lt135_angle_violations;
  delete raw.v0_3_0_historical_reevaluation.d2_router_ceiling.main_leaderboard_score_flips;
  delete raw.llm_agent_pilot.token_and_cost_totals.total_tokens;
  const s = build(raw);
  assert.equal(s.efdp.judge_checks[1].passed.value, null);
  assert.equal(s.efdp.judge_checks[0].passed.value, 4);
  assert.equal(s.funnel.datasets[0].dsn_ready.value, null);
  assert.equal(s.funnel.datasets[0].kicad_load.value, 36);
  assert.equal(s.human_oracles.admitted[0].lt135_angle_violations, null);
  assert.equal(s.comparison.d2_flips, null);
  assert.equal(s.meta.api_tokens_spent.value, null);
});

// 9. Copy & hygiene sweep across all docs/
test('Zero internal jargon, personal attributions, or /Users/ paths across docs/', () => {
  const banned = /codex|agy|muse|学长|定死|入仓|落仓|冷审|r2p1|\/Users\//i;
  const walk = dir => {
    for (const ent of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, ent.name);
      if (ent.isDirectory()) walk(full);
      else if (/\.(html|js|css)$/.test(ent.name)) {
        const txt = fs.readFileSync(full, 'utf8');
        const m = txt.match(banned);
        assert.equal(m, null, `Banned token ${m?.[0]} found in ${path.relative(ROOT, full)}`);
      }
    }
  };
  walk(path.join(ROOT, 'docs'));
  const zh = JSON.parse(fs.readFileSync(path.join(ROOT, 'docs/assets/i18n/zh.js'), 'utf8').split('=').slice(1).join('=').trim().replace(/;$/, ''));
  const en = JSON.parse(fs.readFileSync(path.join(ROOT, 'docs/assets/i18n/en.js'), 'utf8').split('=').slice(1).join('=').trim().replace(/;$/, ''));
  assert.deepEqual(Object.keys(zh).sort(), Object.keys(en).sort());
});

console.log(`\nALL ${passed} DOCS FAIL-CLOSED & HYGIENE TESTS PASSED!`);
