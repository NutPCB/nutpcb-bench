"""Bounded Responses API transport. One POSIX main thread per solver."""
from __future__ import annotations

from contextlib import contextmanager
import email.utils
import http.client
import json
import random
import re
import signal
import ssl
import subprocess
import time
import uuid

ATTEMPTS = 4
CONNECT_S, SEND_S, HEADERS_S, IDLE_S, REQUEST_S = 15, 30, 45, 90, 360
RETRYABLE = {408, 409, 429, 500, 502, 503, 504}
MAX_LINE = 16 * 1024 * 1024


class TransportError(Exception):
    """No response was accepted. Never render exception bodies in run logs."""


class InterruptedStream(Exception):
    pass


def retry_delay(header):
    if not header:
        return 0
    if header.isdecimal() and len(header) <= 9:
        return int(header)
    try:
        return max(0, email.utils.parsedate_to_datetime(header).timestamp() - time.time())
    except (TypeError, ValueError, OverflowError):
        return 0


@contextmanager
def alarm(deadline, *, task=False):
    """Also bound DNS, blocked writes and trickling reads, even without socket inactivity."""
    def expired(*_):
        if task:
            raise subprocess.TimeoutExpired("solver", 3600)
        raise TimeoutError()

    left = deadline - time.monotonic()
    if left <= 0:
        expired()
    handler = signal.signal(signal.SIGALRM, expired)
    prior, _ = signal.setitimer(signal.ITIMER_REAL, left)
    started = time.monotonic()
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, handler)
        if prior:
            signal.setitimer(signal.ITIMER_REAL, max(0.000001, prior - (time.monotonic() - started)))


def completed_response(resp, trace):
    """Discard all partial text and arguments. Only the final object can drive tools."""
    seen = set()
    while True:
        line = resp.readline(MAX_LINE + 1)
        if not line:
            raise InterruptedStream()
        if len(line) > MAX_LINE:
            raise TransportError()
        if not line.startswith(b"data:"):
            continue
        if not seen:
            trace("first_data")
        payload = line[5:].strip()
        if payload == b"[DONE]":
            raise InterruptedStream()
        event = json.loads(payload)
        kind = event.get("type")
        if kind in ("response.created", "response.in_progress") and kind not in seen:
            trace(kind)
        seen.add(kind)
        if kind == "response.completed":
            result = event["response"]
            if result["status"] != "completed":
                raise TransportError()
            return result
        if kind in ("response.failed", "response.incomplete", "error"):
            code = (event.get("error") or (event.get("response") or {}).get("error") or {}).get("code")
            if code in ("server_error", "rate_limit_exceeded", "service_unavailable"):
                raise InterruptedStream()
            raise TransportError()


def transient(resp):
    if resp.status not in RETRYABLE or resp.getheader("x-should-retry") == "false":
        return False
    if resp.status != 429:
        return True
    try:
        info = json.loads(resp.read(65536))["error"]
    except (ValueError, KeyError, TypeError):
        return False
    code = info.get("code") or info.get("type")
    return code in ("rate_limit_exceeded", "rate_limit_error", "rate_limit_reached")


def request(payload, key, task_deadline, log, *, connect=http.client.HTTPSConnection):
    """Replay identical bytes only for transient faults, never replay a tool action."""
    data = json.dumps({**payload, "stream": True}, allow_nan=False).encode()
    logical_id = uuid.uuid4().hex
    for attempt in range(1, ATTEMPTS + 1):
        begin = time.monotonic()
        end = min(task_deadline, begin + REQUEST_S)
        if begin >= task_deadline:
            raise subprocess.TimeoutExpired("solver", 3600)
        client_id = uuid.uuid4().hex
        phase = "connect"

        def trace(event, **values):
            log(event, turn=logical_id, attempt=attempt, client_id=client_id,
                phase=phase, attempt_s=round(time.monotonic() - begin, 3), **values)

        conn = connect("api.openai.com", timeout=CONNECT_S)
        pause = 0
        try:
            trace("start", request_bytes=len(data))
            with alarm(min(end, begin + CONNECT_S)):
                conn.connect()
            sock = conn.sock
            trace("tls_ready")
            phase = "send"
            sock.settimeout(SEND_S)
            with alarm(min(end, time.monotonic() + SEND_S)):
                conn.request("POST", "/v1/responses", data, {
                    "Authorization": "Bearer " + key, "Content-Type": "application/json",
                    "X-Client-Request-Id": client_id,
                })
            trace("sent")
            phase = "headers"
            sock.settimeout(HEADERS_S)
            with alarm(min(end, time.monotonic() + HEADERS_S)):
                resp = conn.getresponse()
            rid = resp.getheader("x-request-id", "")
            trace("headers", http=resp.status,
                  request_id=rid if re.fullmatch(r"req_[a-zA-Z0-9_-]{1,100}", rid) else None)
            phase = "stream"
            sock.settimeout(IDLE_S)
            with alarm(end):
                if resp.status != 200:
                    if not transient(resp):
                        raise TransportError()
                    pause = retry_delay(resp.getheader("retry-after"))
                    raise InterruptedStream()
                result = completed_response(resp, trace)
                trace("complete")
                return result
        except (ssl.SSLCertVerificationError, TransportError):
            trace("fatal")
            raise TransportError() from None
        except (OSError, http.client.HTTPException, InterruptedStream, json.JSONDecodeError) as exc:
            delay = max(pause, (2 ** (attempt - 1)) + random.random())
            again = attempt < ATTEMPTS and time.monotonic() + delay < task_deadline
            trace("interrupted", reason=type(exc).__name__, retry_in_s=round(delay, 3) if again else None)
            if not again:
                if time.monotonic() >= task_deadline:
                    raise subprocess.TimeoutExpired("solver", 3600) from None
                raise TransportError() from None
        finally:
            conn.close()
        time.sleep(delay)
