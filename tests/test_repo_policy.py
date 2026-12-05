"""Unit tests for executable repository policy checks."""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import check_repo_policy as policy


class RepoPolicyTests(unittest.TestCase):
    def test_current_repo_passes_all_policy_checks(self):
        errors = policy.run_all_checks(ROOT, check_git_remote=False)
        self.assertEqual(errors, [], f"Repo policy failures: {errors}")

    def test_detects_modified_upstream_readme(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            for rel in policy.UPSTREAM_REQUIRED_FILES:
                p = t / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text("MIT License bigzeze", encoding="utf-8")
            (t / "UPSTREAM-README.md").write_text("tampered", encoding="utf-8")
            errors = policy.check_upstream_attribution(t)
            self.assertTrue(any("UPSTREAM-README.md was modified" in e for e in errors))

    def test_detects_bilingual_readme_h2_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            readme = (
                "# English Title\n\n## Section 1\n\n## Section 2\n"
                "docs/diagrams/overview.en.light.png docs/diagrams/overview.en.dark.png\n"
                "\n---\n\n"
                "# 中文标题\n\n## 第一节\n"
                "docs/diagrams/overview.zh.light.png docs/diagrams/overview.zh.dark.png\n"
            )
            (t / "README.md").write_text(readme, encoding="utf-8")
            errors = policy.check_bilingual_readme(t)
            self.assertTrue(any("H2 section count mismatch" in e for e in errors))

    def test_detects_diagram_receipt_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            d = t / "docs" / "diagrams"
            d.mkdir(parents=True)
            (d / "overview.en.workflow.json").write_text('{"v": 2}', encoding="utf-8")
            (d / "overview.zh.workflow.json").write_text('{"v": 1}', encoding="utf-8")
            zh_bytes = (d / "overview.zh.workflow.json").read_bytes()
            receipt = {
                "diagrams": [
                    {
                        "language": "en",
                        "specification": {
                            "file": "overview.en.workflow.json",
                            "bytes": 8,
                            "sha256": "0" * 64,
                        },
                        "exports": [],
                    },
                    {
                        "language": "zh",
                        "specification": {
                            "file": "overview.zh.workflow.json",
                            "bytes": len(zh_bytes),
                            "sha256": hashlib.sha256(zh_bytes).hexdigest(),
                        },
                        "exports": [],
                    },
                ]
            }
            (d / "overview.generation-receipt.json").write_text(
                json.dumps(receipt), encoding="utf-8"
            )
            errors = policy.check_diagram_receipt_sync(t)
            self.assertTrue(any("overview.en.workflow.json" in e for e in errors))

    def test_diagram_receipt_tolerates_crlf_checkout_on_json_specs(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            d = t / "docs" / "diagrams"
            d.mkdir(parents=True)
            lf_en = b'{\n  "lang": "en"\n}\n'
            lf_zh = b'{\n  "lang": "zh"\n}\n'
            # Simulate Windows core.autocrlf=true checkout with CRLF on disk
            (d / "overview.en.workflow.json").write_bytes(lf_en.replace(b"\n", b"\r\n"))
            (d / "overview.zh.workflow.json").write_bytes(lf_zh.replace(b"\n", b"\r\n"))
            receipt = {
                "diagrams": [
                    {
                        "language": "en",
                        "specification": {
                            "file": "overview.en.workflow.json",
                            "bytes": len(lf_en),
                            "sha256": hashlib.sha256(lf_en).hexdigest(),
                        },
                        "exports": [],
                    },
                    {
                        "language": "zh",
                        "specification": {
                            "file": "overview.zh.workflow.json",
                            "bytes": len(lf_zh),
                            "sha256": hashlib.sha256(lf_zh).hexdigest(),
                        },
                        "exports": [],
                    },
                ]
            }
            (d / "overview.generation-receipt.json").write_text(
                json.dumps(receipt), encoding="utf-8"
            )
            self.assertEqual(policy.check_diagram_receipt_sync(t), [])

    def test_detects_force_kill_in_stop_script(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            (t / "Stop.ps1").write_text(
                "# status.json dump_running\nStop-Process -Id 123 -Force\n",
                encoding="utf-8",
            )
            errors = policy.check_stop_script_contract(t)
            self.assertTrue(any("force-kill" in e for e in errors))


if __name__ == "__main__":
    unittest.main()
