"""Single-task routing run using an offline solver and a host-side Responses bridge."""
import argparse
import hashlib
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from openpcb.solver_environment import reference_environment
from runtime.responses_shell import tool, worker
from runtime.responses_transport import alarm, request

runner = importlib.import_module("scripts.15_run_benchmark")
DEFAULT_MODEL = "gpt-6.3-astra"
MODELS = ("gpt-5.6-sol", "gpt-6.2-astra", "gpt-6.2-sol", DEFAULT_MODEL)
SOLVER = "nutpcb-solver-probe:kicad-9.0.9-fr-2.6.0"
COMMAND = ["python3", "-u", "-c", worker]


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Bridge:
    def __init__(self, folder, key, *, model=DEFAULT_MODEL, cohort="s1"):
        if model not in MODELS or cohort not in ("s1", "extension"):
            raise ValueError("Invalid model or cohort")
        self.model = model
        self.cohort = cohort
        self.folder = folder
        self.key = key
        self.started = None

    def append(self, path, record):
        with (self.folder / path).open("a", encoding="utf8") as stream:
            print(json.dumps(record, allow_nan=False), file=stream)

    def log(self, event, **values):
        self.append("events.jsonl", dict(event=event, unix_s=round(time.time(), 3),
                    elapsed=round(time.monotonic() - self.started, 3), **values))

    def converse(self, proc, prompt, deadline):
        items = [{"role": "user", "content": prompt}]
        executed = set()
        while True:
            response = request(dict(model=self.model, store=False, include=["reasoning.encrypted_content"],
                               reasoning={"effort": "medium"}, input=items, tools=[tool],
                               service_tier="default"), self.key, deadline, self.log)
            if (response["model"] != self.model or response["reasoning"]["effort"] != "medium"
                    or response["service_tier"] != "default"):
                raise ValueError("Unexpected model or service tier")
            usage = response["usage"]
            self.append("usage.jsonl", dict(usage=usage, model=self.model, effort="medium",
                        service_tier="default", status="completed", elapsed=round(time.monotonic()-self.started, 3)))
            items.extend(response["output"])
            calls = [v for v in response["output"] if v["type"] == "function_call"]
            if not calls:
                if not any(v["type"] == "message" for v in response["output"]):
                    raise ValueError("Missing final message")
                return
            for call in calls:
                if call["name"] != "shell" or call["call_id"] in executed:
                    raise ValueError("Invalid tool invocation")
                executed.add(call["call_id"])
                args = json.loads(call["arguments"])
                command = args["command"]
                seconds = max(1, min(args["seconds"], int(deadline-time.monotonic())))
                self.log("shell_start", number=len(executed), limit=seconds)
                proc.stdin.write((json.dumps(dict(command=command, seconds=seconds)) + "\n").encode())
                proc.stdin.flush()
                obs = json.loads(proc.stdout.readline(110000))
                if type(obs["exit"]) is not int or not isinstance(obs["output"], str):
                    raise ValueError("Invalid tool result")
                obs["seconds_left"] = max(0, int(deadline-time.monotonic()))
                self.append("actions.jsonl", dict(command_sha256=digest(command.encode()), seconds=seconds,
                            status=obs["exit"], output_sha256=digest(obs["output"].encode()),
                            seconds_left=obs["seconds_left"]))
                self.log("shell_end", number=len(executed), status=obs["exit"])
                items.append(dict(type="function_call_output", call_id=call["call_id"], output=json.dumps(obs)))

    def bind(self, task):
        if set(task["task_card"]) != {"constraints", "check_focus"}:
            raise ValueError("Stale task bundle")
        runner.write_json(self.folder / "profile.json", dict(id=task["id"], model=self.model, cohort=self.cohort,
            task_sha256=digest((json.dumps(task, ensure_ascii=False, indent=2)+"\n").encode()),
            prompt_sha256=digest(task["prompt"].encode()), judge=self.judge, solver=self.image))

        def drive(cmd, started, timeout):
            self.started = started
            deadline = started + timeout
            proc = None
            try:
                with alarm(deadline, task=True):
                    proc = subprocess.Popen(cmd[:2]+["-i"]+cmd[2:], stdin=subprocess.PIPE,
                                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
                    self.converse(proc, task["prompt"], deadline)
                    proc.stdin.write(b"null\n")
                    proc.stdin.close()
                    return proc.wait(timeout=max(0.001, deadline-time.monotonic()))
            except subprocess.TimeoutExpired:
                self.log("task_timeout")
                raise
            except Exception as exc:
                self.log("bridge_failed", reason=type(exc).__name__)
                return 1
            finally:
                if proc and proc.poll() is None:
                    proc.kill()
                    proc.wait()
        return drive


def load_catalog(cohort):
    if cohort == "extension":
        return importlib.import_module("scripts.16_extension").catalog()
    if cohort != "s1":
        raise ValueError("Unknown cohort")
    return {t["id"]: t for t in json.loads(runner.routing.CATALOG.read_text())["tasks"]}


def main():
    key = os.environ.pop("OPENAI_API_KEY", "")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task")
    parser.add_argument("--model", choices=MODELS, default=DEFAULT_MODEL)
    parser.add_argument("--cohort", choices=("s1", "extension"), default="s1")
    parser.add_argument("--judge-image", required=True)
    parser.add_argument("--work", required=True, type=Path)
    parser.add_argument("--cache", required=True, type=Path)
    args = parser.parse_args()
    catalog = load_catalog(args.cohort)
    if args.task not in catalog:
        parser.error(f"Task not in {args.cohort} catalog")
    if not key:
        sys.exit("OPENAI_API_KEY is missing")
    folder = args.work.resolve() / args.task
    if folder.exists():
        sys.exit("Refusing to repeat a reserved task")
    bridge = Bridge(folder, key, model=args.model, cohort=args.cohort)
    bridge.image = runner.image_id(SOLVER)
    bridge.judge = runner.image_id(args.judge_image)
    env = runner.solver_environment(dict(image=SOLVER, timeout_s=3600, model=args.model), bridge.image)
    ref = reference_environment()
    if env != dict(ref, scope="solver") or bridge.image == bridge.judge:
        sys.exit("Unexpected solver inventory or judge image")
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    runner.write_json(folder / "environment.json", env)
    row = runner.run_task(catalog[args.task], args.cache.resolve(), bridge.image, bridge.judge,
                          COMMAND, 3600, True, folder.parent, env, host_solver=bridge.bind,
                          archive=folder / "candidate.kicad_pcb")
    runner.write_json(folder / "row.json", row)
    print(args.task, row["solver_status"], row["judge_status"], row["recompute_match"], flush=True)
    if row["judge_status"] != "COMPLETED" or row["recompute_match"] is not True:
        sys.exit(1)


if __name__ == "__main__":
    main()
