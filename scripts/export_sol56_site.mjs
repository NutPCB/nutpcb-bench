// Run from the repository root. Keep the full reports and receipts outside the Pages payload.
import {readFileSync,writeFileSync} from 'node:fs';
import assert from 'node:assert/strict';

function project(cohort){
  const read=name=>JSON.parse(readFileSync(`reports/gpt56-sol-${cohort}/${name}.json`,'utf8'));
  const run=read('benchmark-run'), usage=read('usage');
  const {run_id,solver,environment,timing}=run;
  assert.equal(usage.run_id,run_id);
  assert.equal(usage.model,solver.model.full_name);
  assert.equal(usage.cohort,cohort);
  assert.equal(run.task_count,run.tasks.length);
  assert.deepEqual(usage.tasks.map(t=>t.task_id),run.tasks.map(t=>t.task_id));
  const tasks=run.tasks.map((t,i)=>{
    const bill=usage.tasks[i], v=t.verdict;
    assert.equal(t.solver_status,'PRODUCED');
    assert.equal(t.judge_status,'COMPLETED');
    assert.equal(t.recompute_match,true);
    assert.equal(v.task_id,t.task_id);
    assert.equal(v.judge_version,environment.judge_version);
    const width=v.findings.find(f=>f.status==='FAIL'&&f.rule_id==='L2_FAB_MIN_TRACK');
    return {
      task_id:t.task_id,input_sha256:t.input_sha256,reference_sha256:bill.reference_sha256,
      candidate_sha256:t.candidate_sha256,recompute_match:t.recompute_match,
      status:v.hard_gates_status,gates:v.gates,drc_errors:v.drc_summary.error_count,
      unconnected:v.drc_summary.unconnected_count,length_mm:v.routing_metrics.total_trace_length_mm,
      vias:v.routing_metrics.via_count,craft:v.craft.track_angle.score_100,seconds:t.solver_wall_s,
      tokens:bill.total_tokens,estimated_usd:bill.estimated_usd,
      ...(width?{width_failure:width}:{})
    };
  });
  return {cohort,run_id,model:solver.model,harness:solver.harness,tool_usage:solver.tool_usage,
    judge_version:environment.judge_version,kicad_version:environment.kicad_version,
    timing,tokens:usage.tokens,estimated_usd:usage.estimated_usd,tasks};
}

const feed={s1:project('s1'),extension:project('extension')};
const file='docs/data/gpt56-sol.json';
if(process.argv.includes('--check'))assert.deepEqual(JSON.parse(readFileSync(file,'utf8')),feed);
else writeFileSync(file,JSON.stringify(feed,null,2)+'\n');
