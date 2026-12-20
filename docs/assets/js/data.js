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
  if (!Array.isArray(iv) || iv.length !== 2 || !isNum(iv[0]) || !isNum(iv[1]) || iv[0] < 0 || iv[1] > 1 || iv[0] > iv[1]) {
    return mPct(null, null);
  }
  if (!Number.isInteger(n) || n <= 0) return mPct(null, null);
  const lo = Math.round(iv[0] * 10000) / 100;
  const hi = Math.round(iv[1] * 10000) / 100;
  if (Math.abs(lo - hi) < 1e-6) return mPct(lo, n);
  return mPct(null, n, lo, hi);
}
function parseRatio(str) {
  if (typeof str !== 'string') return [null, null];
  const m = str.match(/^(\d+)\s*\/\s*(\d+)$/);
  return m ? [Number(m[1]), Number(m[2])] : [null, null];
}
function isNum(v) {
  return typeof v === 'number' && Number.isFinite(v);
}
function intOrNull(v) {
  return Number.isInteger(v) ? v : null;
}
function nonNegInt(v) {
  return Number.isInteger(v) && v >= 0 ? v : null;
}
function boundedInt(v, max) {
  return Number.isInteger(v) && Number.isInteger(max) && v >= 0 && v <= max ? v : null;
}
function strictMean(arr) {
  if (!Array.isArray(arr) || !arr.length) return null;
  if (!arr.every(isNum)) return null;
  return arr.reduce((a, b) => a + b, 0) / arr.length;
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
  return strictMean(arr);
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
  const d2N = nonNegInt(canonFr.tasks_n) ?? (Array.isArray(raw.canonical_boards) && raw.canonical_boards.length ? raw.canonical_boards.length : null);
  const d4N = nonNegInt(sigOracle.tasks_n) ?? (Array.isArray(raw.signature_scenarios) && raw.signature_scenarios.length ? raw.signature_scenarios.length : null);

  const meta = {
    preview_state: 'unsealed',
    llm_agents_present: Boolean(llm),
    api_tokens_spent: mTok(isNum(llmTok.total_tokens) ? llmTok.total_tokens : null),
    api_cost_offpeak_usd: mUsd(isNum(llmTok.est_cost_offpeak_usd) ? llmTok.est_cost_offpeak_usd : null),
    api_cost_peak_usd: mUsd(isNum(llmTok.est_cost_peak_usd) ? llmTok.est_cost_peak_usd : null),
    judge_version: judgeVer,
    bench_version: metaRaw.bench_version || 'openpcb-v0.3.3-preview',
    kicad_version: kicadVer,
    layer_cap: intOrNull(metaRaw.max_main_leaderboard_layers) ?? 8,
    bom: 'frozen',
    build_date: buildDate,
    n_boards: mCount(d2N),
    n_variants: mCount(d4N),
    n_parent: mCount(1),
    commit: metaRaw.git_ref || 'main',
    budget_s: mSec(isNum(metaRaw.d2_budget_s) ? metaRaw.d2_budget_s : null),
    cf_budget_s: mSec(isNum(metaRaw.d4_budget_s) ? metaRaw.d4_budget_s : null),
    executor_calls: mCount(intOrNull((llmSolver.executor_calls_override || {}).effective_value_cf0_cf4)),
    api_calls: mCount(intOrNull(llmTok.llm_calls))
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

  // Strictly require integer counts directly from canonical rows; never back-derive from rates.
  const frZero = boundedInt(canonFr.zero_unconn_count, d2N);
  const frDrc = boundedInt(canonFr.drc_clean_count, d2N);
  const kctZero = boundedInt(canonKct.zero_unconn_count, d2N);
  const kctDrc = boundedInt(canonKct.drc_clean_count, d2N);

  const pendingCanonRow = id => ({
    solver_id: id, fab_tier: null, n_boards: mPending('count'), unconnected_zero: mPending('count'),
    drc_clean: mPending('count'), joint_pass: mPending('percent'),
    mean_len_mm: mPending('count'), mean_vias: mPending('count'), mean_cost_usd: mPending('usd'),
    api_tokens: mPending('tokens'), mean_route_time_s: mPending('seconds'), verification: null, repro_ref: null
  });

  const scList = Array.isArray(raw.signature_scenarios) ? raw.signature_scenarios : [];
  const llmScs = Array.isArray(llm?.scenarios) ? llm.scenarios : [];
  const histCostFor = id => {
    if (!d4N || scList.length !== d4N) return null;
    const key = id === 'pcbroute' ? 'pcbrouteagent_deepseek' : id;
    const vals = scList.map(s => s?.[key]?.cost_usd ?? s?.[key]?.cost_frozen_bom_usd);
    return strictMean(vals);
  };
  const histRawDrcFor = id => {
    const arr = id === 'pcbroute' ? llmScs : scList.map(s => s?.[id]);
    if (!d4N || arr.length !== d4N) return null;
    if (!arr.every(x => typeof x?.kicad_raw_drc_passed === 'boolean')) return null;
    return arr.filter(x => x.kicad_raw_drc_passed === true).length;
  };
  const histHardFor = id => {
    const arr = id === 'pcbroute' ? llmScs : scList.map(s => s?.[id]);
    if (!d4N || arr.length !== d4N) return null;
    if (!arr.every(x => typeof x?.drc_passed === 'boolean')) return null;
    return arr.filter(x => x.drc_passed === true).length;
  };

  // Strict schema validation for D4b (LLM pilot): any missing/malformed status or openpcb_evaluated fails closed to null.
  const llmAllN = d4N != null && llmScs.length === d4N ? d4N : null;
  const llmStatusValid = llmAllN != null && llmScs.every(s => typeof s?.status === 'string' && s.status.length > 0);
  const llmRoutedScs = llmStatusValid ? llmScs.filter(s => s.status === 'ROUTED_AND_EVALUATED') : null;
  const llmPlanFailN = llmStatusValid ? llmScs.filter(s => s.status !== 'ROUTED_AND_EVALUATED').length : null;
  const llmRoutedN = llmRoutedScs ? llmRoutedScs.length : null;
  const llmMeanLen = llmRoutedScs && llmRoutedScs.length ? strictMean(llmRoutedScs.map(s => s.wirelength_mm)) : null;
  const llmMeanVias = llmRoutedScs && llmRoutedScs.length ? strictMean(llmRoutedScs.map(s => s.via_count)) : null;
  const llmMeanTimeAll = llmAllN != null ? strictMean(llmScs.map(s => s?.container_wall_s)) : null;
  const llmMeanTimeRouted = llmRoutedScs && llmRoutedScs.length ? strictMean(llmRoutedScs.map(s => s.container_wall_s)) : null;
  const llmZeroUnconnValid = llmAllN != null && llmScs.every(s =>
    typeof s?.openpcb_evaluated === 'boolean' &&
    (s.openpcb_evaluated === false || nonNegInt(s?.drc_unconnected) !== null)
  );
  const llmZeroUnconn = llmZeroUnconnValid
    ? llmScs.filter(s => s.openpcb_evaluated === true && s.drc_unconnected === 0).length
    : null;

  const makeCfRow = (id, row, ver, ref) => {
    const n = nonNegInt(row.tasks_n) ?? d4N;
    const rawDrcN = histRawDrcFor(id);
    const hardN = histHardFor(id);
    const jDef = boundedInt(row.joint_pass_definite, n);
    const meanCost = histCostFor(id);
    const isLlm = id === 'pcbroute';
    return {
      solver_id: id,
      fab_tier: row.fab_tier || 'economy',
      n_boards: mCount(n),
      unconnected_zero: isLlm ? mCount(llmZeroUnconn, llmZeroUnconn != null ? n : null) : mCount(null),
      raw_drc: mCount(rawDrcN, rawDrcN != null ? n : null),
      hard_gates: mCount(hardN, hardN != null ? n : null),
      drc_clean: mCount(hardN, hardN != null ? n : null),
      joint_pass: mIntervalPct(row.joint_pass_interval, n),
      joint_count: jDef == null ? mCount(null) : mCount(jDef, n),
      mean_len_mm: isLlm ? mCount(llmMeanLen, llmMeanLen != null ? llmRoutedN : null) : mCount(null),
      mean_vias: isLlm ? mCount(llmMeanVias, llmMeanVias != null ? llmRoutedN : null) : mCount(null),
      mean_cost_usd: mUsd(meanCost),
      api_tokens: isNum(row.api_tokens_used) ? mTok(row.api_tokens_used) : mTok(null),
      api_cost_usd: isNum(row.api_cost_offpeak_usd) ? mUsd(row.api_cost_offpeak_usd) : mUsd(null),
      mean_route_time_s: isLlm ? mSec(llmMeanTimeAll) : mSec(null),
      time_split: isLlm && llmMeanTimeAll != null ? {
        all_n: llmAllN,
        fail_n: llmPlanFailN,
        routed_n: llmRoutedN,
        routed_mean_s: llmMeanTimeRouted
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
      const n = nonNegInt(stats?.n_tasks);
      const nValid = n != null && n === clean.scenarios.length && n > 0;
      const pass = nValid ? boundedInt(stats?.joint_pass_definite, n) : null;
      const hard = nValid ? boundedInt(stats?.hard_gate_pass_count, n) : null;
      const rawDrc = nValid ? boundedInt(stats?.kicad_raw_drc_pass_count, n) : null;
      const em = stats?.meta_audit_efdp || {};
      const eHard = nonNegInt(em.drc_passed_n);
      const eFail = eHard != null ? boundedInt(em.efdp_failures_n, eHard) : null;
      const eInd = eHard != null ? boundedInt(em.efdp_indeterminate_n, eHard) : null;
      const eCountsValid = eHard != null && eFail != null && eInd != null && eFail + eInd <= eHard;
      let eRate = mPct(null, null);
      if (eCountsValid) {
        if (eHard === 0) eRate = mPct(null, 0);
        else {
          const iv = mIntervalPct(em.efdp_rate_interval, eHard);
          eRate = (iv.value != null || iv.lo != null) ? { ...iv, count: eInd === 0 ? eFail : null } : mPct(null, null);
        }
      }
      const costVals = clean.scenarios.map(sc => sc?.[key]?.estimated_cost_usd);
      const meanCost = costVals.length === clean.scenarios.length ? strictMean(costVals) : null;
      // D4-v0.3 JSON does not store per-board unconnected_count; keep null rather than inferring from rules.
      cleanEfdpRows.push({
        solver_id, track: 'D4c',
        hard_gates_passed: mCount(eHard),
        efdp_failures: mCount(eFail),
        indeterminate: mCount(eInd),
        rate: eRate,
        wilson: eCountsValid && eHard > 0 && eInd === 0 ? wilsonCI(eFail, eHard) : null
      });
      return {
        solver_id, fab_tier: clean.fab_tier || 'economy', repro_ref: 'D4c',
        verification: ['oracle', 'naive'].includes(key) ? 'reference' : 'local',
        unconnected_zero: mCount(null),
        raw_drc: rawDrc != null ? mCount(rawDrc, n) : mCount(null),
        hard_gates: hard != null ? mCount(hard, n) : mCount(null),
        joint_count: pass != null ? mCount(pass, n) : mCount(null),
        joint_pass: pass != null ? mPct(100 * pass / n, n) : mPct(null, null),
        mean_len_mm: mCount(null),
        mean_vias: mCount(null),
        mean_cost_usd: mUsd(meanCost),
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
          const m = typeof value === 'boolean' ? mPct(value ? 100 : 0, 1) : mCount(null);
          return [solver, { ...m, failed_rules: Array.isArray(entry?.failed_rules) ? entry.failed_rules : [], hard_gates_passed: typeof entry?.hard_gates_passed === 'boolean' ? entry.hard_gates_passed : null }];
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
    d2_flips: nonNegInt(reeval.d2_router_ceiling?.main_leaderboard_score_flips),
    d4_flips: nonNegInt(d4Reeval.score_flips_vs_v0_2_2?.total_board_instances_flipped),
    d4_reeval_judge: d4Reeval.judge_version || 'electrical-judge-v0.3.0',
    clean_judge: clean?.judge_version || 'electrical-judge-v0.3.0',
    rows: [
      ['physics_oracle', sigOracle, d4FlipsSummary.physics_oracle, 'reference'],
      ['freerouting', sigFr, d4FlipsSummary.freerouting, 'local'],
      ...(llm ? [['pcbroute', sigLlm, d4bSummary, 'self_reported']] : []),
      ['naive_unadapted', sigNaive, d4FlipsSummary.naive_unadapted, 'reference'],
      ['kct_negotiated', sigKct, d4FlipsSummary.kct_negotiated, 'local']
    ].map(([solver_id, histRow, flipObj, verification]) => {
      const n = nonNegInt(histRow.tasks_n) ?? d4N;
      const jDef = boundedInt(histRow.joint_pass_definite, n);
      const [hFail, hHard] = parseRatio(histRow.efdp_audit_counts);
      const hValid = hFail != null && hHard != null && hFail <= hHard;
      let histEfdp = mPct(null, null);
      if (hValid) {
        if (hHard === 0) histEfdp = mPct(null, 0);
        else {
          const iv = mIntervalPct(histRow.efdp_audit_rate_interval, hHard);
          histEfdp = (iv.value != null || iv.lo != null) ? { ...iv, count: hFail } : mPct(null, null);
        }
      }
      const cRow = cleanBySolver.get(solver_id);
      return {
        solver_id,
        verification,
        hist_joint: jDef != null ? mCount(jDef, n) : mCount(null),
        hist_efdp: histEfdp,
        hist_efdp_n: hValid && hHard > 0 ? hHard : null,
        reeval_joint_text: typeof flipObj?.v0_3_0_joint === 'string' && flipObj.v0_3_0_joint ? flipObj.v0_3_0_joint : '—',
        reeval_efdp_text: typeof flipObj?.v0_3_0_efdp === 'string' && flipObj.v0_3_0_efdp ? flipObj.v0_3_0_efdp : '—',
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
      copper_layers: intOrNull(o.copper_layers),
      footprint_count: intOrNull(o.footprint_count),
      lt135_angle_violations: intOrNull(o.lt135_angle_violations),
      rejection_reason: o.rejection_reason || ''
    }))
  } : null;

  const variants = (raw.signature_scenarios || []).map(sc => {
    const shortId = String(sc.scenario_id || '').split('_')[0];
    const llmSc = sc.pcbrouteagent_deepseek || ((llm && llm.scenarios) || []).find(x => x.scenario_id === sc.scenario_id);
    const cell = obj => typeof obj?.joint_passed === 'boolean' ? mPct(obj.joint_passed ? 100 : 0, 1) : mCount(null);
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
    const valid = fails != null && hard != null && fails <= hard;
    let rate = mPct(null, null);
    if (valid) {
      if (hard === 0) rate = mPct(null, 0);
      else {
        const iv = mIntervalPct(row.efdp_audit_rate_interval, hard);
        rate = (iv.value != null || iv.lo != null) ? { ...iv, count: fails } : mPct(null, null);
      }
    }
    return {
      solver_id: id,
      track,
      hard_gates_passed: mCount(valid ? hard : null),
      efdp_failures: mCount(valid ? fails : null),
      indeterminate: mCount(valid ? 0 : null),
      rate,
      wilson: valid && hard > 0 && (rate.value != null || rate.lo != null) ? wilsonCI(fails, hard) : null
    };
  };

  const makeCanonEfdpRow = (id, canonRow) => {
    const hard = nonNegInt(canonRow.hard_gate_pass_count);
    const fail = hard != null ? boundedInt(canonRow.efdp_failures_n, hard) : null;
    const indet = hard != null ? boundedInt(canonRow.efdp_indeterminate_n, hard) : null;
    const valid = hard != null && fail != null && indet != null && fail + indet <= hard;
    let rate = mPct(null, null);
    if (valid) {
      if (hard === 0) rate = mPct(null, 0);
      else {
        const iv = mIntervalPct(canonRow.efdp_rate_interval, hard);
        rate = (iv.value != null || iv.lo != null) ? { ...iv, count: indet === 0 ? fail : null } : mPct(null, null);
      }
    }
    return {
      solver_id: id,
      track: 'D2',
      hard_gates_passed: mCount(hard),
      efdp_failures: mCount(fail),
      indeterminate: mCount(indet),
      rate,
      // Never compute or label a Wilson binomial CI when unannotated boards are present (indeterminate > 0).
      wilson: valid && hard > 0 && indet === 0 && (rate.value != null || rate.lo != null) ? wilsonCI(fail, hard) : null
    };
  };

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
      makeCanonEfdpRow('freerouting', canonFr),
      makeEfdpRow('freerouting', 'D4', sigFr),
      makeEfdpRow('naive_unadapted', 'D4', sigNaive),
      makeCanonEfdpRow('kct_negotiated', canonKct),
      makeEfdpRow('kct_negotiated', 'D4', sigKct),
      ...(llm ? [makeEfdpRow('pcbroute', 'D4b', sigLlm)] : [])
    ],
    clopper_ub_pct: isNum(jv.clopper_pearson_95_upper_bound_annotated) ? Math.round(jv.clopper_pearson_95_upper_bound_annotated * 1000) / 10 : null,
    judge_checks: [
      { key: 'fixture', kind: 'fixture', passed: mCount(jvGoodTotal != null && jvFp != null && jvFp <= jvGoodTotal ? jvGoodTotal - jvFp : null), total: mCount(jvGoodTotal) },
      { key: 'mutation', kind: 'mutation', passed: mCount(jvMutDet != null && jvMutTot != null && jvMutDet <= jvMutTot ? jvMutDet : null), total: mCount(jvMutTot) },
      { key: 'pureEfdp', kind: 'pureEfdp', passed: mCount(jvEfdpConf != null && jvEfdpExp != null && jvEfdpConf <= jvEfdpExp ? jvEfdpConf : null), total: mCount(jvEfdpExp) }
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
    { ver: 'Web v0.3.4', date: '2026-12-20', commit: '62bae08', key: 'cl_6d4a3c6' },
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
  const expectedN = site.meta.n_variants?.value;
  if (!Number.isInteger(expectedN) || expectedN <= 0) return;
  for (const row of site.leaderboard.tracks.counterfactual.rows) {
    const list = bySolver.get(row.solver_id);
    if (!list || list.length !== expectedN) continue;
    // Only aggregate a metric when ALL expectedN boards carry valid numeric values.
    const lens = list.map(s => s.track_len_mm?.value);
    const vias = list.map(s => s.via_count?.value);
    const costs = list.map(s => s.bom_cost_usd?.value);
    const unconns = list.map(s => s.unconnected?.value);
    row.unconnected_zero = unconns.every(v => nonNegInt(v) !== null)
      ? mCount(unconns.filter(v => v === 0).length, list.length)
      : mCount(null);
    row.mean_len_mm = mCount(strictMean(lens));
    row.mean_vias = mCount(strictMean(vias));
    if (costs.every(isNum)) row.mean_cost_usd = mUsd(strictMean(costs));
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
    if (st.route_time_s) st.route_time_s = mSec(st.route_time_s.placeholder ? null : (isNum(st.route_time_s.value) ? st.route_time_s.value : null));
    if (live) {
      st.electrical = typeof live.electrical_passed === 'boolean' || live.electrical_passed === null ? live.electrical_passed : null;
      st.rules = Array.isArray(live.failed_rules) ? live.failed_rules : [];
      st.fab_tier = live.fab_tier || sc.fab_tier || st.fab_tier || 'economy';
      if (isNum(live.cost_usd)) st.bom_cost_usd = mUsd(live.cost_usd);
      st.joint_pass = typeof live.joint_passed === 'boolean' ? mPct(live.joint_passed ? 100 : 0, 1) : mCount(null);
      st.efdp_status = typeof live.efdp_case === 'boolean' && typeof live.drc_passed === 'boolean'
        ? (live.efdp_case ? 'fail' : (live.drc_passed ? 'ok' : 'outside'))
        : 'review';
    }
    const fl = flipByKey.get(`${shortId}-${solverKey}`);
    const v030_reeval = fl && typeof fl.v030_hard_gate === 'boolean' && typeof fl.v030_joint === 'boolean'
      ? { hard_gate: fl.v030_hard_gate, joint_passed: fl.v030_joint, failed_rules: Array.isArray(fl.v030_failed_rules) ? fl.v030_failed_rules : [] }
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
