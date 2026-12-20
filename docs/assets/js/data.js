'use strict';
let D, degraded = false;

function mCount(v, n = null) {
  return { value: v, lo: null, hi: null, n, unit: 'count', placeholder: false };
}
function mPct(v, n = null, lo = null, hi = null) {
  return { value: v, lo, hi, n, unit: 'percent', placeholder: false };
}
function mSec(v) {
  return { value: v, lo: null, hi: null, n: null, unit: 'seconds', placeholder: false };
}
function mTok(v) {
  return { value: v, lo: null, hi: null, n: null, unit: 'tokens', placeholder: false };
}
function mUsd(v) {
  return { value: v, lo: null, hi: null, n: null, unit: 'usd', placeholder: false };
}
function mPending(unit = 'count') {
  return { value: null, lo: null, hi: null, n: null, unit, placeholder: true };
}
function mIntervalPct(iv, n) {
  if (!iv || iv[0] == null || iv[1] == null) return mPct(null, n);
  const lo = Math.round(iv[0] * 10000) / 100;
  const hi = Math.round(iv[1] * 10000) / 100;
  if (Math.abs(lo - hi) < 1e-6) return mPct(lo, n);
  return mPct(null, n, lo, hi);
}
function parseRatio(str) {
  const m = String(str || '').match(/^(\d+)\s*\/\s*(\d+)$/);
  return m ? [Number(m[1]), Number(m[2])] : [null, null];
}
function isNum(v) {
  return typeof v === 'number' && Number.isFinite(v);
}
function intOrNull(v) {
  return Number.isInteger(v) ? v : null;
}
function wilsonCI(k, n, z = 1.96) {
  if (!Number.isInteger(n) || n <= 0 || !Number.isInteger(k) || k < 0 || k > n) return null;
  const p = k / n;
  const z2 = z * z;
  const denom = 1 + z2 / n;
  const center = (p + z2 / (2 * n)) / denom;
  const margin = (z * Math.sqrt((p * (1 - p) + z2 / (4 * n)) / n)) / denom;
  return {
    lo: Math.round(Math.max(0, center - margin) * 1000) / 10,
    hi: Math.round(Math.min(1, center + margin) * 1000) / 10
  };
}
function meanOf(arr) {
  const vals = arr.filter(v => typeof v === 'number' && Number.isFinite(v));
  return vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : null;
}
function causeKeyForRules(rules) {
  const s = (rules || []).join(' ');
  if (s.includes('IMPEDANCE')) return 'cause1';
  if (s.includes('RETURN_PATH')) return 'cause2';
  if (s.includes('AMPACITY') || s.includes('IR_DROP')) return 'cause3';
  return 'cause4';
}

function adaptFromDataJson(raw) {
  const metaRaw = raw.meta || {};
  const llm = raw.llm_agent_pilot || null;
  const llmTok = (llm && llm.token_and_cost_totals) || {};
  const llmSolver = (llm && llm.solver) || {};
  const jv = raw.judge_validation || {};
  const osF = (raw.data_funnel && raw.data_funnel.funnels && raw.data_funnel.funnels.open_schematics) || {};
  const pcF = (raw.data_funnel && raw.data_funnel.funnels && raw.data_funnel.funnels.pcbench_pcbworld) || {};

  const canonFr = (raw.leaderboard_canonical || []).find(r => r.solver.startsWith('Freerouting')) || {};
  const canonKct = (raw.leaderboard_canonical || []).find(r => r.solver.toLowerCase().includes('kct')) || {};
  const sigRowsRaw = raw.leaderboard_signature || [];
  const findSig = pred => sigRowsRaw.find(pred) || {};
  const sigOracle = findSig(r => r.solver.startsWith('Physics-Repaired'));
  const sigFr = findSig(r => r.solver.startsWith('Freerouting'));
  const sigNaive = findSig(r => r.solver.startsWith('Unadapted'));
  const sigKct = findSig(r => r.solver.toLowerCase().includes('kct'));
  const sigLlm = findSig(r => r.solver.startsWith('PCBRouteAgent'));

  const buildDate = String(raw.generated_at_utc || '2026-12-20').slice(0, 10);
  const kicadVer = String(metaRaw.kicad_version_pin || '9.0.9').replace(/^KiCad\s*/i, '');
  const judgeVer = String(metaRaw.judge_version || 'electrical-judge-v0.3.3').replace(/^electrical-/, '');
  const frVer = metaRaw.freerouting_version || '2.6.0';
  const kctVer = metaRaw.kct_version || '0.30.0';
  const d2N = Number(canonFr.tasks_n || (raw.canonical_boards || []).length || 9);
  const d4N = Number(sigOracle.tasks_n || (raw.signature_scenarios || []).length || 5);

  const meta = {
    preview_state: 'unsealed',
    llm_agents_present: Boolean(llm),
    api_tokens_spent: mTok(Number(llmTok.total_tokens || 0)),
    api_cost_offpeak_usd: mUsd(Number(llmTok.est_cost_offpeak_usd || 0)),
    api_cost_peak_usd: mUsd(Number(llmTok.est_cost_peak_usd || 0)),
    judge_version: judgeVer,
    bench_version: metaRaw.bench_version || 'openpcb-v0.3.3-preview',
    kicad_version: kicadVer,
    layer_cap: Number(metaRaw.max_main_leaderboard_layers || 8),
    bom: 'frozen',
    build_date: buildDate,
    n_boards: mCount(d2N),
    n_variants: mCount(d4N),
    n_parent: mCount(1),
    commit: metaRaw.git_ref || 'main',
    budget_s: mSec(Number(metaRaw.d2_budget_s || 60)),
    cf_budget_s: mSec(Number(metaRaw.d4_budget_s || 45)),
    executor_calls: mCount(Number((llmSolver.executor_calls_override || {}).effective_value_cf0_cf4 || 640)),
    api_calls: mCount(Number(llmTok.llm_calls || 0))
  };

  const solvers = [
    { id: 'physics_oracle', name_key: 'physics_oracle', category: 'traditional', subtrack: 'subRef', tags: [], status: 'reference', version_label: '', fab_tier: sigOracle.fab_tier || 'economy', budget: { time_s: mSec(null), tokens: mTok(0) }, links: ['scripts/04_signature_counterfactual_v030.py'] },
    { id: 'freerouting', name_key: 'freerouting', category: 'traditional', subtrack: 'subRouter', tags: [], status: 'measured', version_label: frVer, fab_tier: canonFr.fab_tier || 'economy', budget: { time_s: mSec(Number(metaRaw.d2_budget_s || 60)), tokens: mTok(0) }, links: ['scripts/02_router_ceiling.py'] },
    { id: 'naive_unadapted', name_key: 'naive_unadapted', category: 'traditional', subtrack: 'subRef', tags: [], status: 'reference', version_label: '', fab_tier: sigNaive.fab_tier || 'economy', budget: { time_s: mSec(null), tokens: mTok(0) }, links: ['scripts/04_signature_counterfactual_v030.py'] },
    { id: 'kct_negotiated', name_key: 'kct_negotiated', category: 'traditional', subtrack: 'subRouter', tags: [], status: 'measured', version_label: kctVer, fab_tier: canonKct.fab_tier || 'economy', budget: { time_s: mSec(Number(metaRaw.d2_budget_s || 60)), tokens: mTok(0) }, links: ['scripts/02_router_ceiling.py'] },
    { id: 'pcbroute', name_key: 'pcbroute', category: 'single_agent', subtrack: 'subPcbroute', tags: ['byo'], status: 'measured', version_label: '', fab_tier: (llm && llm.fab_tier) || 'economy', budget: { time_s: mSec(null), tokens: mTok(Number(llmSolver.max_tokens || 8192)) }, links: ['results/04b_llm_agent_deepseek.json'] },
    { id: 'byo_single', name_key: 'byo_single', category: 'single_agent', subtrack: 'subByo', tags: ['byo', 'rsi'], status: 'pending', version_label: '', fab_tier: null, budget: { time_s: mPending('seconds'), tokens: mPending('tokens') }, links: [] },
    { id: 'multi_agent_split', name_key: 'multi_agent_split', category: 'multi_agent', subtrack: 'subSplit', tags: ['byo'], status: 'pending', version_label: '', fab_tier: null, budget: { time_s: mPending('seconds'), tokens: mPending('tokens') }, links: [] },
    { id: 'multi_agent_economy', name_key: 'multi_agent_economy', category: 'multi_agent', subtrack: 'subEconomy', tags: ['rsi'], status: 'pending', version_label: '', fab_tier: null, budget: { time_s: mPending('seconds'), tokens: mPending('tokens') }, links: [] }
  ];

  const frZero = intOrNull(canonFr.zero_unconn_count) ?? (isNum(canonFr.zero_unconn_rate) ? Math.round(canonFr.zero_unconn_rate * d2N) : null);
  const frDrc = intOrNull(canonFr.drc_clean_count) ?? (isNum(canonFr.drc_pass_rate) ? Math.round(canonFr.drc_pass_rate * d2N) : null);
  const kctZero = intOrNull(canonKct.zero_unconn_count) ?? (isNum(canonKct.zero_unconn_rate) ? Math.round(canonKct.zero_unconn_rate * d2N) : null);
  const kctDrc = intOrNull(canonKct.drc_clean_count) ?? (isNum(canonKct.drc_pass_rate) ? Math.round(canonKct.drc_pass_rate * d2N) : null);

  const pendingCanonRow = id => ({
    solver_id: id, fab_tier: null, n_boards: mPending('count'), unconnected_zero: mPending('count'),
    drc_clean: mPending('count'), joint_pass: mPending('percent'),
    mean_len_mm: mPending('count'), mean_vias: mPending('count'), mean_cost_usd: mPending('usd'),
    api_tokens: mPending('tokens'), mean_route_time_s: mPending('seconds'), verification: null, repro_ref: null
  });

  const scList = raw.signature_scenarios || [];
  const llmScs = (llm && llm.scenarios) || [];
  const histCostFor = id => {
    const key = id === 'pcbroute' ? 'pcbrouteagent_deepseek' : id;
    const vals = scList.map(s => s?.[key]?.cost_usd ?? s?.[key]?.cost_frozen_bom_usd);
    return vals.length === scList.length && vals.every(isNum) ? meanOf(vals) : null;
  };
  const llmRoutedScs = llmScs.filter(s => s?.status === 'ROUTED_AND_EVALUATED');
  const llmPlanFailN = llmScs.filter(s => s?.status && s.status !== 'ROUTED_AND_EVALUATED').length;
  const llmMeanLen = llmRoutedScs.length && llmRoutedScs.every(s => isNum(s.wirelength_mm)) ? meanOf(llmRoutedScs.map(s => s.wirelength_mm)) : null;
  const llmMeanVias = llmRoutedScs.length && llmRoutedScs.every(s => isNum(s.via_count)) ? meanOf(llmRoutedScs.map(s => s.via_count)) : null;
  const llmMeanTimeAll = llmScs.length && llmScs.every(s => isNum(s.container_wall_s)) ? meanOf(llmScs.map(s => s.container_wall_s)) : null;
  const llmMeanTimeRouted = llmRoutedScs.length && llmRoutedScs.every(s => isNum(s.container_wall_s)) ? meanOf(llmRoutedScs.map(s => s.container_wall_s)) : null;
  const llmRoutedN = llmRoutedScs.length;
  const llmZeroUnconn = llmScs.length === d4N && llmScs.every(s => s?.openpcb_evaluated === false || isNum(s?.drc_unconnected))
    ? llmScs.filter(s => s?.openpcb_evaluated === true && s.drc_unconnected === 0).length
    : null;

  const makeCfRow = (id, row, ver, ref) => {
    const n = intOrNull(row.tasks_n) ?? d4N;
    const drcN = isNum(row.drc_pass_rate) ? Math.round(row.drc_pass_rate * n) : null;
    const jDef = intOrNull(row.joint_pass_definite);
    const meanCost = histCostFor(id);
    const isLlm = id === 'pcbroute';
    // Fail-closed: do NOT infer zero-unconnected from DRC pass rate; wait for boards.json or explicit drc_unconnected.
    return {
      solver_id: id,
      fab_tier: row.fab_tier || 'economy',
      n_boards: mCount(n),
      unconnected_zero: isLlm ? mCount(llmZeroUnconn, llmZeroUnconn != null ? n : null) : mCount(null),
      raw_drc: mCount(drcN, drcN != null ? n : null),
      hard_gates: mCount(drcN, drcN != null ? n : null),
      drc_clean: mCount(drcN, drcN != null ? n : null),
      joint_pass: mIntervalPct(row.joint_pass_interval, n),
      joint_count: jDef == null ? mCount(null) : mCount(jDef, n),
      mean_len_mm: isLlm ? mCount(llmMeanLen != null ? Math.round(llmMeanLen * 10) / 10 : null, llmMeanLen != null ? llmRoutedN : null) : mCount(null),
      mean_vias: isLlm ? mCount(llmMeanVias != null ? Math.round(llmMeanVias * 10) / 10 : null, llmMeanVias != null ? llmRoutedN : null) : mCount(null),
      mean_cost_usd: mUsd(meanCost != null ? Math.round(meanCost * 100) / 100 : null),
      api_tokens: isNum(row.api_tokens_used) ? mTok(row.api_tokens_used) : mTok(null),
      api_cost_usd: isNum(row.api_cost_offpeak_usd) ? mUsd(row.api_cost_offpeak_usd) : mUsd(null),
      mean_route_time_s: isLlm ? mSec(llmMeanTimeAll != null ? Math.round(llmMeanTimeAll * 10) / 10 : null) : mSec(null),
      time_split: isLlm && llmMeanTimeAll != null ? {
        all_n: llmScs.length,
        fail_n: llmPlanFailN,
        routed_n: llmRoutedN,
        routed_mean_s: llmMeanTimeRouted != null ? Math.round(llmMeanTimeRouted * 10) / 10 : null
      } : null,
      verification: ver,
      repro_ref: ref
    };
  };

  const leaderboard = {
    tracks: {
      canonical: {
        rows: [
          {
            solver_id: 'freerouting', fab_tier: canonFr.fab_tier || 'economy', n_boards: mCount(d2N),
            unconnected_zero: mCount(frZero, frZero != null ? d2N : null), drc_clean: mCount(frDrc, frDrc != null ? d2N : null),
            joint_pass: mIntervalPct(canonFr.joint_pass_interval, d2N),
            mean_len_mm: mCount(null), mean_vias: mCount(null), mean_cost_usd: mUsd(null),
            api_tokens: isNum(canonFr.api_tokens_used) ? mTok(canonFr.api_tokens_used) : mTok(null),
            mean_route_time_s: mSec(isNum(canonFr.mean_latency_s) ? canonFr.mean_latency_s : null),
            verification: 'local', repro_ref: 'D2'
          },
          {
            solver_id: 'kct_negotiated', fab_tier: canonKct.fab_tier || 'economy', n_boards: mCount(d2N),
            unconnected_zero: mCount(kctZero, kctZero != null ? d2N : null), drc_clean: mCount(kctDrc, kctDrc != null ? d2N : null),
            joint_pass: mIntervalPct(canonKct.joint_pass_interval, d2N),
            mean_len_mm: mCount(null), mean_vias: mCount(null), mean_cost_usd: mUsd(null),
            api_tokens: isNum(canonKct.api_tokens_used) ? mTok(canonKct.api_tokens_used) : mTok(null),
            mean_route_time_s: mSec(isNum(canonKct.mean_latency_s) ? canonKct.mean_latency_s : null),
            verification: 'local', repro_ref: 'D2'
          },
          pendingCanonRow('pcbroute'),
          pendingCanonRow('multi_agent_split')
        ]
      },
      counterfactual: {
        rows: [
          makeCfRow('physics_oracle', sigOracle, 'reference', 'D4'),
          makeCfRow('freerouting', sigFr, 'local', 'D4'),
          makeCfRow('naive_unadapted', sigNaive, 'reference', 'D4'),
          makeCfRow('kct_negotiated', sigKct, 'local', 'D4'),
          ...(llm ? [makeCfRow('pcbroute', sigLlm, 'self_reported', 'D4b')] : [])
        ]
      }
    }
  };

  // The 135° set has its own layouts and solver keys. Never join it to historical SVGs.
  const clean = raw.signature_v030_clean_baseline;
  const cleanEfdpRows = [];
  if (clean?.scenarios?.length && clean.solvers) {
    const ids = [
      ['physics_oracle', 'oracle', 'physics_oracle_reference'],
      ['freerouting', 'freerouting', 'freerouting_' + frVer],
      ['naive_unadapted', 'naive', 'naive_unadapted'],
      ['kct_negotiated', 'kct', 'kct_' + kctVer]
    ];
    const rows = ids.map(([solver_id, key, name]) => {
      const stats = clean.solvers[name];
      const n = intOrNull(stats?.n_tasks);
      const pass = intOrNull(stats?.joint_pass_definite);
      const valid = n === clean.scenarios.length && pass != null;
      const hard = intOrNull(stats?.hard_gate_pass_count);
      const rawDrc = intOrNull(stats?.kicad_raw_drc_pass_count);
      const em = stats?.meta_audit_efdp || {};
      const eHard = intOrNull(em.drc_passed_n);
      const eFail = intOrNull(em.efdp_failures_n);
      const eInd = intOrNull(em.efdp_indeterminate_n);
      const eRate = eHard ? { ...mIntervalPct(em.efdp_rate_interval, eHard), count: eFail } : mPct(null, eHard ?? null);
      const costVals = clean.scenarios.map(sc => sc?.[key]?.estimated_cost_usd);
      const meanCost = costVals.length === clean.scenarios.length && costVals.every(isNum) ? meanOf(costVals) : null;
      // Fail-closed: D4-v0.3 JSON does not store per-board unconnected_count; never infer 5/5 from absence of error tags.
      cleanEfdpRows.push({
        solver_id, track: 'D4c',
        hard_gates_passed: mCount(eHard),
        efdp_failures: mCount(eFail),
        indeterminate: mCount(eInd),
        rate: eRate,
        wilson: eInd === 0 ? wilsonCI(eFail, eHard) : null
      });
      return {
        solver_id, fab_tier: clean.fab_tier || 'economy', repro_ref: 'D4c',
        verification: ['oracle', 'naive'].includes(key) ? 'reference' : 'local',
        unconnected_zero: mCount(null),
        raw_drc: valid && rawDrc != null ? mCount(rawDrc, n) : mCount(null),
        hard_gates: valid && hard != null ? mCount(hard, n) : mCount(null),
        joint_count: valid ? mCount(pass, n) : mCount(null),
        joint_pass: valid ? mPct(100 * pass / n, n) : mPct(null, null),
        mean_len_mm: mCount(null),
        mean_vias: mCount(null),
        mean_cost_usd: mUsd(meanCost != null ? Math.round(meanCost * 100) / 100 : null),
        mean_route_time_s: mSec(null),
        efdp_rate: eRate
      };
    });
    leaderboard.tracks.clean = {
      judge_version: clean.judge_version || 'electrical-judge-v0.3.0',
      task_version: clean.task_version || 'task-v0.3.0',
      rows,
      variants: clean.scenarios.map(sc => {
        const id = sc.id.split('_')[0];
        const cells = Object.fromEntries(ids.map(([solver, key]) => {
          const entry = sc[key];
          const value = entry?.joint_passed;
          const m = typeof value === 'boolean' ? mPct(value ? 100 : 0, 1) : mPending();
          return [solver, { ...m, failed_rules: entry?.failed_rules || [], hard_gates_passed: entry?.hard_gates_passed }];
        }));
        return { id, perturbation_key: id, fab_tier: clean.fab_tier || 'economy', cells };
      })
    };
  }

  // Side-by-side Historical (v0.2.2) vs. Re-evaluated (v0.3.x) vs. New 135° Baseline (v0.3.x) ledger.
  const reeval = raw.v0_3_0_historical_reevaluation || {};
  const d4Reeval = reeval.d4_signature_counterfactual || {};
  const d4bReeval = reeval.d4b_llm_agent_deepseek || {};
  const d4FlipsSummary = (d4Reeval.score_flips_vs_v0_2_2 && d4Reeval.score_flips_vs_v0_2_2.summary_fractions) || {};
  const d4bSummary = d4bReeval.summary_fractions || {};
  const cleanBySolver = new Map((leaderboard.tracks.clean?.rows || []).map(r => [r.solver_id, r]));
  const comparison = {
    d2_flips: Number(reeval.d2_router_ceiling?.main_leaderboard_score_flips ?? 0),
    d4_flips: Number(d4Reeval.score_flips_vs_v0_2_2?.total_board_instances_flipped ?? 0),
    d4_reeval_judge: d4Reeval.judge_version || 'electrical-judge-v0.3.0',
    clean_judge: clean?.judge_version || 'electrical-judge-v0.3.0',
    rows: [
      ['physics_oracle', sigOracle, d4FlipsSummary.physics_oracle, 'reference'],
      ['freerouting', sigFr, d4FlipsSummary.freerouting, 'local'],
      ...(llm ? [['pcbroute', sigLlm, d4bSummary, 'self_reported']] : []),
      ['naive_unadapted', sigNaive, d4FlipsSummary.naive_unadapted, 'reference'],
      ['kct_negotiated', sigKct, d4FlipsSummary.kct_negotiated, 'local']
    ].map(([solver_id, histRow, flipObj, verification]) => {
      const n = intOrNull(histRow.tasks_n) ?? d4N;
      const jDef = intOrNull(histRow.joint_pass_definite);
      const [hFail, hHard] = parseRatio(histRow.efdp_audit_counts);
      const cRow = cleanBySolver.get(solver_id);
      return {
        solver_id,
        verification,
        hist_joint: jDef != null ? mCount(jDef, n) : mCount(null),
        hist_efdp: hHard ? { ...mIntervalPct(histRow.efdp_audit_rate_interval, hHard), count: hFail } : mPct(null, 0),
        hist_efdp_n: hHard || null,
        reeval_joint_text: flipObj?.v0_3_0_joint ?? '—',
        reeval_efdp_text: flipObj?.v0_3_0_efdp ?? '—',
        clean_hard: cRow ? cRow.hard_gates : mPending(),
        clean_joint: cRow ? cRow.joint_count : mPending(),
        clean_efdp: cRow ? cRow.efdp_rate : mPending('percent')
      };
    })
  };

  // D8: Human-engineered real-board oracles (v0.3.3)
  const hoRaw = raw.human_oracles || null;
  const human_oracles = hoRaw ? {
    judge_version: hoRaw.judge_version || metaRaw.judge_version || 'electrical-judge-v0.3.3',
    source_catalog: hoRaw.source_catalog || '',
    screening: {
      repos_screened: mCount(intOrNull(hoRaw.screening_summary?.repos_screened)),
      boards_inspected: mCount(intOrNull(hoRaw.screening_summary?.boards_inspected)),
      admitted: mCount(intOrNull(hoRaw.screening_summary?.admitted_v0_3_0_clean)),
      near_miss: mCount(intOrNull(hoRaw.screening_summary?.near_miss_documented))
    },
    admitted: (hoRaw.admitted_human_oracles || []).map(o => ({
      id: o.id,
      name: o.name,
      repo_url: String(o.repo_url || '').replace(/\.git$/, ''),
      commit: o.commit || '',
      license: o.license || '—',
      pcb_relpath: o.pcb_relpath || '',
      fab_tier: o.fab_tier || 'economy',
      copper_layers: intOrNull(o.copper_layers),
      footprint_count: intOrNull(o.footprint_count),
      ic_count: intOrNull(o.ic_and_transistor_count),
      min_drill_mm: isNum(o.min_drill_mm) ? o.min_drill_mm : null,
      lt135_angle_violations: intOrNull(o.lt135_angle_violations),
      schematic_parity_errors: intOrNull(o.schematic_parity_errors)
    })),
    near_miss: (hoRaw.near_miss_candidates || []).map(o => ({
      id: o.id,
      repo_url: String(o.repo_url || '').replace(/\.git$/, ''),
      license: o.license || '—',
      copper_layers: Number(o.copper_layers || 2),
      footprint_count: Number(o.footprint_count || 0),
      lt135_angle_violations: Number(o.lt135_angle_violations ?? 0),
      rejection_reason: o.rejection_reason || ''
    }))
  } : null;

  const variants = (raw.signature_scenarios || []).map(sc => {
    const shortId = String(sc.scenario_id || '').split('_')[0];
    const llmSc = sc.pcbrouteagent_deepseek || ((llm && llm.scenarios) || []).find(x => x.scenario_id === sc.scenario_id);
    const cell = obj => obj?.joint_passed == null ? mPending() : mPct(obj.joint_passed ? 100 : 0, 1);
    return {
      id: shortId,
      perturbation_key: shortId,
      fab_tier: sc.fab_tier || 'economy',
      cells: {
        physics_oracle: cell(sc.physics_oracle),
        freerouting: cell(sc.freerouting),
        naive_unadapted: cell(sc.naive_unadapted),
        kct_negotiated: cell(sc.kct_negotiated),
        ...(llm ? { pcbroute: cell(llmSc) } : {})
      }
    };
  });

  const makeEfdpRow = (id, track, row) => {
    const [fails, hard] = parseRatio(row.efdp_audit_counts);
    return {
      solver_id: id,
      track,
      hard_gates_passed: mCount(hard),
      efdp_failures: mCount(fails),
      indeterminate: hard != null ? mCount(0) : mCount(null),
      rate: hard ? { ...mIntervalPct(row.efdp_audit_rate_interval, hard), count: fails } : mPct(null, hard ?? null),
      wilson: hard ? wilsonCI(fails, hard) : null
    };
  };

  const d2FrHard = intOrNull(canonFr.hard_gate_pass_count) ?? frDrc;
  const d2FrFail = intOrNull(canonFr.efdp_failures_n);
  const d2FrIndet = intOrNull(canonFr.efdp_indeterminate_n) ?? d2FrHard;
  const d2FrRate = canonFr.efdp_rate_interval || null;

  const d4Cases = [];
  for (const sc of (raw.signature_scenarios || [])) {
    const shortId = String(sc.scenario_id || '').split('_')[0];
    for (const sk of ['freerouting', 'naive_unadapted']) {
      const entry = sc[sk];
      if (entry && entry.efdp_case) {
        d4Cases.push({
          case_id: `${shortId}-${sk}`,
          track_stage: 'D4 / L3',
          efdp: 'fail',
          root_cause_key: causeKeyForRules(entry.failed_rules),
          gate_status: entry.drc_passed ? 'pass' : 'fail',
          board_id: `${shortId}-${sk}`
        });
      }
    }
  }

  const jvGoodTotal = intOrNull(jv.known_good_annotated_total);
  const jvFp = intOrNull(jv.false_positives);
  const jvMutDet = intOrNull(jv.mutations_detected);
  const jvMutTot = intOrNull(jv.mutations_total);
  const jvEfdpConf = intOrNull(jv.efdp_mutations_confirmed);
  const jvEfdpExp = intOrNull(jv.efdp_mutations_expected);

  const efdp = {
    per_solver: [
      ...cleanEfdpRows,
      makeEfdpRow('physics_oracle', 'D4', sigOracle),
      {
        solver_id: 'freerouting', track: 'D2',
        hard_gates_passed: mCount(d2FrHard), efdp_failures: mCount(d2FrFail),
        indeterminate: mCount(d2FrIndet), rate: d2FrHard ? mIntervalPct(d2FrRate, d2FrHard) : mPct(null, 0),
        // D2 has unannotated boards (indeterminate > 0): never compute or label a Wilson binomial CI.
        wilson: d2FrHard && d2FrIndet === 0 ? wilsonCI(d2FrFail, d2FrHard) : null
      },
      makeEfdpRow('freerouting', 'D4', sigFr),
      makeEfdpRow('naive_unadapted', 'D4', sigNaive),
      { solver_id: 'kct_negotiated', track: 'D2', hard_gates_passed: mCount(0), efdp_failures: mCount(0), indeterminate: mCount(0), rate: mPct(null, 0), wilson: null },
      makeEfdpRow('kct_negotiated', 'D4', sigKct),
      ...(llm ? [makeEfdpRow('pcbroute', 'D4b', sigLlm)] : [])
    ],
    clopper_ub_pct: isNum(jv.clopper_pearson_95_upper_bound_annotated) ? Math.round(jv.clopper_pearson_95_upper_bound_annotated * 1000) / 10 : null,
    judge_checks: [
      { key: 'fixture', kind: 'fixture', passed: mCount(jvGoodTotal != null && jvFp != null ? jvGoodTotal - jvFp : null), total: mCount(jvGoodTotal) },
      { key: 'mutation', kind: 'mutation', passed: mCount(jvMutDet), total: mCount(jvMutTot) },
      { key: 'pureEfdp', kind: 'pureEfdp', passed: mCount(jvEfdpConf), total: mCount(jvEfdpExp) }
    ],
    cases: d4Cases
  };

  const rsiPool = (raw.rsi && (raw.rsi.historical_router_sample || raw.rsi.failure_pool_sample)) || [];
  const rsiRecords = rsiPool.slice(0, 3).map(r => ({
    case_id: r.case_id,
    stage: r.failure_stage || 'L2_drc',
    original_label: (r.root_cause_codes || []).join(' · '),
    current_status: r.candidate_status || 'PENDING_HUMAN_REVIEW',
    review_state: r.human_review_gate || 'REQUIRED',
    date: String(r.recorded_at_utc || '2026-12-18').slice(0, 10)
  }));

  const funnel = {
    datasets: [
      {
        name: 'open-schematics',
        n: mCount(intOrNull(osF.n_raw)),
        kicad_load: mCount(intOrNull(osF.headless_load_ok)),
        dsn_ready: mCount(intOrNull(osF.dsn_routable_ready)),
        ref_drc_clean: mCount(intOrNull(osF.reference_drc_clean)),
        netlist_ge_08: mCount(intOrNull(osF.netlist_consistent_ge80_count))
      },
      {
        name: 'PCBench / PCBWorld',
        n: mCount(intOrNull(pcF.n_raw)),
        kicad_load: mCount(intOrNull(pcF.headless_load_ok)),
        dsn_ready: mCount(intOrNull(pcF.dsn_routable_ready)),
        ref_drc_clean: mCount(intOrNull(pcF.reference_drc_clean)),
        netlist_ge_08: mCount(null)
      }
    ],
    rsi_records: rsiRecords
  };

  const mz = raw.showcase_maze || {};
  const showcase = {
    title_key: 'maze',
    size_mm: (mz.maze_design && mz.maze_design.board_mm) || [80.0, 80.0],
    layers: 2,
    status: 'pending_bench_test',
    image: 'assets/img/maze_current_preview.png',
    shorts: mCount(0)
  };

  const repro = {
    toolchain: [
      { name: 'KiCad', version: kicadVer, note: 'tool1' },
      { name: 'Freerouting CLI', version: frVer, note: 'tool2' },
      { name: 'kct', version: kctVer, note: 'tool3' }
    ],
    steps: [
      { command: `docker pull --platform linux/amd64 ${metaRaw.kicad_image || 'kicad/kicad@sha256:e638b79b0321f29395a5b783e94bb9f3c73303e8da15da27b8f5cb4b67a37729'}`, placeholder: false },
      { command: 'uv venv --python 3.12 .venv\nuv pip install --python .venv/bin/python -r requirements.lock.txt\nuv pip install --python .venv/bin/python --no-deps -e .\n.venv/bin/python -c "from pathlib import Path; from openpcb.router_inputs import prepare_inputs; prepare_inputs(Path.cwd(), fetch=True)"', placeholder: false },
      { command: '.venv/bin/python -m openpcb.routers --fetch-freerouting\n.venv/bin/python -m openpcb.routers --verify-freerouting\n.venv/bin/python scripts/03_judge_validation.py\n.venv/bin/python scripts/04_signature_counterfactual_v030.py\n.venv/bin/python scripts/08_human_oracle_funnel.py\n.venv/bin/python scripts/02_router_ceiling.py --fetch-inputs --output-json data/samples/repro_runs/02_router_ceiling.json', placeholder: false },
      { command: '.venv/bin/python -m unittest tests/test_reproduction.py tests/test_source_pilot.py tests/test_judge_v030.py -v\n.venv/bin/python tests/test_determinism_and_redlines.py', placeholder: false }
    ],
    deliverables: (raw.reproducibility_index || []).map(item => {
      const key = String(item.deliverable || '').split(':')[0].trim();
      const id = key === 'D4-v0.3' ? 'D4c' : key;
      const norm = v => {
        if (!v || v === 'N/A') return null;
        if (v.startsWith('scripts/') || v.startsWith('reports/') || v.startsWith('results/') || v.startsWith('docs/') || v.startsWith('data/')) return v.split(' ')[0];
        return v.includes(' ') ? null : v;
      };
      const cmds = {
        D1: '.venv/bin/python scripts/01_data_funnel_audit.py',
        D2: '.venv/bin/python scripts/02_router_ceiling.py --fetch-inputs --output-json data/samples/repro_runs/02_router_ceiling.json',
        D3: '.venv/bin/python scripts/03_judge_validation.py',
        D4: '.venv/bin/python scripts/04_signature_counterfactual.py --output-json data/samples/repro_runs/04_sig.json',
        D4c: '.venv/bin/python scripts/04_signature_counterfactual_v030.py',
        D5: '.venv/bin/python scripts/05_showcase_maze.py --output-json data/samples/repro_runs/05_maze.json',
        D6: '.venv/bin/python scripts/06_build_leaderboard.py',
        D8: '.venv/bin/python scripts/08_human_oracle_funnel.py'
      };
      return {
        id,
        title_key: id,
        script: norm(item.script),
        report: norm(item.report) || (['D4b', 'D4c'].includes(id) ? 'README.md' : null),
        raw_json: norm(item.json),
        command: cmds[id] || null
      };
    })
  };

  const changelog = [
    { ver: 'Web v0.3.4', date: '2026-12-20', commit: '6d4a3c6', key: 'cl_r2p1' },
    { ver: 'v0.3.3-web', date: '2026-12-20', commit: 'c54a545', key: 'cl_c54a545' },
    { ver: 'v0.3.3', date: '2026-12-20', commit: '5a1297c', key: 'cl_5a1297c' },
    { ver: 'v0.3.2', date: '2026-12-20', commit: '04cb07b', key: 'cl_04cb07b' },
    { ver: 'v0.3.1', date: '2026-12-20', commit: 'b2b1c20', key: 'cl_b2b1c20' },
    { ver: 'v0.3.0-web', date: '2026-12-20', commit: '27a3636', key: 'cl_27a3636' },
    { ver: 'v0.3.0', date: '2026-12-19', commit: '44f06aa', key: 'cl_44f06aa' },
    { ver: 'v0.2.2+LLM', date: '2026-12-19', commit: '22d70d5', key: 'cl_22d70d5' },
    { ver: 'v0.2.2', date: '2026-12-19', commit: '0ae8309', key: 'cl_0ae8309' },
    { ver: 'v0.2.1', date: '2026-12-18', commit: '0024ede', key: 'cl_0024ede' },
    { ver: 'v0.1.0', date: '2026-12-18', commit: 'dbc2471', key: 'cl_dbc2471' }
  ];

  return { meta, solvers, leaderboard, variants, comparison, human_oracles, efdp, boards: [], funnel, showcase, repro, changelog, raw };
}

function enrichLeaderboardFromBoards(site, boards) {
  if (!Array.isArray(boards) || !boards.length) return;
  const bySolver = new Map();
  for (const b of boards) {
    const sk = String(b.id || '').split('-').slice(1).join('-');
    if (!sk) continue;
    if (!bySolver.has(sk)) bySolver.set(sk, []);
    bySolver.get(sk).push(b.stats || {});
  }
  const expectedN = site.meta.n_variants?.value || 5;
  for (const row of site.leaderboard.tracks.counterfactual.rows) {
    const list = bySolver.get(row.solver_id);
    if (!list || list.length !== expectedN) continue;
    // Fail-closed: only aggregate a metric when ALL expectedN boards carry numeric values.
    const lens = list.map(s => s.track_len_mm?.value);
    const vias = list.map(s => s.via_count?.value);
    const costs = list.map(s => s.bom_cost_usd?.value);
    const unconns = list.map(s => s.unconnected?.value);
    if (unconns.every(isNum)) {
      row.unconnected_zero = mCount(unconns.filter(v => v === 0).length, list.length);
    }
    if (lens.every(isNum)) row.mean_len_mm = mCount(Math.round(meanOf(lens) * 10) / 10);
    if (vias.every(isNum)) row.mean_vias = mCount(Math.round(meanOf(vias) * 10) / 10);
    if (costs.every(isNum)) row.mean_cost_usd = mUsd(Math.round(meanOf(costs) * 100) / 100);
  }
}

function syncBoards(raw, boards) {
  // Overlay live stats from data.json onto auxiliary boards.json geometry
  const scByShort = new Map((raw.signature_scenarios || []).map(s => [String(s.scenario_id || '').split('_')[0], s]));
  const flips = (raw.v0_3_0_historical_reevaluation?.d4_signature_counterfactual?.score_flips_vs_v0_2_2?.per_board_flips) || [];
  const flipByKey = new Map(flips.map(f => [`${String(f.scenario || '').split('_')[0]}-${f.solver}`, f]));
  const syncedBoards = (Array.isArray(boards) ? boards : []).map(b => {
    const parts = String(b.id || '').split('-');
    const shortId = parts[0], solverKey = parts.slice(1).join('-');
    const sc = scByShort.get(shortId);
    const live = sc && sc[solverKey];
    const st = { ...(b.stats || {}) };
    if (st.route_time_s) st.route_time_s = mSec(st.route_time_s.placeholder ? null : st.route_time_s.value);
    if (live) {
      st.electrical = live.electrical_passed;
      st.rules = live.failed_rules || [];
      st.fab_tier = live.fab_tier || sc.fab_tier || st.fab_tier || 'economy';
      if (live.cost_usd != null) st.bom_cost_usd = mUsd(live.cost_usd);
      st.joint_pass = mPct(live.joint_passed ? 100 : 0, 1);
      st.efdp_status = live.efdp_case ? 'fail' : (live.drc_passed ? 'ok' : 'outside');
    }
    const fl = flipByKey.get(`${shortId}-${solverKey}`);
    const v030_reeval = fl
      ? { hard_gate: Boolean(fl.v030_hard_gate), joint_passed: Boolean(fl.v030_joint), failed_rules: fl.v030_failed_rules || [] }
      : { hard_gate: false, joint_passed: false, failed_rules: st.rules || [] };
    return { ...b, stats: st, v030_reeval };
  });

  return syncedBoards;
}

async function fetchJson(url) {
  const c = new AbortController();
  const timer = setTimeout(() => c.abort(), cfg.FETCH_TIMEOUT_MS);
  try {
    const r = await fetch(url, { signal: c.signal, mode: 'cors' });
    if (!r.ok) throw Error(`HTTP ${r.status} for ${url}`);
    return await r.json();
  } finally {
    clearTimeout(timer);
  }
}

let pendingBoards;
function loadBoards(){
  if(!pendingBoards)pendingBoards=fetchJson(cfg.BOARDS_URL).then(boards=>{
    if(!Array.isArray(boards)||!boards.length)throw Error('Missing board geometry');
    return boards;
  });
  return pendingBoards;
}
async function loadSite() {
  const primary=fetchJson(cfg.DATA_URL);
  const needBoards=page==='data'||page==='leaderboard';
  const boards=needBoards?loadBoards().catch(()=>[]):[];
  D=adaptFromDataJson(await primary);
  if(needBoards){
    const rawBoards=await boards;
    if(page==='data')D.boards=syncBoards(D.raw,rawBoards);
    if(page==='leaderboard')enrichLeaderboardFromBoards(D,rawBoards);
  }
  document.dispatchEvent(new CustomEvent('opb:data-ready',{detail:D}));
}
