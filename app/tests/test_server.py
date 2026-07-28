from __future__ import annotations

import json
import pathlib
import tempfile
import threading
import time
import unittest
from http.client import HTTPConnection
from unittest.mock import patch

from app import server


SAMPLE = """- **[lopopolo/harness-engineering](https://github.com/lopopolo/harness-engineering) — 评分: 80 | 来源: GitHub Search（also in: 造）**
  **简报: 一份关于 ==harness engineering 的选集==，值得对照读；**  **[Agent swarms](https://cursor.com/blog/agent-swarm-model-economics?utm\\_source=tldrai) — 评分: 78 | 来源: TLDR AI**
  **简报: Cursor 团队讨论多 agent workflow，末尾没有粗体闭合
"""


def make_items(count, prefix="source"):
    return server.unique_slugs([
        {
            "title": f"{prefix}-{index}",
            "url": f"https://example.com/{prefix}-{index}",
        }
        for index in range(count)
    ])


def wait_for_job(job, timeout=5):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job.refresh()
        if job.status not in {"queued", "running"}:
            return job.status
        time.sleep(0.01)
    raise AssertionError(f"任务未在 {timeout}s 内结束：{job.public_dict()}")


class FakeGenerationService(server.GenerationService):
    def __init__(self, store, download_workers=4, generation_workers=2):
        super().__init__(
            store,
            download_workers=download_workers,
            generation_workers=generation_workers,
            auto_start=False,
        )
        self._test_lock = threading.Lock()
        self.download_active = 0
        self.download_max = 0
        self.generation_active = 0
        self.generation_max = 0
        self.generation_order = []
        self.first_started = threading.Event()
        self.release_first = threading.Event()
        self.block_first = False
        self.generated_calls = 0
        self.invalid_indices = set()
        self.degraded_indices = set()

    def _run_ingest_item(self, job, item):
        with self._test_lock:
            self.download_active += 1
            self.download_max = max(self.download_max, self.download_active)
        try:
            time.sleep(0.03)
            source_dir = self.store.jobs_dir / job.id / "ingested" / item.slug
            source_dir.mkdir(parents=True, exist_ok=True)
            (source_dir / "original.md").write_text("# fixture", encoding="utf-8")
            (source_dir / "source-metadata.json").write_text("{}", encoding="utf-8")
            (source_dir / "evidence.json").write_text(
                json.dumps({"sources": [{"id": "source-original"}]}),
                encoding="utf-8",
            )
            invalid = item.index in self.invalid_indices
            degraded = item.index in self.degraded_indices
            content_status = "invalid" if invalid else ("degraded" if degraded else "valid")
            (source_dir / "ingest-report.json").write_text(
                json.dumps({
                    "content_status": content_status,
                    "content_quality": {
                        "status": content_status,
                        "reasons": (
                            ["fixture CAPTCHA"] if invalid
                            else (["fixture partial body"] if degraded else [])
                        ),
                    },
                    "artifacts": [
                        {
                            "name": "original.md",
                            "ok": not invalid,
                            "error": "fixture CAPTCHA" if invalid else None,
                        },
                        {"name": "source-metadata.json", "ok": True},
                        {"name": "evidence.json", "ok": not invalid},
                    ],
                }),
                encoding="utf-8",
            )
            return source_dir
        finally:
            with self._test_lock:
                self.download_active -= 1

    def _generate_one(self, source_dir, content_path, html_path, log_path, job, item):
        with self._test_lock:
            self.generation_active += 1
            self.generation_max = max(self.generation_max, self.generation_active)
            self.generated_calls += 1
            call_number = self.generated_calls
            self.generation_order.append((job.id, item.index))
        try:
            if self.block_first and call_number == 1:
                self.first_started.set()
                if not self.release_first.wait(timeout=3):
                    raise RuntimeError("测试没有释放第一项")
            time.sleep(0.04)
            html_path.parent.mkdir(parents=True, exist_ok=True)
            html_path.write_text("<!doctype html><title>fixture</title>", encoding="utf-8")
        finally:
            with self._test_lock:
                self.generation_active -= 1


class ParserTests(unittest.TestCase):
    def test_user_style_summary_produces_two_complete_sources(self):
        items = server.parse_summary(SAMPLE)
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["score"], 80)
        self.assertEqual(items[0]["also_in"], ["造"])
        self.assertEqual(items[1]["url"].split("?")[1], "utm_source=tldrai")
        self.assertIn("多 agent workflow", items[1]["brief"])

    def test_plain_links_fall_back_without_duplicates(self):
        items = server.parse_summary(
            "[One](https://example.com/one) and https://example.com/one "
            "plus https://example.com/two"
        )
        self.assertEqual([item["url"] for item in items], [
            "https://example.com/one",
            "https://example.com/two",
        ])

    def test_private_targets_are_rejected(self):
        for url in ("http://localhost/a", "http://127.0.0.1/a", "http://10.0.0.2/a"):
            with self.assertRaises(ValueError):
                server.assert_safe_url(url)

    def test_codex_json_output_accepts_fence_but_rejects_trailing_prose(self):
        self.assertEqual(
            server.normalize_json_output('```json\n{"ok": true}\n```'),
            {"ok": True},
        )
        with self.assertRaises(ValueError):
            server.normalize_json_output('{"ok": true}\n这是一段解释')


class SchedulerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = pathlib.Path(self.tmp.name)
        self.store = server.JobStore(root / "jobs", root / "generated", load_existing=False)

    def tearDown(self):
        self.tmp.cleanup()

    def test_download_and_generation_concurrency_are_bounded(self):
        service = FakeGenerationService(self.store, download_workers=4, generation_workers=2)
        service.start_workers()
        job = self.store.create("batch", make_items(8))
        service.start(job)
        self.assertEqual(wait_for_job(job), "completed")
        self.assertLessEqual(service.download_max, 4)
        self.assertGreaterEqual(service.download_max, 2)
        self.assertLessEqual(service.generation_max, 2)
        self.assertEqual(service.generation_max, 2)
        service.shutdown()

    def test_new_jobs_first_item_precedes_old_jobs_later_items(self):
        service = FakeGenerationService(self.store, download_workers=4, generation_workers=1)
        service.block_first = True
        service.start_workers()
        first_job = self.store.create("first", make_items(3, "first"))
        service.start(first_job)
        self.assertTrue(service.first_started.wait(timeout=2))
        second_job = self.store.create("second", make_items(1, "second"))
        service.start(second_job)
        time.sleep(0.12)
        service.release_first.set()
        self.assertEqual(wait_for_job(first_job), "completed")
        self.assertEqual(wait_for_job(second_job), "completed")
        self.assertEqual(service.generation_order[0], (first_job.id, 0))
        self.assertEqual(service.generation_order[1], (second_job.id, 0))
        service.shutdown()

    def test_completed_url_is_cached_and_force_regenerate_bypasses_cache(self):
        service = FakeGenerationService(self.store, download_workers=2, generation_workers=1)
        service.start_workers()
        items = make_items(1, "cached")
        first = self.store.create("first", items)
        service.start(first)
        self.assertEqual(wait_for_job(first), "completed")
        calls_after_first = service.generated_calls

        cached = self.store.create("cached", items)
        service.start(cached)
        self.assertEqual(wait_for_job(cached), "completed")
        self.assertEqual(cached.items[0].status, "cached")
        self.assertEqual(service.generated_calls, calls_after_first)

        forced = self.store.create("forced", items, force_regenerate=True)
        service.start(forced)
        self.assertEqual(wait_for_job(forced), "completed")
        self.assertEqual(service.generated_calls, calls_after_first + 1)
        service.shutdown()

    def test_inflight_duplicate_follows_original_without_duplicate_generation(self):
        service = FakeGenerationService(self.store, download_workers=2, generation_workers=1)
        service.block_first = True
        service.start_workers()
        items = make_items(1, "shared")
        owner = self.store.create("owner", items)
        service.start(owner)
        self.assertTrue(service.first_started.wait(timeout=2))
        follower = self.store.create("follower", items)
        service.start(follower)
        self.assertIn("等待复用", follower.items[0].message)
        service.release_first.set()
        self.assertEqual(wait_for_job(owner), "completed")
        self.assertEqual(wait_for_job(follower), "completed")
        self.assertEqual(follower.items[0].status, "cached")
        self.assertEqual(service.generated_calls, 1)
        service.shutdown()

    def test_invalid_source_is_blocked_before_generation(self):
        service = FakeGenerationService(self.store, download_workers=1, generation_workers=1)
        service.invalid_indices.add(0)
        service.start_workers()
        job = self.store.create("invalid", make_items(1, "invalid"))
        service.start(job)
        self.assertEqual(wait_for_job(job), "failed")
        self.assertEqual(job.items[0].status, "source_invalid")
        self.assertEqual(job.items[0].stage, "source_validation")
        self.assertIn("阻止生成", job.items[0].message)
        self.assertEqual(service.generated_calls, 0)
        service.shutdown()

    def test_degraded_source_requires_refetch_before_generation(self):
        service = FakeGenerationService(self.store, download_workers=1, generation_workers=1)
        service.degraded_indices.add(0)
        service.start_workers()
        job = self.store.create("degraded", make_items(1, "degraded"))
        service.start(job)
        self.assertEqual(wait_for_job(job), "failed")
        self.assertEqual(job.items[0].status, "needs_refetch")
        self.assertIn("重新抓取", job.items[0].message)
        self.assertEqual(service.generated_calls, 0)
        service.shutdown()


class PersistenceTests(unittest.TestCase):
    def test_legacy_completed_and_running_jobs_are_reconciled_on_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            jobs_dir = root / "jobs"
            generated_dir = root / "generated"
            completed_id = "a" * 32
            running_id = "b" * 32
            for job_id, status in ((completed_id, "completed"), (running_id, "running")):
                job_dir = jobs_dir / job_id
                job_dir.mkdir(parents=True)
                manifest = {"items": [{
                    "title": status,
                    "url": f"https://example.com/{status}",
                    "slug": status,
                }]}
                (job_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
                result = {
                    "title": status,
                    "source_url": f"https://example.com/{status}",
                    "html_url": f"/generated/{job_id}/{status}/index.html",
                    "slug": status,
                }
                payload = {
                    "id": job_id,
                    "status": status,
                    "stage": "complete" if status == "completed" else "generate",
                    "progress": 100 if status == "completed" else 50,
                    "message": status,
                    "created_at": "2026-07-27T00:00:00+00:00",
                    "updated_at": "2026-07-27T00:00:00+00:00",
                    "results": [result] if status == "completed" else [],
                    "errors": [],
                }
                (job_dir / "status.json").write_text(json.dumps(payload), encoding="utf-8")
            html = generated_dir / completed_id / "completed" / "index.html"
            html.parent.mkdir(parents=True)
            html.write_text("<!doctype html>", encoding="utf-8")

            restored = server.JobStore(jobs_dir, generated_dir, load_existing=True)
            self.assertEqual(restored.get(completed_id).items[0].status, "completed")
            self.assertEqual(restored.get(running_id).items[0].status, "interrupted")
            self.assertIsNotNone(
                restored.cache_lookup(server.canonicalize_url("https://example.com/completed"))
            )


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = pathlib.Path(cls.tmp.name)
        cls.store = server.JobStore(root / "jobs", root / "generated", load_existing=False)
        cls.service = server.GenerationService(cls.store, auto_start=False)
        cls.store_patch = patch.object(server, "STORE", cls.store)
        cls.service_patch = patch.object(server, "SERVICE", cls.service)
        cls.store_patch.start()
        cls.service_patch.start()
        cls.httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.AppHandler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join(timeout=2)
        cls.service.shutdown(wait=False)
        cls.service_patch.stop()
        cls.store_patch.stop()
        cls.tmp.cleanup()

    def request(self, method, path, payload=None):
        connection = HTTPConnection("127.0.0.1", self.port, timeout=3)
        body = json.dumps(payload).encode() if payload is not None else None
        headers = {"Content-Type": "application/json"} if body else {}
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        data = response.read()
        connection.close()
        return response.status, response.getheaders(), data

    def test_home_and_static_assets_are_served(self):
        status, headers, body = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("解释工房".encode(), body)
        self.assertTrue(any(name.lower() == "content-security-policy" for name, _ in headers))

    def test_job_api_validates_input_and_returns_async_job(self):
        status, _, data = self.request("POST", "/api/jobs", {"summary": "没有链接"})
        self.assertEqual(status, 400)
        self.assertIn("没有识别", json.loads(data)["error"])

        with patch.object(server.SERVICE, "start"):
            status, _, data = self.request("POST", "/api/jobs", {"summary": SAMPLE})
        payload = json.loads(data)
        self.assertEqual(status, 202)
        self.assertEqual(payload["source_count"], 2)
        self.assertRegex(payload["job_id"], r"^[a-f0-9]{32}$")
        self.assertEqual(payload["job"]["mode"], "standard")

        status, _, data = self.request("GET", "/api/jobs?limit=50")
        listing = json.loads(data)
        self.assertEqual(status, 200)
        self.assertTrue(any(job["id"] == payload["job_id"] for job in listing["jobs"]))
        self.assertEqual(listing["scheduler"]["generations_limit"], 2)

    def test_job_api_supports_fast_mode_and_rejects_unknown_mode(self):
        with patch.object(server.SERVICE, "start"):
            status, _, data = self.request(
                "POST",
                "/api/jobs",
                {"summary": "https://example.com/fast", "mode": "fast"},
            )
        self.assertEqual(status, 202)
        self.assertEqual(json.loads(data)["job"]["mode"], "fast")

        status, _, data = self.request(
            "POST",
            "/api/jobs",
            {"summary": "https://example.com/nope", "mode": "turbo"},
        )
        self.assertEqual(status, 400)
        self.assertIn("mode", json.loads(data)["error"])

    def test_static_path_traversal_is_blocked(self):
        status, _, _ = self.request("GET", "/static/%2e%2e/server.py")
        self.assertEqual(status, 400)


if __name__ == "__main__":
    unittest.main()
