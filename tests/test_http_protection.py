"""Independent /v1/express wire tests, using no model and an ephemeral port."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import sys
import threading
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/chinese-writer/scripts"
sys.path.insert(0, str(SCRIPTS))
from express_client import ExpressClient


@contextmanager
def fixture(answer):
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            requests.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            body = json.dumps(answer, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    worker = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .01}, daemon=True)
    worker.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", requests
    finally:
        server.shutdown()
        server.server_close()
        worker.join()


DRAFT = "周四先别发，周四再确认。"
KEEP = ["周四"]


def cli(url, body, action="run", allowed="edit"):
    completed = subprocess.run(
        [sys.executable, str(SCRIPTS / "writer.py"), action, "--url", url, "--allow", allowed, "--timeout", "3"],
        input=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=5,
    )
    return completed.returncode, json.loads(completed.stdout)


def edit_response():
    return {"choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": DRAFT}}]}


class HttpProtection(unittest.TestCase):
    def test_run_rejects_missing_or_duplicated_protected_occurrences(self):
        for changed in ("今天发。", "周四再确认。", "周四，周四，周四。"):
            with self.subTest(changed=changed), fixture({"status": "edited", "text": changed}) as (url, sent):
                code, result = cli(url, dict(mode="edit", scene="工作", draft=DRAFT, keep=KEEP))
                self.assertEqual(code, 0)
                self.assertEqual(result["status"], "fallback")
                self.assertEqual(result["text"], DRAFT)
                self.assertEqual(sent, [("/v1/express", dict(mode="edit", scene="工作", draft=DRAFT, keep=KEEP))])

    def test_tool_dispatch_uses_same_guard(self):
        body = dict(context=dict(scene="工作", request="润色"),
                    call=dict(type="tool_use", name="edit_chinese", input=dict(draft=DRAFT)), keep=KEEP)
        with fixture(dict(status="edited", text="现在发。")) as (url, sent):
            code, result = cli(url, body, action="dispatch")
            self.assertEqual((code, result["status"], result["text"]), (0, "fallback", DRAFT))
            self.assertEqual(len(sent), 1)

    def test_non_edit_status_cannot_smuggle_replacement(self):
        for status in ("unchanged", "fallback", "bypass", "silent", "unexpected"):
            with self.subTest(status=status), fixture(dict(status=status, text="无关文本")) as (url, sent):
                client = ExpressClient(url, timeout=3)
                result = client.express(mode="edit", draft=DRAFT, keep=KEEP)
                self.assertEqual((result["status"], result["text"]), ("fallback", DRAFT))
                self.assertEqual(len(sent), 1)

    def test_suspect_edited_output_without_keep_is_rejected(self):
        with fixture(dict(status="edited", text="<think>not visible</think>")) as (url, sent):
            result = ExpressClient(url, timeout=3).express(mode="edit", draft=DRAFT)
            self.assertEqual((result["status"], result["text"]), ("fallback", DRAFT))

    def test_valid_fallback_status_preserves_original(self):
        code_block = "```python\nprint(1)\n```"
        for status in ("bypass", "unchanged", "fallback"):
            with self.subTest(status=status), fixture(dict(status=status, text=code_block)) as (url, sent):
                result = ExpressClient(url, timeout=3).express(mode="edit", draft=code_block)
                self.assertEqual((result["status"], result["text"]), (status, code_block))

    def test_valid_edit_passes_unchanged(self):
        answer = dict(status="edited", text="周四先不要发，等周四再确认。", warnings=[])
        with fixture(answer) as (url, sent):
            code, result = cli(url, dict(mode="edit", scene="工作", draft=DRAFT, keep=KEEP))
            self.assertEqual((code, result), (0, answer))
            original = edit_response()
            proposal, report = ExpressClient(url, timeout=3).refine(original, scene="工作", keep=KEEP)
            self.assertEqual(proposal["choices"][0]["message"]["content"], answer["text"])
            self.assertEqual(original["choices"][0]["message"]["content"], DRAFT)
            self.assertEqual(report, answer)
            self.assertEqual(len(sent), 2)

    def test_absent_or_invalid_keep_rejected_before_post(self):
        for keep in (["周五"], "周四", [""], [3], None):
            with self.subTest(keep=keep), fixture(dict(status="edited", text=DRAFT)) as (url, sent):
                code, result = cli(url, dict(mode="edit", scene="工作", draft=DRAFT, keep=keep))
                self.assertEqual((code, result["status"]), (3, "invalid_request"))
                self.assertEqual(sent, [])

    def test_reply_and_write_required_terms(self):
        for mode, scene in (("reply", "评论"), ("write", "写作")):
            with self.subTest(mode=mode), fixture(dict(status="ok", text="少了要求的词")) as (url, sent):
                result = ExpressClient(url, timeout=3).express(mode=mode, scene=scene, intent="原创", keep=["周四"])
                self.assertEqual((result["status"], result["text"]), ("invalid", ""))
                self.assertEqual(len(sent), 1)
        with fixture(dict(status="ok", text="周四见。")) as (url, sent):
            result = ExpressClient(url, timeout=3).express(mode="reply", scene="聊天", intent="提醒", keep=["周四"])
            self.assertEqual((result["status"], result["text"]), ("ok", "周四见。"))

    def test_refine_invalid_keep_does_not_call_backend(self):
        with fixture(dict(status="edited", text="周四，周四。")) as (url, sent):
            client = ExpressClient(url, timeout=3)
            for keep in (["周五"], "周四", [""], None):
                original = edit_response()
                result, report = client.refine(original, scene="工作", keep=keep)
                self.assertIs(result, original)
                self.assertEqual(report["status"], "fallback")
            self.assertEqual(sent, [])


if __name__ == "__main__":
    unittest.main()
