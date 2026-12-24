# NutPCB public routing run protocol

Starting point: the frozen routing catalog at main 715c968. The runner reads each task's upstream commit and file hashes, recomputes the reference manifest, and compares the deterministically stripped PCB with the catalog digest. Cache only the upstream Git objects.

Each task launches a fresh solver process tree and container. The solver sees its read-only project and task instruction in /task, a new writable /output, and an empty temporary HOME. A harness must start a new conversation from /task/task.json and put transient state in /tmp. Only /output/design.kicad_pcb crosses into scoring. It must be a bounded regular file. Score JSON, edited project rules and other solver artifacts have no role in scoring. A separate trusted container reads the candidate with the original project siblings and a pinned v0.4 manifest. With --verify-twice, a second clean scoring container recomputes the verdict and compares the full JSON excluding the DRC runtime.

The runner uses locally installed Linux/amd64 images and records their content IDs. Both containers run offline with a read-only root, fresh temporary space, resource limits and no Docker socket. The current entry point supports local or self-contained solvers. It has no hosted model API adapter. Use a normal non-root account and a Docker-shared folder for --scratch on desktop platforms.

## Build and run the two-task probe

Python 3.12+ with the repository dependencies and jsonschema is required on the host. Use the judge Dockerfile and base from this checkout. Do the wheel download once on the host. Building the image uses those hash-pinned wheels offline. The image verifies KiCad at build time, and the worker verifies it before any board evaluation.

~~~sh
python3 -m pip download --require-hashes --only-binary=:all: --no-deps \
  --platform manylinux2014_x86_64 --python-version 3.11 \
  --dest runtime/wheels -r runtime/judge-wheels.txt
docker build --platform linux/amd64 --network none -f runtime/Dockerfile.judge -t nutpcb-judge:kicad-9.0.9 .
docker build --platform linux/amd64 --network none -f runtime/Dockerfile.probe -t nutpcb-solver-probe:kicad-9.0.9 .
python3 scripts/15_run_benchmark.py --config runtime/probe-config.json \
  --judge-image nutpcb-judge:kicad-9.0.9 --cache "$HOME/.cache/nutpcb/git" \
  --output sandbox-probe.json --matrix-output sandbox-matrix.json --verify-twice \
  temperature-display solar-sensor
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

KiCad 9.0.9 matches the public routing catalog’s pinned environment and the strict DRC policy at the baseline. The Jindong comparison environment uses [KiCad 10.0.4](https://www.kicad.org/blog/2026/06/KiCad-10.0.4-Release/), a different major version. Compare only after both sides are rerun under the same version and rules. Freerouting remains pinned at 2.6.0 in the repository registry. The probe makes zero model calls and does not invoke a router.
