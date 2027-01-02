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

const VALID_TIERS = new Set(['economy', 'fine']);
const LLM_VALID_STATUSES = new Set(['ROUTED_AND_EVALUATED', 'GLOBAL_PLAN_VALIDATION_FAILED']);
function validTier(v) {
  return typeof v === 'string' && VALID_TIERS.has(v) ? v : null;
}
function resolveTierAndDrill(tierRaw, drillRaw) {
  const tier = validTier(tierRaw);
  const drill = isNum(drillRaw) && drillRaw > 0 ? drillRaw : null;
  if (tier && drill != null) {
    const minReq = tier === 'fine' ? 0.25 : 0.30;
    if (drill + 1e-6 < minReq) return { fab_tier: null, min_drill_mm: null, mismatch: true };
  }
  return { fab_tier: tier, min_drill_mm: drill, mismatch: false };
}
function parseVariantShortId(v) {
  return typeof v === 'string' && /^CF\d+(?:_|$)/.test(v.trim()) ? v.trim().split('_')[0] : null;
}
function matchCanonSolverId(s) {
  if (typeof s !== 'string') return null;
  if (s.startsWith('Freerouting')) return 'freerouting';
  if (s.toLowerCase().includes('kct')) return 'kct_negotiated';
  return null;
}
function matchSigSolverId(s) {
  if (typeof s !== 'string') return null;
  if (s.startsWith('Physics-Repaired')) return 'physics_oracle';
  if (s.startsWith('Freerouting')) return 'freerouting';
  if (s.startsWith('Unadapted')) return 'naive_unadapted';
  if (s.toLowerCase().includes('kct')) return 'kct_negotiated';
  if (s.startsWith('PCBRouteAgent')) return 'pcbroute';
  return null;
}

// S1 season identities: GitHub handle (avatar) and LLM model/vendor (logo) per entry.
// Metadata only; scoring numbers always come from the adapted data snapshot.
const S1_ENTRIES = {
  freerouting: { github: 'freerouting', display: 'Freerouting' },
  kct_negotiated: { github: '2AMLogic', display: '2AM Logic · kicad-tools' },
  physics_oracle: { github: 'NutPCB', display: 'NutPCB', inHouse: true },
  naive_unadapted: { github: 'NutPCB', display: 'NutPCB', inHouse: true },
  pcbroute: { github: 'chip-ai-agent', display: 'chip-ai-agent · PCBRouteAgent', model: 'deepseek-flash', inHouse: true },
  multi_agent_split: { github: null, display: null }
};
const S1_LOCAL_AVATARS = { freerouting: 'freerouting', '2amlogic': '2amlogic', 'chip-ai-agent': 'chip-ai-agent', nutpcb: 'nutpcb' };
const S1_VENDORS = [
  { id: 'deepseek', name: 'DeepSeek', re: /deepseek/i, logo: 'assets/img/vendors/deepseek.svg', mark: 'D', color: '#5786FE' },
  { id: 'anthropic', name: 'Anthropic', re: /claude|anthropic/i, logo: 'assets/img/vendors/anthropic.svg', mark: 'A', color: '#D97757' },
  { id: 'google', name: 'Google', re: /gemini|gemma|google/i, logo: 'assets/img/vendors/googlegemini.svg', mark: 'G', color: '#8E75B2' },
  { id: 'qwen', name: 'Alibaba Qwen', re: /qwen|tongyi|通义/i, logo: 'assets/img/vendors/qwen.svg', mark: 'Q', color: '#615CED' },
  { id: 'moonshot', name: 'Moonshot AI', re: /moonshot|kimi/i, logo: 'assets/img/vendors/moonshotai.svg', mark: 'K', color: '#E6F1EA' },
  { id: 'meta', name: 'Meta', re: /llama|meta/i, logo: 'assets/img/vendors/meta.svg', mark: 'M', color: '#0866FF' },
  { id: 'mistral', name: 'Mistral AI', re: /mistral|mixtral/i, logo: 'assets/img/vendors/mistralai.svg', mark: 'M', color: '#FA520F' },
  { id: 'bytedance', name: 'ByteDance', re: /doubao|bytedance|seed/i, logo: 'assets/img/vendors/bytedance.svg', mark: 'B', color: '#7BA7FF' },
  { id: 'baidu', name: 'Baidu', re: /ernie|wenxin|文心/i, logo: 'assets/img/vendors/baidu.svg', mark: 'B', color: '#4C6FFF' },
  { id: 'huggingface', name: 'Hugging Face', re: /hugging\s*face|huggingface/i, logo: 'assets/img/vendors/huggingface.svg', mark: 'H', color: '#FFD21E' },
  { id: 'openai', name: 'OpenAI', re: /openai|chatgpt|gpt|^o[1-9]/i, logo: null, mark: 'AI', color: '#10A37F' },
  { id: 'xai', name: 'xAI', re: /grok|xai/i, logo: null, mark: 'x', color: '#E6F1EA' },
  { id: 'zhipu', name: 'Zhipu AI', re: /zhipu|glm|智谱/i, logo: null, mark: 'Z', color: '#6C8CFF' }
];
function s1Pct(rate) {
  if (!isNum(rate)) return '—';
  const p = Math.round(rate * 1000) / 10;
  return (Number.isInteger(p) ? p : p.toFixed(1)) + '%';
}
// S1 DRC pass = full hard gate: L1 connectivity + raw KiCad DRC + L2 fabrication envelope.
// D2 canonical rows expose this as hard_gate_pass_count in the raw snapshot; validate the
// count against its own tasks_n (and callers cross-check the adapted board count) so a
// missing or inconsistent value fails closed to null instead of silently using drc_clean_count.
function s1HardGate(id) {
  if (!id || typeof D === 'undefined' || !D || !D.raw) return null;
  const list = Array.isArray(D.raw.leaderboard_canonical) ? D.raw.leaderboard_canonical : [];
  const rec = list.find(r => matchCanonSolverId(r && r.solver) === id);
  if (!rec) return null;
  const n = rec.tasks_n, h = rec.hard_gate_pass_count;
  if (!Number.isInteger(n) || n <= 0 || !Number.isInteger(h) || h < 0 || h > n) return null;
  return { pass: h, n, rate: h / n };
}
function s1Vendor(model) {
  if (typeof model !== 'string' || !model.trim()) return null;
  const hit = S1_VENDORS.find(v => v.re.test(model));
  if (hit) return hit;
  const name = model.trim();
  return { id: 'other', name, logo: null, mark: name.slice(0, 1).toUpperCase(), color: '#9FB3A9', generic: true };
}
function s1Identity(id) {
  const base = (id && S1_ENTRIES[id]) || {};
  let model = base.model || null;
  if (id === 'pcbroute' && typeof D !== 'undefined' && D && D.raw) {
    const rawModel = D.raw.llm_agent_pilot && D.raw.llm_agent_pilot.solver && D.raw.llm_agent_pilot.solver.model;
    if (typeof rawModel === 'string' && rawModel.trim()) model = rawModel.trim();
  }
  return { github: base.github || null, display: base.display || null, model, vendor: s1Vendor(model), inHouse: Boolean(base.inHouse) };
}

function adaptFromDataJson(raw) {
  const metaRaw = raw.meta || {};
  const llm = raw.llm_agent_pilot || null;
  const llmTok = (llm && llm.token_and_cost_totals) || {};
  const llmSolver = (llm && llm.solver) || {};
  const jv = raw.judge_validation || {};
  const osF = (raw.data_funnel && raw.data_funnel.funnels && raw.data_funnel.funnels.open_schematics) || {};
  const pcF = (raw.data_funnel && raw.data_funnel.funnels && raw.data_funnel.funnels.pcbench_pcbworld) || {};

  const canonList = Array.isArray(raw.leaderboard_canonical) ? raw.leaderboard_canonical : [];
  const canonFr = canonList.find(r => matchCanonSolverId(r?.solver) === 'freerouting') || null;
  const canonKct = canonList.find(r => matchCanonSolverId(r?.solver) === 'kct_negotiated') || null;
  const sigRowsRaw = Array.isArray(raw.leaderboard_signature) ? raw.leaderboard_signature : [];
  const findSig = id => sigRowsRaw.find(r => matchSigSolverId(r?.solver) === id) || null;
  const sigOracle = findSig('physics_oracle');
  const sigFr = findSig('freerouting');
  const sigNaive = findSig('naive_unadapted');
  const sigKct = findSig('kct_negotiated');
  const sigLlm = findSig('pcbroute');

  const buildDate = String(raw.generated_at_utc || '2026-12-20').slice(0, 10);
  const kicadVer = String(metaRaw.kicad_version_pin || '9.0.9').replace(/^KiCad\s*/i, '');
  const judgeVer = String(metaRaw.judge_version || 'electrical-judge-v0.3.3').replace(/^electrical-/, '');
  const frVer = metaRaw.freerouting_version || '2.6.0';
  const kctVer = metaRaw.kct_version || '0.30.0';
  const canonNs = canonList.map(r => nonNegInt(r?.tasks_n)).filter(v => v != null);
  const uniqueCanonN = canonNs.length && canonNs.every(v => v === canonNs[0]) ? canonNs[0] : null;
  const d2N = nonNegInt(canonFr?.tasks_n) ?? uniqueCanonN ?? (Array.isArray(raw.canonical_boards) && raw.canonical_boards.length ? raw.canonical_boards.length : null);
  const sigNs = sigRowsRaw.map(r => nonNegInt(r?.tasks_n)).filter(v => v != null);
  const uniqueSigN = sigNs.length && sigNs.every(v => v === sigNs[0]) ? sigNs[0] : null;
  const d4N = nonNegInt(sigOracle?.tasks_n) ?? uniqueSigN ?? (Array.isArray(raw.signature_scenarios) && raw.signature_scenarios.length ? raw.signature_scenarios.length : null);

  const meta = {
    preview_state: 'unsealed',
    llm_agents_present: Boolean(llm),
    api_tokens_spent: mTok(isNum(llmTok.total_tokens) ? llmTok.total_tokens : null),
    api_cost_offpeak_usd: mUsd(isNum(llmTok.est_cost_offpeak_usd) ? llmTok.est_cost_offpeak_usd : null),
    api_cost_peak_usd: mUsd(isNum(llmTok.est_cost_peak_usd) ? llmTok.est_cost_peak_usd : null),
    judge_version: judgeVer,
    bench_version: metaRaw.bench_version || null,
    kicad_version: kicadVer,
    layer_cap: intOrNull(metaRaw.max_main_leaderboard_layers),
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
    { id: 'physics_oracle', name_key: 'physics_oracle', category: 'traditional', subtrack: 'subRef', tags: [], status: 'reference', version_label: '', fab_tier: validTier(sigOracle?.fab_tier), budget: { time_s: mSec(null), tokens: mTok(0) }, links: ['scripts/04_signature_counterfactual_v030.py'] },
    { id: 'freerouting', name_key: 'freerouting', category: 'traditional', subtrack: 'subRouter', tags: [], status: 'measured', version_label: frVer, fab_tier: validTier(canonFr?.fab_tier), budget: { time_s: mSec(isNum(metaRaw.d2_budget_s) ? metaRaw.d2_budget_s : null), tokens: mTok(0) }, links: ['scripts/02_router_ceiling.py'] },
    { id: 'naive_unadapted', name_key: 'naive_unadapted', category: 'traditional', subtrack: 'subRef', tags: [], status: 'reference', version_label: '', fab_tier: validTier(sigNaive?.fab_tier), budget: { time_s: mSec(null), tokens: mTok(0) }, links: ['scripts/04_signature_counterfactual_v030.py'] },
    { id: 'kct_negotiated', name_key: 'kct_negotiated', category: 'traditional', subtrack: 'subRouter', tags: [], status: 'measured', version_label: kctVer, fab_tier: validTier(canonKct?.fab_tier), budget: { time_s: mSec(isNum(metaRaw.d2_budget_s) ? metaRaw.d2_budget_s : null), tokens: mTok(0) }, links: ['scripts/02_router_ceiling.py'] },
    { id: 'pcbroute', name_key: 'pcbroute', category: 'single_agent', subtrack: 'subPcbroute', tags: ['byo'], status: 'measured', version_label: '', fab_tier: validTier(llm?.fab_tier), budget: { time_s: mSec(null), tokens: mTok(isNum(llmSolver.max_tokens) ? llmSolver.max_tokens : null) }, links: ['results/04b_llm_agent_deepseek.json'] },
    { id: 'byo_single', name_key: 'byo_single', category: 'single_agent', subtrack: 'subByo', tags: ['byo', 'rsi'], status: 'pending', version_label: '', fab_tier: null, budget: { time_s: mPending('seconds'), tokens: mPending('tokens') }, links: [] },
    { id: 'multi_agent_split', name_key: 'multi_agent_split', category: 'multi_agent', subtrack: 'subSplit', tags: ['byo'], status: 'pending', version_label: '', fab_tier: null, budget: { time_s: mPending('seconds'), tokens: mPending('tokens') }, links: [] },
    { id: 'multi_agent_economy', name_key: 'multi_agent_economy', category: 'multi_agent', subtrack: 'subEconomy', tags: ['rsi'], status: 'pending', version_label: '', fab_tier: null, budget: { time_s: mPending('seconds'), tokens: mPending('tokens') }, links: [] }
  ];

  const pendingCanonRow = id => ({
    solver_id: id, fab_tier: null, n_boards: mPending('count'), unconnected_zero: mPending('count'),
    drc_clean: mPending('count'), joint_pass: mPending('percent'),
    mean_len_mm: mPending('count'), mean_vias: mPending('count'), mean_cost_usd: mPending('usd'),
    api_tokens: mPending('tokens'), mean_route_time_s: mPending('seconds'), verification: null, repro_ref: null
  });

  const makeCanonRowFromRec = rec => {
    const sid = matchCanonSolverId(rec?.solver);
    const rowN = nonNegInt(rec?.tasks_n);
    const nOk = Boolean(sid) && d2N != null && (rowN == null || rowN === d2N);
    const zero = nOk ? boundedInt(rec?.zero_unconn_count, d2N) : null;
    const drc = nOk ? boundedInt(rec?.drc_clean_count, d2N) : null;
    return {
      solver_id: sid,
      degraded: !sid,
      fab_tier: sid ? validTier(rec?.fab_tier) : null,
      n_boards: mCount(nOk ? d2N : null),
      unconnected_zero: mCount(zero, zero != null ? d2N : null),
      drc_clean: mCount(drc, drc != null ? d2N : null),
      joint_pass: nOk ? mIntervalPct(rec?.joint_pass_interval, d2N) : mPct(null, null),
      mean_len_mm: mCount(null),
      mean_vias: mCount(null),
      mean_cost_usd: mUsd(null),
      api_tokens: sid && isNum(rec?.api_tokens_used) ? mTok(rec.api_tokens_used) : mTok(null),
      mean_route_time_s: sid && isNum(rec?.mean_latency_s) ? mSec(rec.mean_latency_s) : mSec(null),
      verification: sid ? 'local' : null,
      repro_ref: sid ? 'D2' : null
    };
  };

  const scList = Array.isArray(raw.signature_scenarios) ? raw.signature_scenarios : [];
  const scShortIds = scList.map(sc => parseVariantShortId(sc?.scenario_id));
  const scListValid = d4N != null && scList.length === d4N && scShortIds.every(Boolean) && new Set(scShortIds).size === d4N;
  const llmScs = Array.isArray(llm?.scenarios) ? llm.scenarios : [];
  const llmShortIds = llmScs.map(sc => parseVariantShortId(sc?.scenario_id));
  const llmCohortValid = d4N != null && llmScs.length === d4N && llmShortIds.every(Boolean) && new Set(llmShortIds).size === d4N;

  const histCostFor = id => {
    if (!scListValid) return null;
    const key = id === 'pcbroute' ? 'pcbrouteagent_deepseek' : id;
    const vals = scList.map(s => s?.[key]?.cost_usd ?? s?.[key]?.cost_frozen_bom_usd);
    return strictMean(vals);
  };
  const histRawDrcFor = id => {
    if (id === 'pcbroute') {
      if (!llmCohortValid) return null;
      if (!llmScs.every(x => typeof x?.kicad_raw_drc_passed === 'boolean')) return null;
      return llmScs.filter(x => x.kicad_raw_drc_passed === true).length;
    }
    if (!scListValid) return null;
    const arr = scList.map(s => s?.[id]);
    if (!arr.every(x => typeof x?.kicad_raw_drc_passed === 'boolean')) return null;
    return arr.filter(x => x.kicad_raw_drc_passed === true).length;
  };
  const histHardFor = id => {
    if (id === 'pcbroute') {
      if (!llmCohortValid) return null;
      if (!llmScs.every(x => typeof x?.drc_passed === 'boolean')) return null;
      return llmScs.filter(x => x.drc_passed === true).length;
    }
    if (!scListValid) return null;
    const arr = scList.map(s => s?.[id]);
    if (!arr.every(x => typeof x?.drc_passed === 'boolean')) return null;
    return arr.filter(x => x.drc_passed === true).length;
  };

  // Strict schema & cross-field consistency validation for D4b (LLM pilot):
  // 1) status must belong to known enum values (ROUTED_AND_EVALUATED | GLOBAL_PLAN_VALIDATION_FAILED) and not contradict boolean openpcb_evaluated.
  // 2) openpcb_evaluated must be boolean and not contradict routed status or routed board metrics.
  // 3) Planning-failed scenarios missing container_wall_s affect only total 5-run mean, preserving the independent 3-routed mean.
  const llmAllN = llmCohortValid ? d4N : null;
  const llmStatusValid = llmAllN != null && llmScs.every(s =>
    typeof s?.status === 'string' &&
    LLM_VALID_STATUSES.has(s.status) &&
    (typeof s?.openpcb_evaluated !== 'boolean' || (s.status === 'ROUTED_AND_EVALUATED') === s.openpcb_evaluated)
  );
  const llmRoutedScs = llmStatusValid ? llmScs.filter(s => s.status === 'ROUTED_AND_EVALUATED') : null;
  const llmPlanFailN = llmStatusValid ? llmScs.filter(s => s.status === 'GLOBAL_PLAN_VALIDATION_FAILED').length : null;
  const llmRoutedN = llmRoutedScs ? llmRoutedScs.length : null;
  const llmMeanLen = llmRoutedScs && llmRoutedScs.length ? strictMean(llmRoutedScs.map(s => s.wirelength_mm)) : null;
  const llmMeanVias = llmRoutedScs && llmRoutedScs.length ? strictMean(llmRoutedScs.map(s => s.via_count)) : null;
  const llmMeanTimeAll = llmAllN != null ? strictMean(llmScs.map(s => s?.container_wall_s)) : null;
  const llmMeanTimeRouted = llmRoutedScs && llmRoutedScs.length ? strictMean(llmRoutedScs.map(s => s.container_wall_s)) : null;
  const llmZeroUnconnValid = llmAllN != null && llmScs.every(s => {
    if (typeof s?.openpcb_evaluated !== 'boolean') return false;
    if (s.openpcb_evaluated === true) {
      if (s?.status === 'GLOBAL_PLAN_VALIDATION_FAILED') return false;
      return nonNegInt(s?.drc_unconnected) !== null;
    }
    // openpcb_evaluated === false must not contradict routed status or present routed physical fields
    if (s?.status === 'ROUTED_AND_EVALUATED') return false;
    if (s?.drc_unconnected != null || s?.wirelength_mm != null || s?.via_count != null) return false;
    return true;
  });
  const llmZeroUnconn = llmZeroUnconnValid
    ? llmScs.filter(s => s.openpcb_evaluated === true && s.drc_unconnected === 0).length
    : null;

  const makeCfRow = (id, row, ver, ref) => {
    if (!row) {
      return {
        solver_id: null, degraded: true, fab_tier: null, n_boards: mCount(null),
        unconnected_zero: mCount(null), raw_drc: mCount(null), hard_gates: mCount(null),
        drc_clean: mCount(null), joint_pass: mPct(null, null), joint_count: mCount(null),
        mean_len_mm: mCount(null), mean_vias: mCount(null), mean_cost_usd: mUsd(null),
        api_tokens: mTok(null), api_cost_usd: mUsd(null), mean_route_time_s: mSec(null),
        time_split: null, verification: null, repro_ref: ref
      };
    }
    const rowN = nonNegInt(row.tasks_n);
    const n = rowN ?? d4N;
    const nOk = n != null && (d4N == null || n === d4N);
    const rawDrcN = nOk ? histRawDrcFor(id) : null;
    const hardN = nOk ? histHardFor(id) : null;
    const jDef = nOk ? boundedInt(row.joint_pass_definite, n) : null;
    const meanCost = nOk ? histCostFor(id) : null;
    const isLlm = id === 'pcbroute';
    return {
      solver_id: id,
      fab_tier: validTier(row.fab_tier),
      n_boards: mCount(nOk ? n : null),
      unconnected_zero: isLlm ? mCount(llmZeroUnconn, llmZeroUnconn != null && nOk ? n : null) : mCount(null),
      raw_drc: mCount(rawDrcN, rawDrcN != null ? n : null),
      hard_gates: mCount(hardN, hardN != null ? n : null),
      drc_clean: mCount(hardN, hardN != null ? n : null),
      joint_pass: nOk ? mIntervalPct(row.joint_pass_interval, n) : mPct(null, null),
      joint_count: jDef == null ? mCount(null) : mCount(jDef, n),
      mean_len_mm: isLlm ? mCount(llmMeanLen, llmMeanLen != null ? llmRoutedN : null) : mCount(null),
      mean_vias: isLlm ? mCount(llmMeanVias, llmMeanVias != null ? llmRoutedN : null) : mCount(null),
      mean_cost_usd: mUsd(meanCost),
      api_tokens: isNum(row.api_tokens_used) ? mTok(row.api_tokens_used) : mTok(null),
      api_cost_usd: isNum(row.api_cost_offpeak_usd) ? mUsd(row.api_cost_offpeak_usd) : mUsd(null),
      mean_route_time_s: isLlm ? mSec(llmMeanTimeAll) : mSec(null),
      time_split: isLlm ? {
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
          ...canonList.map(makeCanonRowFromRec),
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
  if (Array.isArray(clean?.scenarios) && clean.scenarios.length && clean.solvers && typeof clean.solvers === 'object') {
    const ids = [
      ['physics_oracle', 'oracle', 'physics_oracle_reference'],
      ['freerouting', 'freerouting', 'freerouting_' + frVer],
      ['naive_unadapted', 'naive', 'naive_unadapted'],
      ['kct_negotiated', 'kct', 'kct_' + kctVer]
    ];
    const cleanShortIds = clean.scenarios.map(sc => parseVariantShortId(sc?.id));
    const cleanIdsValid = cleanShortIds.every(Boolean) && new Set(cleanShortIds).size === clean.scenarios.length;
    const cleanTier = validTier(clean.fab_tier);
    const rows = ids.map(([solver_id, key, name]) => {
      const stats = clean.solvers[name];
      const n = nonNegInt(stats?.n_tasks);
      const nValid = n != null && n > 0 && (d4N == null || n === d4N) && n === clean.scenarios.length && cleanIdsValid;
      const pass = nValid ? boundedInt(stats?.joint_pass_definite, n) : null;
      const hard = nValid ? boundedInt(stats?.hard_gate_pass_count, n) : null;
      const rawDrc = nValid ? boundedInt(stats?.kicad_raw_drc_pass_count, n) : null;
      const em = stats?.meta_audit_efdp || {};
      const eHardRaw = nonNegInt(em.drc_passed_n);
      const eHard = nValid && eHardRaw != null && eHardRaw <= n ? eHardRaw : null;
      const eFail = eHard != null ? boundedInt(em.efdp_failures_n, eHard) : null;
      const eInd = eHard != null ? boundedInt(em.efdp_indeterminate_n, eHard) : null;
      const eCountsValid = nValid && eHard != null && eFail != null && eInd != null && eFail + eInd <= eHard;
      let eRate = mPct(null, null);
      if (eCountsValid) {
        if (eHard === 0) eRate = mPct(null, 0);
        else {
          const iv = mIntervalPct(em.efdp_rate_interval, eHard);
          eRate = (iv.value != null || iv.lo != null) ? { ...iv, count: eInd === 0 ? eFail : null } : mPct(null, null);
        }
      }
      const costVals = clean.scenarios.map(sc => sc?.[key]?.estimated_cost_usd);
      const meanCost = nValid ? strictMean(costVals) : null;
      // D4-v0.3 JSON does not store per-board unconnected_count; keep null rather than inferring from rules.
      cleanEfdpRows.push({
        solver_id, track: 'D4c',
        hard_gates_passed: mCount(eCountsValid ? eHard : null),
        efdp_failures: mCount(eCountsValid ? eFail : null),
        indeterminate: mCount(eCountsValid ? eInd : null),
        rate: eRate,
        wilson: eCountsValid && eHard > 0 && eInd === 0 ? wilsonCI(eFail, eHard) : null
      });
      return {
        solver_id, fab_tier: cleanTier, repro_ref: 'D4c',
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
      cohort_valid: cleanIdsValid && (d4N == null || clean.scenarios.length === d4N),
      rows,
      variants: clean.scenarios.map(sc => {
        const id = parseVariantShortId(sc?.id);
        const vTier = validTier(sc?.fab_tier !== undefined ? sc.fab_tier : clean.fab_tier);
        const cells = Object.fromEntries(ids.map(([solver, key]) => {
          const entry = id ? sc?.[key] : null;
          const value = entry?.joint_passed;
          const m = typeof value === 'boolean' ? mPct(value ? 100 : 0, 1) : mCount(null);
          return [solver, { ...m, failed_rules: Array.isArray(entry?.failed_rules) ? entry.failed_rules : [], hard_gates_passed: typeof entry?.hard_gates_passed === 'boolean' ? entry.hard_gates_passed : null }];
        }));
        return { id, perturbation_key: id, fab_tier: vTier, cells };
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
      const hasRow = Boolean(histRow);
      const n = hasRow ? (nonNegInt(histRow.tasks_n) ?? d4N) : null;
      const jDef = hasRow && n != null ? boundedInt(histRow.joint_pass_definite, n) : null;
      const [hFail, hHard] = hasRow ? parseRatio(histRow.efdp_audit_counts) : [null, null];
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
        solver_id: hasRow ? solver_id : null,
        verification: hasRow ? verification : null,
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
    admitted: (Array.isArray(hoRaw.admitted_human_oracles) ? hoRaw.admitted_human_oracles : []).map(o => {
      const td = resolveTierAndDrill(o?.fab_tier, o?.min_drill_mm);
      return {
        id: typeof o?.id === 'string' && o.id.trim() ? o.id.trim() : null,
        name: typeof o?.name === 'string' && o.name.trim() ? o.name.trim() : null,
        repo_url: typeof o?.repo_url === 'string' ? o.repo_url.replace(/\.git$/, '') : '',
        commit: typeof o?.commit === 'string' ? o.commit : '',
        license: typeof o?.license === 'string' && o.license.trim() ? o.license.trim() : '—',
        pcb_relpath: typeof o?.pcb_relpath === 'string' ? o.pcb_relpath : '',
        fab_tier: td.fab_tier,
        copper_layers: intOrNull(o?.copper_layers),
        footprint_count: intOrNull(o?.footprint_count),
        ic_count: intOrNull(o?.ic_and_transistor_count),
        min_drill_mm: td.min_drill_mm,
        lt135_angle_violations: intOrNull(o?.lt135_angle_violations),
        schematic_parity_errors: intOrNull(o?.schematic_parity_errors)
      };
    }),
    near_miss: (Array.isArray(hoRaw.near_miss_candidates) ? hoRaw.near_miss_candidates : []).map(o => ({
      id: typeof o?.id === 'string' && o.id.trim() ? o.id.trim() : '—',
      repo_url: typeof o?.repo_url === 'string' ? o.repo_url.replace(/\.git$/, '') : '',
      license: typeof o?.license === 'string' && o.license.trim() ? o.license.trim() : '—',
      copper_layers: intOrNull(o?.copper_layers),
      footprint_count: intOrNull(o?.footprint_count),
      lt135_angle_violations: intOrNull(o?.lt135_angle_violations),
      rejection_reason: typeof o?.rejection_reason === 'string' ? o.rejection_reason : ''
    }))
  } : null;

  const variants = scList.map(sc => {
    const shortId = parseVariantShortId(sc?.scenario_id);
    const llmSc = shortId ? (sc?.pcbrouteagent_deepseek || llmScs.find(x => parseVariantShortId(x?.scenario_id) === shortId)) : null;
    const cell = obj => shortId && typeof obj?.joint_passed === 'boolean' ? mPct(obj.joint_passed ? 100 : 0, 1) : mCount(null);
    return {
      id: shortId,
      perturbation_key: shortId,
      fab_tier: validTier(sc?.fab_tier),
      cells: {
        physics_oracle: cell(sc?.physics_oracle),
        freerouting: cell(sc?.freerouting),
        naive_unadapted: cell(sc?.naive_unadapted),
        kct_negotiated: cell(sc?.kct_negotiated),
        ...(llm ? { pcbroute: cell(llmSc) } : {})
      }
    };
  });

  const makeEfdpRow = (id, track, row) => {
    const [fails, hard] = row ? parseRatio(row.efdp_audit_counts) : [null, null];
    const valid = Boolean(row) && fails != null && hard != null && fails <= hard;
    let rate = mPct(null, null);
    if (valid) {
      if (hard === 0) rate = mPct(null, 0);
      else {
        const iv = mIntervalPct(row.efdp_audit_rate_interval, hard);
        rate = (iv.value != null || iv.lo != null) ? { ...iv, count: fails } : mPct(null, null);
      }
    }
    return {
      solver_id: row ? id : null,
      track,
      hard_gates_passed: mCount(valid ? hard : null),
      efdp_failures: mCount(valid ? fails : null),
      indeterminate: mCount(valid ? 0 : null),
      rate,
      wilson: valid && hard > 0 && (rate.value != null || rate.lo != null) ? wilsonCI(fails, hard) : null
    };
  };

  const makeCanonEfdpRow = (id, canonRow) => {
    const hard = canonRow ? nonNegInt(canonRow.hard_gate_pass_count) : null;
    const fail = hard != null ? boundedInt(canonRow.efdp_failures_n, hard) : null;
    const indet = hard != null ? boundedInt(canonRow.efdp_indeterminate_n, hard) : null;
    const valid = Boolean(canonRow) && hard != null && fail != null && indet != null && fail + indet <= hard;
    let rate = mPct(null, null);
    if (valid) {
      if (hard === 0) rate = mPct(null, 0);
      else {
        const iv = mIntervalPct(canonRow.efdp_rate_interval, hard);
        rate = (iv.value != null || iv.lo != null) ? { ...iv, count: indet === 0 ? fail : null } : mPct(null, null);
      }
    }
    return {
      solver_id: canonRow ? id : null,
      track: 'D2',
      hard_gates_passed: mCount(valid ? hard : null),
      efdp_failures: mCount(valid ? fail : null),
      indeterminate: mCount(valid ? indet : null),
      rate,
      // Never compute or label a Wilson binomial CI when unannotated boards are present (indeterminate > 0).
      wilson: valid && hard > 0 && indet === 0 && (rate.value != null || rate.lo != null) ? wilsonCI(fail, hard) : null
    };
  };

  const d4Cases = [];
  for (const sc of scList) {
    const shortId = parseVariantShortId(sc?.scenario_id);
    if (!shortId) continue;
    for (const sk of ['freerouting', 'naive_unadapted']) {
      const entry = sc?.[sk];
      if (entry && entry.efdp_case === true) {
        d4Cases.push({
          case_id: `${shortId}-${sk}`,
          track_stage: 'D4 / L3',
          efdp: 'fail',
          root_cause_key: Array.isArray(entry.failed_rules) && entry.failed_rules.length ? causeKeyForRules(entry.failed_rules) : null,
          gate_status: typeof entry.drc_passed === 'boolean' ? (entry.drc_passed ? 'pass' : 'fail') : 'review',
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
  const rsiRecords = (Array.isArray(rsiPool) ? rsiPool : []).slice(0, 3).map(r => ({
    case_id: typeof r?.case_id === 'string' && r.case_id ? r.case_id : '—',
    stage: typeof r?.failure_stage === 'string' && r.failure_stage ? r.failure_stage : '—',
    original_label: Array.isArray(r?.root_cause_codes) && r.root_cause_codes.length ? r.root_cause_codes.join(' · ') : '—',
    current_status: typeof r?.candidate_status === 'string' && r.candidate_status ? r.candidate_status : '—',
    review_state: typeof r?.human_review_gate === 'string' && r.human_review_gate ? r.human_review_gate : '—',
    date: typeof r?.recorded_at_utc === 'string' && r.recorded_at_utc.length >= 10 ? r.recorded_at_utc.slice(0, 10) : '—'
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
  const mzSize = Array.isArray(mz.maze_design?.board_mm) && mz.maze_design.board_mm.length === 2 && mz.maze_design.board_mm.every(isNum) ? mz.maze_design.board_mm : null;
  const showcase = {
    title_key: 'maze',
    size_mm: mzSize,
    layers: 2,
    status: 'pending_bench_test',
    image: 'assets/img/maze_current_preview.png',
    shorts: mCount(0)
  };

  const reproSteps = [
    { command: `docker pull --platform linux/amd64 ${metaRaw.kicad_image || 'kicad/kicad@sha256:e638b79b0321f29395a5b783e94bb9f3c73303e8da15da27b8f5cb4b67a37729'}`, placeholder: false },
    { command: 'uv venv --python 3.12 .venv\nuv pip install --python .venv/bin/python -r requirements.lock.txt\nuv pip install --python .venv/bin/python --no-deps -e .\n.venv/bin/python -c "from pathlib import Path; from openpcb.router_inputs import prepare_inputs; prepare_inputs(Path.cwd(), fetch=True)"', placeholder: false },
    { command: '.venv/bin/python -m openpcb.routers --fetch-freerouting\n.venv/bin/python -m openpcb.routers --verify-freerouting\n.venv/bin/python scripts/03_judge_validation.py\n.venv/bin/python scripts/04_signature_counterfactual_v030.py\n.venv/bin/python scripts/08_human_oracle_funnel.py\n.venv/bin/python scripts/02_router_ceiling.py --fetch-inputs --output-json data/samples/repro_runs/02_router_ceiling.json', placeholder: false },
    { command: '.venv/bin/python -m unittest tests/test_reproduction.py tests/test_source_pilot.py tests/test_judge_v030.py -v\n.venv/bin/python tests/test_determinism_and_redlines.py', placeholder: false }
  ];
  reproSteps.forEach(s => { s.commandWin = s.command.replace(/\.venv\/bin\/python/g, '.venv\\Scripts\\python.exe'); });
  const repro = {
    toolchain: [
      { name: 'KiCad', version: kicadVer, note: 'tool1' },
      { name: 'Freerouting CLI', version: frVer, note: 'tool2' },
      { name: 'kct', version: kctVer, note: 'tool3' }
    ],
    steps: reproSteps,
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
    { ver: 'clVerS1', titleKey: 'clTitleS1', date: '2026-12-21', commit: '798d76d', key: 'cl_s1' },
    { ver: 'clVerBrand', titleKey: 'clTitleBrand', date: '2026-12-20', commit: '25e331b', key: 'cl_brand' },
    { ver: 'clVerBank', titleKey: 'clTitleBank', date: '2026-12-20', commit: '6dff933', key: 'cl_bank' },
    { ver: 'clVerV03', titleKey: 'clTitleV03', date: '2026-12-20', commit: '5a1297c', key: 'cl_v03' },
    { ver: 'clVerV01', titleKey: 'clTitleV01', date: '2026-12-19', commit: '0024ede', key: 'cl_v01' }
  ];

  // Site build date: the newer of the data snapshot and the latest published site change.
  const siteDate=changelog.map(x=>x.date).filter(d=>/^\d{4}-\d{2}-\d{2}$/.test(d)).sort().pop();
  if(siteDate&&siteDate>String(meta.build_date||''))meta.build_date=siteDate;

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
    if (!row.solver_id) continue;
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
  const scByShort = new Map(
    (Array.isArray(raw.signature_scenarios) ? raw.signature_scenarios : [])
      .map(s => [parseVariantShortId(s?.scenario_id), s])
      .filter(([k]) => Boolean(k))
  );
  const d4Reeval = raw.v0_3_0_historical_reevaluation?.d4_signature_counterfactual || {};
  const aggV030 = d4Reeval.aggregate_v0_3_0 || {};
  const flipsRaw = d4Reeval.score_flips_vs_v0_2_2?.per_board_flips;
  const flips = Array.isArray(flipsRaw) ? flipsRaw : [];
  const flipByKey = new Map(
    flips
      .map(f => {
        const sid = parseVariantShortId(f?.scenario);
        const solv = typeof f?.solver === 'string' && f.solver ? f.solver : null;
        return sid && solv ? [`${sid}-${solv}`, f] : null;
      })
      .filter(Boolean)
  );
  const syncedBoards = (Array.isArray(boards) ? boards : []).map(b => {
    const parts = typeof b?.id === 'string' ? b.id.split('-') : [];
    const shortId = parts[0] || '', solverKey = parts.slice(1).join('-');
    const sc = scByShort.get(shortId);
    const live = sc && solverKey ? sc[solverKey] : null;
    const st = { ...(b?.stats || {}) };
    if (st.route_time_s && typeof st.route_time_s === 'object') {
      st.route_time_s = mSec(st.route_time_s.placeholder ? null : (isNum(st.route_time_s.value) ? st.route_time_s.value : null));
    }
    const rawTier = live?.fab_tier !== undefined ? live.fab_tier : (sc?.fab_tier !== undefined ? sc.fab_tier : st.fab_tier);
    const hasDrillObj = Boolean(st.min_drill_mm && typeof st.min_drill_mm === 'object');
    const rawDrill = hasDrillObj ? st.min_drill_mm.value : null;
    const td = resolveTierAndDrill(rawTier, rawDrill);
    st.fab_tier = td.fab_tier;
    if (!hasDrillObj || td.mismatch) st.min_drill_mm = mCount(null);
    if (live) {
      st.electrical = typeof live.electrical_passed === 'boolean' || live.electrical_passed === null ? live.electrical_passed : null;
      st.rules = Array.isArray(live.failed_rules) ? live.failed_rules : [];
      if (isNum(live.cost_usd)) st.bom_cost_usd = mUsd(live.cost_usd);
      st.joint_pass = typeof live.joint_passed === 'boolean' ? mPct(live.joint_passed ? 100 : 0, 1) : mCount(null);
      st.efdp_status = typeof live.efdp_case === 'boolean' && typeof live.drc_passed === 'boolean'
        ? (live.efdp_case ? 'fail' : (live.drc_passed ? 'ok' : 'outside'))
        : 'review';
    }
    const fl = shortId && solverKey ? flipByKey.get(`${shortId}-${solverKey}`) : undefined;
    const agg = solverKey ? aggV030[solverKey] : null;
    let v030_reeval;
    if (fl !== undefined) {
      const hg = typeof fl?.v030_hard_gate === 'boolean' ? fl.v030_hard_gate : null;
      const jp = typeof fl?.v030_joint === 'boolean' ? fl.v030_joint : null;
      v030_reeval = {
        hard_gate: hg,
        joint_passed: hg !== null && jp !== null ? jp : null,
        failed_rules: hg !== null && jp !== null && Array.isArray(fl?.v030_failed_rules) ? fl.v030_failed_rules : []
      };
    } else if (
      live && live.drc_passed === false && live.joint_passed === false &&
      agg && nonNegInt(agg.n_tasks) != null && agg.n_tasks > 0 &&
      agg.hard_gate_pass_count === 0 && agg.joint_fail_definite === agg.n_tasks
    ) {
      // Unflipped 0/5 -> 0/5 board explicitly verified by aggregate_v0_3_0 cohort totals.
      v030_reeval = { hard_gate: false, joint_passed: false, failed_rules: Array.isArray(st.rules) ? st.rules : [] };
    } else {
      // Never default missing/incomplete re-evaluation verdicts to false ("Fail").
      v030_reeval = { hard_gate: null, joint_passed: null, failed_rules: [] };
    }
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
// Fail-closed adapter for the public continuous metrics feed (via count / total trace length /
// per-net breakdown). Invalid entries are dropped individually; never fabricates a value.
function sanitizeContinuousMetrics(raw){
  if(!raw||typeof raw!=='object'||raw.schema!=='nutpcb.continuous-metrics/1')return null;
  if(!raw.tasks||typeof raw.tasks!=='object'||Array.isArray(raw.tasks))return null;
  const tasks={};
  for(const [id,v] of Object.entries(raw.tasks)){
    if(!/^[a-z0-9-]+$/.test(id)||!v||typeof v!=='object')continue;
    const via=v.via_count, len=v.total_trace_length_mm, trk=v.track_count;
    if(!Number.isSafeInteger(via)||via<0)continue;
    if(typeof len!=='number'||!Number.isFinite(len)||len<0)continue;
    if(!Number.isSafeInteger(trk)||trk<0)continue;
    const byNet={};
    if(v.by_net&&typeof v.by_net==='object'&&!Array.isArray(v.by_net)){
      for(const [net,b] of Object.entries(v.by_net)){
        if(!b||typeof b!=='object')continue;
        const bl=b.length_mm,bv=b.via_count,bt=b.track_count;
        if(typeof bl!=='number'||!Number.isFinite(bl)||bl<0)continue;
        if(!Number.isSafeInteger(bv)||bv<0||!Number.isSafeInteger(bt)||bt<0)continue;
        byNet[net]={length_mm:bl,via_count:bv,track_count:bt};
      }
    }
    tasks[id]={via_count:via,total_trace_length_mm:len,track_count:trk,by_net:byNet,hard_gate:false};
  }
  return {schema:raw.schema,hard_gate:false,tasks};
}
// Independent sandbox runs. Do not fill missing observations from historical pass/fail fields.
function sanitizeDrcMatrix(report){
  if(report?.schema!=='nutpcb.drc-matrix/1'||!Array.isArray(report.rows))return null;
  const count=v=>Number.isSafeInteger(v)&&v>=0;
  const rows=report.rows.filter(r=>r&&typeof r.task_id==='string'&&/^[a-z0-9-]+$/.test(r.task_id)).map(r=>{
    const valid=count(r.error_count)&&count(r.reference_pad_count)&&r.reference_pad_count>0&&
      r.errors_per_pad===r.error_count/r.reference_pad_count;
    return {id:r.task_id, errors:valid?r.error_count:null, pads:valid?r.reference_pad_count:null,
      ratio:valid?r.errors_per_pad:null, opens:count(r.unconnected_count)?r.unconnected_count:null};
  });
  return {rows, solver:typeof report.solver==='string'?report.solver:'—',
    kicad:typeof report.kicad_version==='string'?report.kicad_version:'—'};
}
function sanitizeRoutingExperiments(feed,catalog){
  if(feed?.schema!=='nutpcb.routing-experiments/1'||!Array.isArray(feed.runs)||!catalog?.length)return [];
  if(!Array.isArray(feed.task_ids)||!feed.task_ids.length)return [];
  const known=new Set(catalog.map(task=>task.id));
  const expected=new Set(feed.task_ids);
  if(expected.size!==feed.task_ids.length||[...expected].some(id=>!known.has(id)))return [];
  const result=[];
  for(const entry of feed.runs){
    if(!['step5','freerouting'].includes(entry?.id)||result.some(run=>run.id===entry.id))continue;
    if(!Array.isArray(entry.tasks)||entry.tasks.length!==expected.size)continue;
    const ids=new Set(entry.tasks.map(task=>task?.task_id));
    if(ids.size!==expected.size||[...ids].some(id=>!expected.has(id)))continue;
    result.push(aggregateRoutingRun(entry));
  }
  return result;
}
function aggregateRoutingRun(entry){
  const validNumber=(v,max=Infinity)=>Number.isFinite(v)&&v>=0&&v<=max?v:null;
  const validText=v=>typeof v==='string'&&v.trim()?v.trim():null;
  const tasks=entry.tasks.map(task=>{
    const failure=task.drill_failure;
    const drill=task.passed===false&&['fabrication','project'].includes(failure?.scope)
      &&validNumber(failure.measured_mm)!==null&&validNumber(failure.minimum_mm)!==null
      &&failure.minimum_mm>failure.measured_mm
      ?{scope:failure.scope,measured:failure.measured_mm,minimum:failure.minimum_mm}:null;
    return {
      id:task.task_id,pass:typeof task.passed==='boolean'?task.passed:null,
      errors:nonNegInt(task.drc_errors),opens:nonNegInt(task.unconnected),length:validNumber(task.length_mm),
      vias:nonNegInt(task.vias),craft:validNumber(task.craft,100),seconds:validNumber(task.seconds),drill
    };
  });
  const sum=k=>tasks.every(task=>task[k]!=null)?tasks.reduce((acc,task)=>acc+task[k],0):null;
  const pass=tasks.every(task=>task.pass!=null)?tasks.filter(task=>task.pass).length:null;
  const craft=sum('craft');
  return {
    tool_usage:entry.tool_usage,method_type:entry.method_type,
    id:entry.id,harness:validText(entry.harness),harnessReported:validText(entry.harness_reported),
    judge:validText(entry.judge_version),kicad:validText(entry.kicad_version),
    tokens:nonNegInt(entry.tokens),recomputed:entry.recomputed===true,tasks,
    pass,errors:sum('errors'),opens:sum('opens'),length:sum('length'),vias:sum('vias'),
    craft:craft===null?null:craft/tasks.length,seconds:sum('seconds')
  };
}

// Display only. These compatibility replays never enter routingExperiments or the matrix.
function localBoardRuns(feed,catalog){
  if(feed?.schema!=='nutpcb.local-boards/1'||feed.ranked!==false||feed.kicad_version!=='10.0.8'
     ||!Array.isArray(feed.runs)||!Array.isArray(catalog)||catalog.length!==9)return [];
  const expected=new Set(catalog.map(t=>t?.id));
  if(expected.size!==9||[...expected].some(id=>typeof id!=='string'||!id))return [];
  const runs=[];
  for(const model of ['gemini-4-neon','MiniMax-M4']){
    const matches=feed.runs.filter(run=>run?.model===model);
    if(matches.length!==1)continue;
    const entry=matches[0];
    if(entry.tool_usage!=='script'||!Array.isArray(entry.tasks)||entry.tasks.length!==expected.size)continue;
    const ids=new Set(entry.tasks.map(row=>row?.task_id));
    if(ids.size!==expected.size||[...ids].some(id=>!expected.has(id)))continue;
    const run=aggregateRoutingRun({id:model,tool_usage:entry.tool_usage,tasks:entry.tasks});
    if(run.tasks.some(row=>row.pass===true&&(row.errors!==0||row.opens!==0)))run.pass=null;
    runs.push(run);
  }
  return runs;
}
// A regrade of one frozen submission, never a second attempt or an extra denominator.
function officialRun(feed,catalog,id){
  const pin={
    astra:['f29b1886715d4bd5a653e5b69de9c505','gpt-6.3-astra','v0.4.1','v0.4.2'],
    sol:['40e92ce0d97a4d7a96617cba30cb0884','gpt-6.2-sol','v0.4.2','v0.4.3']
  }[id];
  if(!pin||feed?.source_run_id!==pin[0]||feed.model?.full_name!==pin[1]
     ||(id==='sol'&&feed.rejudge_run_id!=='beb57c5841735acf81f66d7946d2bf0d')
     ||feed.previous_judge!=='electrical-judge-'+pin[2]||feed.judge_version!=='electrical-judge-'+pin[3]
     ||feed.kicad_version!=='9.0.9'||!Array.isArray(catalog)||catalog.length!==9
     ||!Array.isArray(feed.tasks)||feed.tasks.length!==catalog.length)return [];
  const run=verifiedRoutingRun(feed,catalog,id);
  if(!run||!feed.tasks.every(t=>['PASS','FAIL'].includes(t.previous)))return [];
  run.previousPass=feed.tasks.filter(row=>row.previous==='PASS').length;
  return [run];
}

// Original submissions and regrades must both match the complete, stripped input set.
function verifiedRoutingRun(feed,catalog,id){
  const expected=new Map(catalog.map(task=>[task?.id,task?.stripped_sha256]));
  const hash=value=>typeof value==='string'&&/^[a-f0-9]{64}$/.test(value);
  const tasks=[];
  for(const row of feed.tasks){
    const gates=row?.gates;
    if(!hash(row?.input_sha256)||expected.get(row.task_id)!==row.input_sha256
       ||!hash(row.candidate_sha256)||!hash(row.reference_sha256)||row.recompute_match!==true
       ||!['PASS','FAIL'].includes(row.status)
       ||gates?.l3_electrical_proxy!=='INDETERMINATE'||gates.l4_hardware_spot_check!=='NOT_EXECUTED_IN_V0_SIM_ONLY'
       ||nonNegInt(row.drc_errors)==null||nonNegInt(row.unconnected)==null
       ||gates.kicad_raw_drc_passed!==(row.drc_errors===0&&row.unconnected===0)
       ||typeof gates.l1_integrity_passed!=='boolean'||typeof gates.l2_fab_rules_passed!=='boolean')return null;
    const passed=gates.kicad_raw_drc_passed&&gates.l1_integrity_passed&&gates.l2_fab_rules_passed;
    if(passed!==(row.status==='PASS'))return null;
    expected.delete(row.task_id);
    tasks.push({...row,passed});
  }
  return aggregateRoutingRun({...feed,id,tasks,recomputed:true,harness:feed.harness?.name});
}

// Each cohort has its own receipts and denominator. Only S1 enters the sortable runs.
function sol56Cohort(feed,catalog,cohort){
  const main=cohort==='s1';
  const runId=main?'2c458eb4fdd14005934fec5b016d5035':'90ddf7cc76cf49a1b69f635531de227a';
  if(feed?.run_id!==runId||feed.cohort!==cohort||feed.model?.full_name!=='gpt-5.6-sol'
     ||feed.model.version!==feed.model.full_name||feed.model.thinking_mode!=='medium'
     ||feed.judge_version!=='electrical-judge-v0.4.3'||feed.kicad_version!=='9.0.9'
     ||feed.timing?.timeout_s!==3600||!Array.isArray(catalog)||catalog.length!==(main?9:12)
     ||!Array.isArray(feed.tasks)||feed.tasks.length!==catalog.length)return null;
  const run=verifiedRoutingRun(feed,catalog,'sol56');
  if(!run)return null;
  const receipts=feed.tasks;
  if(!main&&catalog.some(task=>task.reference_sha256!==receipts.find(t=>t.task_id===task.id)?.reference_sha256))return null;
  const validUSD=x=>Number.isFinite(x)&&x>=0;
  const cost=receipts.reduce((s,t)=>s+(validUSD(t.estimated_usd)?Math.round(t.estimated_usd*1e8):NaN),0);
  run.usd=validUSD(feed.estimated_usd)&&Number.isSafeInteger(cost)&&cost/1e8===feed.estimated_usd?feed.estimated_usd:null;
  if(!receipts.every(t=>nonNegInt(t.tokens)!=null)||receipts.reduce((s,t)=>s+t.tokens,0)!==run.tokens)run.tokens=null;
  run.tasks.forEach((task,i)=>{
    const row=receipts[i],f=row.width_failure;
    if(!task.pass&&row.gates.l2_fab_rules_passed===false&&f?.rule_id==='L2_FAB_MIN_TRACK'
       &&f.status==='FAIL'&&f.unit==='mm'&&Number.isFinite(f.measured)&&f.measured>=0
       &&Number.isFinite(f.limit)&&f.measured<f.limit)task.width={measured:f.measured,limit:f.limit};
  });
  return run;
}

// Keep the frozen S1 feed independent of the new, project-minimum DSN replay.
function alignedRoutingRun(feed,catalog){
  if(feed?.schema!=='nutpcb.freerouting_project_minima/1'||feed.dsn_policy!=='project-default-floors-v1'
     ||!catalog?.length||feed.n_tasks!==catalog.length||!Array.isArray(feed.tasks)
     ||feed.tasks.length!==catalog.length||feed.router!=='2.6.0'||feed.kicad_version!=='9.0.9'
     ||feed.judge_version!=='electrical-judge-v0.4.1'||feed.budget?.threads!==1
     ||feed.budget.max_passes!==15||feed.budget.timeout_s!==45)return [];
  const entries=new Map(catalog.map(e=>[e.id,e.stripped_sha256]));
  const hashes=v=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
  const tasks=[];
  for(const row of feed.tasks){
    const d=row?.dsn;
    if(row?.status!=='OK'||d?.policy!==feed.dsn_policy||!hashes(row.input_sha256)
       ||row.input_sha256!==entries.get(row.id)||!hashes(d.sha256)||!hashes(row.routed_sha256))return [];
    const after=d.exported_nm, floors=d.floors_nm;
    for(const [k,min] of [['track_width','min_track_width'],['via_diameter','min_via_diameter'],['via_drill','min_through_hole_diameter']]){
      if(![after?.[k],d.before_nm?.[k],floors?.[min]].every(v=>Number.isSafeInteger(v)&&v>=0)
         ||after[k]<=0||after[k]<Math.max(d.before_nm[k],floors[min]))return [];
    }
    if(!Number.isSafeInteger(floors.min_via_annular_width)||floors.min_via_annular_width<0
       ||after.via_diameter<=after.via_drill
       ||after.via_diameter-after.via_drill<2*floors.min_via_annular_width)return [];
    if(![row.l1,row.l2].every(v=>v==='PASS'||v==='FAIL')||row.hard!==(row.l1==='PASS'&&row.l2==='PASS')
       ||typeof row.raw_drc!=='boolean'||(row.hard&&!row.raw_drc)
       ||(row.raw_drc&&(row.drc_errors>0||row.opens>0)))return [];
    tasks.push({task_id:row.id,passed:row.hard,drc_errors:row.drc_errors,unconnected:row.opens,
      length_mm:row.length_mm,vias:row.vias,seconds:row.route_seconds,craft:row.craft});
  }
  const run={id:'freerouting',judge_version:feed.judge_version,kicad_version:feed.kicad_version,tokens:0,tasks};
  const [clean]=sanitizeRoutingExperiments({schema:'nutpcb.routing-experiments/1',
    task_ids:catalog.map(e=>e.id),runs:[run]},catalog);
  return clean?[{...clean,id:'freerouting-aligned'}]:[];
}

async function loadSite() {
  const primary=fetchJson(cfg.DATA_URL);
  const cards=(page==='challenges'||page==='task')?fetchJson('./data/task-cards.json').catch(()=>null):null;
  const extension=['challenges','leaderboard','changelog'].includes(page)?fetchJson('./data/routing-extension.json').catch(()=>null):null;
  const usesCatalog=page==='index'||page==='challenges'||page==='data'||page==='leaderboard'||page==='task'||page==='changelog';
  const catalog=usesCatalog?fetchJson('./data/routing-tasks.json').catch(()=>null):null;
  const continuous=(page==='task'||page==='changelog')?fetchJson('./data/continuous-metrics.json').catch(()=>null):null;
  const needBoards=page==='changelog';
  const boards=needBoards?loadBoards().catch(()=>[]):[];
  const drcMatrix=(needBoards||page==='leaderboard')?fetchJson('./data/benchmark-drc.json').catch(()=>null):null;
  const experiments=(page==='leaderboard'||page==='changelog')?fetchJson('./data/routing-experiments.json').catch(()=>null):null;
  const local=page==='leaderboard'?fetchJson('./data/neon-m4-local.json').catch(()=>null):null;
  const sol56=experiments?fetchJson('./data/gpt56-sol.json').catch(()=>null):null;
  const sol=experiments?fetchJson('./data/sol-rejudge.json').catch(()=>null):null;
  const astra=experiments?fetchJson('./data/astra-rejudge.json').catch(()=>null):null;
  const aligned=experiments?fetchJson('./data/freerouting-project-minima.json').catch(()=>null):null;
  const tiers=needBoards?fetchJson('./data/s1-tiers.json').catch(()=>null):null;
  D=adaptFromDataJson(await primary);
  if(extension){
    const extra=await extension;
    D.routingExtension=extra?.schema==='routing-extension/1'&&Array.isArray(extra.tasks)?extra.tasks:[];
  }
  if(catalog){
    const data=await catalog;
    D.routingTasks=data?.schema==='routing-v1'&&Array.isArray(data.tasks)?data.tasks:[];
  } else if(usesCatalog){
    D.routingTasks=[];
  }
  if(cards){
    const feed=await cards;
    if(feed?.schema==='nutpcb.task-cards/1'){
      for(const entry of [...D.routingTasks,...(D.routingExtension||[])]){
        if(entry?.id&&Object.hasOwn(feed.cards||{},entry.id))entry.task_card=feed.cards[entry.id];
      }
    }
  }
  if(continuous){
    D.continuousMetrics=sanitizeContinuousMetrics(await continuous);
  } else if(usesCatalog){
    D.continuousMetrics=null;
  }
  if(experiments){
    D.routingExperiments=sanitizeRoutingExperiments(await experiments,D.routingTasks);
    const feed=await sol56;
    const main=sol56Cohort(feed?.s1,D.routingTasks,'s1');
    if(main)main.extension=sol56Cohort(feed?.extension,D.routingExtension,'extension');
    D.routingExperiments.unshift(...officialRun(await astra,D.routingTasks,'astra'),
      ...officialRun(await sol,D.routingTasks,'sol'),...(main?[main]:[]));
    const position=D.routingExperiments.findIndex(r=>r.id==='freerouting');
    D.routingExperiments.splice(position<0?D.routingExperiments.length:position,0,...alignedRoutingRun(await aligned,D.routingTasks));
  }
  if(local)D.localBoardRuns=localBoardRuns(await local,D.routingTasks);
  if(drcMatrix)D.drcMatrix=sanitizeDrcMatrix(await drcMatrix);
  if(needBoards){
    const rawBoards=await boards;
    enrichLeaderboardFromBoards(D,rawBoards);
    const rawTiers=await tiers;
    D.s1Tiers=rawTiers&&rawTiers.schema==='s1-tiers-v1'&&Array.isArray(rawTiers.difficulties)&&rawTiers.rows&&typeof rawTiers.rows==='object'?rawTiers:null;
  }
  document.dispatchEvent(new CustomEvent('opb:data-ready',{detail:D}));
}
