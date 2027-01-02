"""Routing prompt v2. Keep installed capabilities separate from declared tool use."""
from __future__ import annotations

import json
import math
import re
from typing import Any, Callable

from .versions import FREEROUTING_VERSION, KICAD_VERSION_PIN

PROMPT_VERSION = "nutpcb.routing-prompt/2"
# Standalone practice snapshot of runtime/Dockerfile.probe (linux/amd64).
# Timed runs always resolve and inspect the actual local image independently.
REFERENCE_IMAGE = f"nutpcb-solver-probe:kicad-{KICAD_VERSION_PIN}-fr-{FREEROUTING_VERSION}"
REFERENCE_DIGEST = "sha256:f9184df7fe87c7b09b2ead82e5777bc34778988b4dc768ebc54beddd117bc542"
REFERENCE_TOOLS = (
    ("KiCad CLI", KICAD_VERSION_PIN), ("Python", "3.11.2"), ("pcbnew", KICAD_VERSION_PIN),
    ("numpy", "1.24.2"), ("Pillow", "9.4.0"), ("PyYAML", "6.0"),
    ("Freerouting", FREEROUTING_VERSION),
)

# Executed by python3 inside the selected solver image, without any task mounts.
PYTHON_INVENTORY = """
import importlib, importlib.metadata as metadata, json, platform
items = [("Python", platform.python_version())]
try:
    import pcbnew
    items.append(("pcbnew", pcbnew.GetBuildVersion()))
except (ImportError, OSError):
    pass
for name, module in [
    ("numpy","numpy"), ("Pillow","PIL"), ("PyYAML","yaml"),
    ("shapely","shapely"), ("networkx","networkx"), ("scipy","scipy"),
    ("matplotlib","matplotlib"), ("kicad-tools","kicad_tools"), ("sexpdata","sexpdata")
]:
    try:
        version = metadata.version(name)
        importlib.import_module(module)
    except (ImportError, OSError):
        continue
    items.append((name, version))
print(json.dumps(items))
"""


def inspect_tools(probe: Callable[[list[str]], str | None]) -> list[tuple[str, str]]:
    """Probe known entry points. A solver need not include Python or KiCad."""
    tools = []
    version = probe(["kicad-cli", "version"])
    if version:
        tools.append(("KiCad CLI", version.strip()))
    python = probe(["python3", "-c", PYTHON_INVENTORY])
    if python:
        known = json.loads(python)
        if not isinstance(known, list) or not known or known[0][0] != "Python":
            raise ValueError("Invalid solver Python inventory")
        tools.extend((name, v) for name, v in known)
    # Freerouting CLI 2.6.0 prints a version with --help. Its --version exits 1.
    for exe in ("freerouting-cli", "freerouting"):
        output = probe([exe, "--help"])
        if output:
            version = re.search(r"(?im)^(?:.*?\bFreerouting(?: CLI)?\s+)?v?(\d+\.\d+\.\d+)\b", output)
            if version:
                tools.append(("Freerouting", version[1]))
                break
    return tools


def environment(*, image: str, digest: str, tools: list | tuple, timeout_s: float,
                max_tokens: int | None, reference: bool = False) -> dict[str, Any]:
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", digest):
        raise ValueError("Invalid solver image digest")
    if type(timeout_s) not in (int, float) or not math.isfinite(timeout_s) or not 0 < timeout_s <= 3600:
        raise ValueError("Invalid per-task time budget")
    if max_tokens is not None and (type(max_tokens) is not int or max_tokens < 0):
        raise ValueError("Invalid per-task token budget")
    inventory = []
    for name, version in tools:
        if not re.fullmatch(r"[\w .+-]{1,64}", name) or not re.fullmatch(r"[\w.+~-]{1,64}", version):
            raise ValueError("Invalid tool inventory")
        inventory.append({"name": name, "version": version})
    return {
        "prompt_version": PROMPT_VERSION,
        "scope": "reference" if reference else "solver",
        "image": image, "image_digest": digest, "platform": "linux/amd64",
        "tools": inventory, "network": "none", "downloads_allowed": False,
        "budget": {"timeout_s": timeout_s, "max_tokens": max_tokens,
                   "max_feedback_rounds": 0, "max_task_retries": 0},
    }


def reference_environment() -> dict[str, Any]:
    # The public run schema caps solver wall time at one hour. Practice exports
    # describe that ceiling. Only the runner selects and enforces the run timeout.
    return environment(image=REFERENCE_IMAGE, digest=REFERENCE_DIGEST, tools=REFERENCE_TOOLS,
                       timeout_s=3600, max_tokens=None, reference=True)


def prompt_section(env: dict[str, Any]) -> list[str]:
    budget = env["budget"]
    # Task restarts only. Host transport recovery runs inside the original clock.
    # Preserve the exact v2 wording when replaying historical task environments.
    limits = [budget[key] for key in ("max_task_retries", "max_retries") if key in budget]
    if len(limits) != 1 or type(limits[0]) is not int or limits[0] != 0:
        raise ValueError("Expected one zero task retry limit")
    tokens = budget["max_tokens"]
    token_text = ("no configured token cap" if tokens is None else
                  "0 tokens" if tokens == 0 else f"{tokens} tokens (harness limit)")
    profile = ("Reference profile for standalone practice. The time shown is the protocol ceiling. "
               "The runner supplies the actual image and limits before a timed solve."
               if env["scope"] == "reference" else "Measured solver environment for this run.")
    return [
        "## Environment",
        f"{profile} Prompt {env['prompt_version']}.",
        f"- Solver image {env['image']} ({env['platform']}). Digest {env['image_digest']}.",
        ("- Preinstalled tools and libraries verified in this image:" if env["tools"]
         else "- No versioned tools detected by the inventory probes."),
        *[f"  - {item['name']} {item['version']}" for item in env["tools"]],
        "- Network disabled. Do not download new tools or dependencies.",
        f"- Per task: {budget['timeout_s']} seconds of solver wall time including startup, "
        f"excluding setup and scoring. Token budget: {token_text}.",
        f"- Judge feedback rounds during the solve: {budget['max_feedback_rounds']}. "
        f"Automatic retries: {limits[0]}. One fresh solver invocation per task. "
        "Timeout or nonzero exit ends the attempt. Only the final board is scored.",
        "- You may call preinstalled tools, write your own scripts, combine methods and switch "
        "methods after a failure. Local checks and internal retries share the same budget. "
        "They do not reset the clock or provide judge feedback.",
        "",
    ]
