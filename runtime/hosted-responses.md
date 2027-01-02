# Running one public routing task with a hosted model

The opt-in host bridge uses the [same solver image and judge isolation](README.md) as the local runner. The host sends the task prompt and tool observations to the OpenAI Responses API. Only use this command for public tasks authorized for hosted processing. The solver stays offline. It has no API credentials or judge mount.

## Before running

Use a POSIX host and build both images as described in the [runtime instructions](README.md). Use the normalized solver build. The CLI checks the actual image digest, available tools and runtime limits against the reference profile. Supply the API credential through the host environment variable `OPENAI_API_KEY`. Do not embed it in a script, CLI argument or log. Use a private working directory outside the repository. Model requests incur charges.

For a short end-to-end check, run one board in a dedicated directory.

~~~sh
python3 scripts/18_hosted_solver.py temperature-display \
  --cache "$HOME/.cache/nutpcb/git" \
  --work "$HOME/.cache/nutpcb/host-smoke" \
  --judge-image nutpcb-judge:kicad-9.0.9
~~~

Use `--cohort s1` (default) for the nine main tasks and `--cohort extension` for the separate twelve-task set. The extension catalog retains its original oracle version. Both sets use the supplied judge image for new scores. Keep each model and cohort in a separate work directory. The task profile records both identifiers.

Inspect `temperature-display/row.json` in the work directory. Require a produced board, completed evaluation, real DRC evidence and two matching independent verdicts before starting a cohort. A benchmark run uses a new directory and one new process per task. Never count a smoke test in that cohort. Existing task directories are reserved against repeat launches. The CLI regenerates each prompt from frozen sources. Its own exit status reports execution and verification. Read the verdict for board quality.

## Limits and retries

Choose `--model gpt-5.6-sol`, `--model gpt-6.2-astra`, `--model gpt-6.2-sol`, or `--model gpt-6.3-astra` (default). The bridge rejects a response from a different model. All use medium effort, Standard service and no configured token cap. The Bash tool runs in the solver container, with the first and last 6,000 bytes returned for long outputs. The task clock starts before container startup. The 3,600 s budget includes model requests, backoff, tool time and shutdown. The runner accepts only a regular board after successful solver exit. Judge feedback, automatic task restarts and use of partial boards after timeout remain disabled.

The transport limits each HTTPS attempt to 360 s. Connection and TLS setup have a 15 s limit, sending 30 s, HTTP headers 45 s and idle reads 90 s. Only the complete response event can release commands. Discard interrupted streams. A retry sends the same input on a fresh connection within the original task deadline. The host accepts each tool call ID at most once per task.

There are at most four attempts per logical request. Delays start at 1, 2 and 4 seconds plus jitter. A longer Retry-After takes precedence. Disconnects, timeouts, transient HTTP statuses and explicit temporary service errors can trigger recovery. Authentication errors, quota exhaustion and explicit no-retry responses stop the solve. A lost response may still have incurred a charge. The sum of returned usage is an estimate and can miss unacknowledged attempts.

## Reading the evidence

- `events.jsonl` records timestamp, elapsed time, logical turn, attempt, correlation IDs, connection and send milestones, HTTP status, stream progress, completion, error class, retry delay and tool boundaries. Compare the last successful phase with the interrupted phase. Waiting for headers does not identify which upstream component caused the wait.
- `usage.jsonl` records returned token counts for completed responses. `actions.jsonl` records command and output digests, exit status, time limits and remaining budget. Raw prompts, headers, commands, model content and tool output are excluded from these logs.
- `profile.json` and `environment.json` identify task and prompt digests, images and the tool inventory. Keep the candidate PCB local. The judge reads only the bounded candidate and trusted task material. The public reporting step must exclude board files, private traces and credentials.
