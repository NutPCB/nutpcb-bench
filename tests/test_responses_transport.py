"""No live model calls. Exercise failure boundaries, including before any HTTP headers."""
import importlib
import io
import json
from pathlib import Path
import signal
import subprocess
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from runtime import responses_transport as t

host = importlib.import_module("scripts.18_hosted_solver")
DONE = b'data: {"type":"response.completed","response":{"status":"completed","output":[]}}\n\n'


def conn(stream=DONE, status=200, headers=None):
    c = Mock()
    r = c.getresponse.return_value
    r.status = status
    r.getheader.side_effect = (headers or {}).get
    r.readline.side_effect = io.BytesIO(stream).readline
    r.read.return_value = stream
    return c


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.logs = []

    def run_request(self, sequence, seconds=100):
        def log(event, **fields):
            self.logs.append(dict(event=event, **fields))
        return t.request({"input": "private task"}, "private token",
                         time.monotonic()+seconds, log, connect=Mock(side_effect=sequence))

    def test_header_silence_reconnects_same_bytes_no_secret(self):
        first, second = conn(), conn()
        first.getresponse.side_effect = TimeoutError("private exception")
        with patch.object(t.time, "sleep") as sleep:
            self.assertEqual(self.run_request([first, second])["status"], "completed")
            sleep.assert_called_once()
        self.assertEqual(first.request.call_args.args[2], second.request.call_args.args[2])
        self.assertNotIn("private", json.dumps(self.logs))
        self.assertEqual([e["phase"] for e in self.logs if e["event"] == "interrupted"], ["headers"])
        self.assertEqual(len({e["client_id"] for e in self.logs}), 2)
        self.assertEqual(len({e["turn"] for e in self.logs}), 1)
        first.close.assert_called_once()

    def test_real_hung_read_does_not_consume_task(self):
        first = conn()
        first.getresponse.side_effect = lambda: time.sleep(3)
        with patch.object(t, "HEADERS_S", .04):
            with self.assertRaises(t.TransportError):
                self.run_request([first], seconds=.5)
        self.assertEqual(self.logs[-1]["reason"], "TimeoutError")
        self.assertIsNone(self.logs[-1]["retry_in_s"])
        self.assertEqual(signal.getitimer(signal.ITIMER_REAL)[0], 0)

    def test_no_partial_tool_frame_accepted(self):
        partial = b'data: {"type":"response.output_item.done","item":{"type":"function_call"}}\n\n'
        with patch.object(t.time, "sleep"):
            result = self.run_request([conn(partial), conn()])
        self.assertEqual(result["output"], [])
        self.assertEqual(sum(x["event"] == "complete" for x in self.logs), 1)

    def test_retry_after_and_quota(self):
        slow = conn(b'{"error":{"code":"rate_limit_exceeded"}}', 429, {"retry-after":"7"})
        with patch.object(t.time, "sleep") as sleep:
            self.run_request([slow, conn()])
            sleep.assert_called_once_with(7)
        for terminal in [conn(status=401), conn(status=400), conn(status=503,headers={"x-should-retry":"false"}),
                         conn(b'{"error":{"code":"insufficient_quota"}}', 429)]:
            with self.assertRaises(t.TransportError):
                self.run_request([terminal])

    def test_attempt_and_budget_bounds(self):
        with patch.object(t.time, "sleep") as sleep:
            with self.assertRaises(t.TransportError):
                self.run_request([conn(status=503) for _ in range(t.ATTEMPTS)])
            self.assertEqual(sleep.call_count, t.ATTEMPTS-1)
            with self.assertRaises(subprocess.TimeoutExpired):
                self.run_request([], seconds=-1)

    def test_catalog_boundaries(self):
        main, extra = host.load_catalog("s1"), host.load_catalog("extension")
        self.assertEqual((len(main), len(extra)), (9, 12))
        self.assertTrue(main.keys().isdisjoint(extra))
        with self.assertRaises(ValueError):
            host.load_catalog("other")

    def test_selected_model_must_match_request_response_and_receipt(self):
        for model in ("gpt-5.6-sol", "gpt-6.2-astra", "gpt-6.2-sol"):
            with self.subTest(model=model):
                self._check_model_receipt(model)

    def _check_model_receipt(self, model):
        with tempfile.TemporaryDirectory() as tmp:
            b = host.Bridge(Path(tmp), "private", model=model, cohort="s1")
            b.started = time.monotonic()
            result = dict(model=model, reasoning={"effort":"medium"}, service_tier="default",
                          usage={}, output=[dict(type="message")])
            with patch.object(host, "request", return_value=result) as send:
                b.converse(Mock(), "prompt", b.started+30)
                self.assertEqual(send.call_args.args[0]["model"], model)
                result["model"] = host.DEFAULT_MODEL
                with self.assertRaisesRegex(ValueError, "Unexpected model"):
                    b.converse(Mock(), "prompt", b.started+30)
            receipt = json.loads((Path(tmp)/"usage.jsonl").read_text())
            self.assertEqual(receipt["model"], model)
            with self.assertRaises(ValueError):
                host.Bridge(Path(tmp), "private", model="unlisted")

    def test_tool_id_only_runs_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            b = host.Bridge(Path(tmp), "private token")
            b.started = time.monotonic()
            p = Mock()
            p.stdout.readline.return_value = b'{"exit":0,"output":"private tool output"}'
            call = dict(type="function_call", name="shell", call_id="one",
                        arguments=json.dumps(dict(seconds=5,command="private command")))
            result = dict(model=host.DEFAULT_MODEL, reasoning={"effort":"medium"}, service_tier="default",
                          usage={}, output=[call])
            with patch.object(host, "request", side_effect=[result, result]):
                with self.assertRaisesRegex(ValueError, "tool invocation"):
                    b.converse(p,"private prompt",b.started+30)
            p.stdin.write.assert_called_once()
            for log in Path(tmp).iterdir():
                self.assertNotIn("private", log.read_text())

    def test_real_stream_stall_capped_by_attempt(self):
        first = conn()
        first.getresponse.return_value.readline.side_effect = lambda _: time.sleep(2)
        with patch.object(t, "REQUEST_S", 0.05):
            with self.assertRaises(t.TransportError):
                self.run_request([first], seconds=.5)
        self.assertEqual(self.logs[-1]["phase"], "stream")
        self.assertEqual(self.logs[-1]["reason"], "TimeoutError")

    def test_partial_call_reconnect_then_one_execution(self):
        tool_frame = dict(type="function_call", call_id="action-1", name="shell",
                          arguments=json.dumps(dict(command="private", seconds=1)))
        base = dict(status="completed", model=host.DEFAULT_MODEL, service_tier="default",
                    reasoning={"effort": "medium"}, usage={})
        def sse(kind, **fields):
            return b"data: " + json.dumps(dict(type=kind, **fields)).encode() + b"\n\n"

        partial = sse("response.output_item.done", item=tool_frame)
        second = sse("response.completed", response=dict(base, output=[tool_frame]))
        final = sse("response.completed", response=dict(base, output=[dict(type="message")]))
        transport = Mock(side_effect=[conn(partial), conn(second), conn(final)])

        def call(*args):
            return t.request(*args, connect=transport)

        with tempfile.TemporaryDirectory() as tmp:
            b = host.Bridge(Path(tmp), "private")
            b.started = time.monotonic()
            p = Mock()
            p.stdout.readline.return_value = b'{"exit":0,"output":"example"}'
            with patch.object(t.time, "sleep"), patch.object(host, "request", side_effect=call):
                b.converse(p, "private", b.started+60)
            self.assertEqual(transport.call_count, 3)
            p.stdin.write.assert_called_once()
            self.assertEqual(len((Path(tmp)/"usage.jsonl").read_text().splitlines()), 2)

    def test_host_callback_cannot_intercept_judge_or_probe(self):
        callback = Mock()
        with patch.object(subprocess, "run"):
            for role in ({}, {"solver":True, "inventory":True}):
                with self.assertRaises(ValueError):
                    host.runner.container("image", ["app"], [], 5, solver_io=callback, **role)
        callback.assert_not_called()
