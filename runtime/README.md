# NutPCB public routing run protocol

Starting point: the frozen routing catalog at main 715c968. The runner reads each task's upstream commit and file hashes, recomputes the reference manifest, and compares the deterministically stripped PCB with the catalog digest. Cache only the upstream Git objects.

Each task launches a fresh solver process tree and container. The solver sees its read-only project and task instruction in /task, a new writable /output, and an empty temporary HOME. A harness must start a new conversation from /task/task.json and put transient state in /tmp. Only /output/design.kicad_pcb crosses into scoring. It must be a bounded regular file. Score JSON, edited project rules and other solver artifacts have no role in scoring. A separate trusted container reads the candidate with the original project siblings and a pinned v0.4 manifest. With --verify-twice, a second clean scoring container recomputes the verdict and compares the full JSON excluding the DRC runtime.

The runner uses locally installed Linux/amd64 images and records their content IDs. Both containers run offline with a read-only root, fresh temporary space, resource limits and no Docker socket. The default entry point supports local or self-contained solvers. Public tasks can also use the separate [hosted Responses bridge](hosted-responses.md). Use a normal non-root account and a Docker-shared folder for --scratch on desktop platforms.

## Build and run the two-task probe

Python 3.12+ with the repository dependencies and jsonschema is required on the host. Use the judge Dockerfile and base from this checkout. Stage wheels and the Linux x64 Freerouting CLI once on the host. The download helper checks the release archive and extracted binary against [the registry](../openpcb/versions.py). The dedicated staging directory keeps the host router intact. Both builds run offline with the pinned KiCad base already cached. The image verifies KiCad at build time, and the worker verifies it before any board evaluation.

~~~sh
python3 -m pip download --require-hashes --only-binary=:all: --no-deps \
  --platform manylinux2014_x86_64 --python-version 3.11 \
  --dest runtime/wheels -r runtime/judge-wheels.txt
docker build --platform linux/amd64 --network none -f runtime/Dockerfile.judge -t nutpcb-judge:kicad-9.0.9 .
python3 -c 'from pathlib import Path; from openpcb.routers import fetch_freerouting_cli; fetch_freerouting_cli(Path("runtime/freerouting"), "linux-x64")'
docker build --platform linux/amd64 --network none --provenance=false \
  --build-arg SOURCE_DATE_EPOCH=0 --output type=image,rewrite-timestamp=true,unpack=false \
  -f runtime/Dockerfile.probe -t nutpcb-solver-probe:kicad-9.0.9-fr-2.6.0 .
python3 scripts/15_run_benchmark.py --config runtime/probe-config.json \
  --judge-image nutpcb-judge:kicad-9.0.9 --cache "$HOME/.cache/nutpcb/git" \
  --output sandbox-probe.json --matrix-output sandbox-matrix.json --verify-twice \
  temperature-display solar-sensor
~~~

The probe v2 reader expects `max_task_retries`. Rebuild the solver before
using a new export. Its normalized image ID is pinned by `REFERENCE_DIGEST`.
The frozen probe v1 image remains associated with its original runs.
The solver build checks the installed binary SHA-256 again. The reference build uses
Docker BuildKit with the local image store and normalized layer timestamps.
For a local build without timestamp rewriting, omit the `--output` option.
The local image ID may differ. The runner always records the actual ID.
Verify the CLI without network access using

~~~sh
docker run --rm --platform linux/amd64 --network none --hostname localhost \
  --entrypoint freerouting-cli nutpcb-solver-probe:kicad-9.0.9-fr-2.6.0 --help
~~~

The probe asserts an empty temporary HOME and output folder, no judge mount and a read-only input. It leaves markers to detect reuse on the next task and returns the unrouted board alongside a deliberately false self-reported grade. Acceptance requires two produced boards with candidate SHA-256 equal to the stripped input SHA-256, two independent DRC rechecks per board that agree, and real unconnected items despite the self-reported pass.

## Reporting fields

| Field | Meaning |
|---|---|
| solver.model | Full model name, provider/build version and thinking mode. Use null for the classical or no-model probe |
| solver.harness and solver.tools | Declared harness name and version plus each tool name and version. Record Freerouting 2.6.0 as a solver tool only if that run used it |
| task_count | Count of distinct requested tasks. Rows include attempts with failed solves, timeouts and missing output |
| solver_wall_s | Host monotonic wall time around the solver container invocation, including startup, excluding task preparation, cleanup and grading. judge_wall_s is the first independent scoring invocation |
| environment | Scoring image content ID, KiCad base digest, KiCad and judge versions, plus the Freerouting reference version |
| continuous_metrics.drc | KiCad severity-error entries in violations, frozen task pad count, and the quotient. Opens, warnings and schematic parity stay separate. Missing DRC evidence gives null. Errors per pad can exceed 1 |

The result follows [benchmark-run.schema.json](../schemas/benchmark-run.schema.json). Model, harness and tool declarations come from the run operator. Grade evidence comes from the independent worker. The optional matrix export projects verified DRC metrics only.

KiCad 9.0.9 matches the public routing catalog’s pinned environment and the strict DRC policy at the baseline. The Jindong comparison environment uses [KiCad 10.0.4](https://www.kicad.org/blog/2026/06/KiCad-10.0.4-Release/), a different major version. Compare only after both sides are rerun under the same version and rules. Freerouting remains pinned at 2.6.0 in the repository registry. The probe makes zero model calls. It checks the CLI help banner and performs no routing.

## Solver environment and method disclosure

The routing prompt is now `nutpcb.routing-prompt/2`. The routing task schema,
task version, scoring thresholds and ranking are unchanged. Use a new export
directory when regenerating an older task bundle.

- **Standalone exports** describe a reference build of the linux/amd64 solver
  with KiCad 9.0.9 and Freerouting 2.6.0. Its recorded digest identifies the
  reference build. The 3,600 s ceiling comes from the public schema. An exported
  directory does not run a timer.
- **Timed runs** resolve the solver image once, then inspect its immutable Docker
  content ID in isolated containers with no task mounts. The runner probes KiCad
  CLI, Python 3, pcbnew, selected importable Python libraries and the Freerouting
  CLI help banner. A custom image can omit any of them. This is a list of known
  probes, not an exhaustive inventory of the filesystem. The standard solver includes
  `/usr/local/bin/freerouting-cli`. The bare KiCad base omits it.
  The judge's reference version and host installations never populate the solver inventory.
- Each task's `environment` and the result's `solver.task_environment` describe
  the same solver profile. It includes image reference and digest, platform,
  versions, network policy, budgets and prompt version. Existing result fields
  `solver.tools` and `environment` still describe declared use and scoring
  infrastructure respectively.
- The runner starts the solver once per task. `max_task_retries: 0` forbids
  restarting the entire task. Frozen records use `max_retries` for the same
  limit. New configs must use the new field. A [hosted API retry](hosted-responses.md#limits-and-retries)
  reuses the same task, context and clock. The judge provides zero live feedback
  rounds. `timeout_s` covers solver startup and execution. A timeout or nonzero
  exit ends the attempt. Scoring twice only verifies the result. Local checks,
  scripts, method switches and retries inside the solver are allowed within
  the same budget. Network access and new downloads are disabled.
- A model harness can specify an integer `max_tokens` per task. The harness must
  enforce and document this limit. Docker cannot count private model calls.
  Null means no token cap was configured. The no-model probe uses zero tokens.
  No historical run is retroactively assigned these controls.

Use `tool_usage` and `method_type` in the solver config to disclose the approach.
Both default to `unknown`. A preinstalled tool that was never invoked does not
count. Classify ordinary invocation or format conversion as `tool`, a solver's
own routing script as `script`, and a combination of both routing approaches
as `mixed`. The method type is `standard`, `custom_router`, `custom_planner`,
`custom_workflow` or `unknown`. The public table displays these annotations
without changing rank or creating another track. The historical Step-5 label
reflects recorded Freerouting runs and SES artifacts on all nine boards.
It makes no claim about unlogged scripting in that run.

To verify the reference inventory and a rebuilt solver probe, run

~~~sh
NUTPCB_SOLVER_IMAGE=nutpcb-solver-probe:kicad-9.0.9-fr-2.6.0 python3 -m unittest discover -s tests -p test_solver_environment.py
~~~
