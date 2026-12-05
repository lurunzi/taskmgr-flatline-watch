"""Executable repository policy checks replacing prose rules from AGENTS.md.

Run standalone:
    python tools/check_repo_policy.py
Or via tools/ci-local.ps1 / tests/test_repo_policy.py.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

UPSTREAM_README_SHA256 = (
    "3d1223d7244b20e14d6c6106ecc6a9a24923970ffea0168bc120e7f9cba0320e"
)
UPSTREAM_REQUIRED_FILES = (
    "LICENSE",
    "UPSTREAM-README.md",
    "src/ScreenWatcher.py",
    "Resources/icons/icon.ico",
    "Resources/icons/icon.icns",
    "Resources/icons/configure.ico",
)
FORBIDDEN_FORCE_KILL_PATTERNS = (
    re.compile(r"Stop-Process\b[^\r\n]*-Force", re.IGNORECASE),
    re.compile(r"taskkill\b[^\r\n]*/F\b", re.IGNORECASE),
    re.compile(r"\.Kill\s*\(", re.IGNORECASE),
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _sha256_lf_normalized(path: Path) -> tuple[int, str]:
    """Hash text files with CRLF normalized to LF so Windows core.autocrlf worktrees match LF receipts."""
    data = path.read_bytes().replace(b"\r\n", b"\n")
    return len(data), hashlib.sha256(data).hexdigest()


def check_upstream_attribution(root: Path) -> list[str]:
    errors: list[str] = []
    for rel in UPSTREAM_REQUIRED_FILES:
        if not (root / rel).is_file():
            errors.append(f"Missing required upstream file: {rel}")

    license_path = root / "LICENSE"
    if license_path.is_file():
        text = license_path.read_text(encoding="utf-8", errors="replace")
        if "MIT License" not in text or "bigzeze" not in text:
            errors.append("LICENSE must preserve upstream MIT License and bigzeze attribution")

    upstream_readme = root / "UPSTREAM-README.md"
    if upstream_readme.is_file():
        actual = _sha256(upstream_readme)
        if actual != UPSTREAM_README_SHA256:
            _, norm_sha = _sha256_lf_normalized(upstream_readme)
            if norm_sha != UPSTREAM_README_SHA256:
                errors.append(
                    f"UPSTREAM-README.md was modified (sha256={actual}, expected={UPSTREAM_README_SHA256})"
                )
    return errors


def check_upstream_remote_push_guard(root: Path) -> list[str]:
    if not (root / ".git").exists():
        return []
    try:
        res = subprocess.run(
            ["git", "remote", "get-url", "--push", "upstream"],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except OSError:
        return []
    if res.returncode != 0:
        return []
    push_url = res.stdout.strip().lower()
    if "bigzeze/screenwatcher" in push_url:
        return [
            "Git remote 'upstream' push URL still points to bigzeze/ScreenWatcher; "
            "run: git remote set-url --push upstream no_push"
        ]
    return []


def check_local_dir_isolation(root: Path) -> list[str]:
    errors: list[str] = []
    gitignore = root / ".gitignore"
    if not gitignore.is_file():
        errors.append("Missing .gitignore")
    else:
        lines = [line.strip() for line in gitignore.read_text(encoding="utf-8").splitlines()]
        if ".local/" not in lines and ".local" not in lines:
            errors.append(".gitignore must exclude .local/")

    if (root / ".git").exists():
        try:
            res = subprocess.run(
                ["git", "ls-files", ".local"],
                cwd=str(root),
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            if res.returncode == 0 and res.stdout.strip():
                errors.append(f".local/ files must not be tracked in git: {res.stdout.strip()}")
        except OSError:
            pass
    return errors


def check_stop_script_contract(root: Path) -> list[str]:
    errors: list[str] = []
    stop_ps1 = root / "Stop.ps1"
    if not stop_ps1.is_file():
        return ["Missing Stop.ps1"]
    text = stop_ps1.read_text(encoding="utf-8", errors="replace")
    if "dump_running" not in text:
        errors.append("Stop.ps1 must check dump_running before stopping the watcher")
    if "status.json" not in text:
        errors.append("Stop.ps1 must read status.json before stopping the watcher")
    for pattern in FORBIDDEN_FORCE_KILL_PATTERNS:
        if pattern.search(text):
            errors.append(f"Stop.ps1 must never force-kill the watcher (matched {pattern.pattern})")
    return errors


def check_ci_isolation_env(root: Path) -> list[str]:
    ci_ps1 = root / "tools" / "ci-local.ps1"
    if not ci_ps1.is_file():
        return ["Missing tools/ci-local.ps1"]
    text = ci_ps1.read_text(encoding="utf-8", errors="replace")
    if "TASKMGR_WATCH_TEST" not in text:
        return ["tools/ci-local.ps1 must set TASKMGR_WATCH_TEST=1 for test isolation"]
    return []


def check_bilingual_readme(root: Path) -> list[str]:
    errors: list[str] = []
    readme = root / "README.md"
    if not readme.is_file():
        return ["Missing README.md"]
    text = readme.read_text(encoding="utf-8")
    normalized = text.replace("\r\n", "\n")
    parts = normalized.split("\n---\n")
    if len(parts) != 2:
        return [f"README.md must have exactly one '---' bilingual divider (found {len(parts) - 1})"]

    en_half, zh_half = parts
    en_h1 = [line for line in en_half.splitlines() if line.startswith("# ")]
    zh_h1 = [line for line in zh_half.splitlines() if line.startswith("# ")]
    if not en_h1 or not en_h1[0].isascii():
        errors.append("README.md English half must come first with an ASCII H1 heading")
    if not zh_h1 or not any("\u4e00" <= ch <= "\u9fff" for ch in zh_h1[0]):
        errors.append("README.md Chinese half must come second with a Chinese H1 heading")

    en_h2 = [line for line in en_half.splitlines() if line.startswith("## ")]
    zh_h2 = [line for line in zh_half.splitlines() if line.startswith("## ")]
    if len(en_h2) != len(zh_h2):
        errors.append(
            f"README.md English/Chinese H2 section count mismatch: EN={len(en_h2)} vs ZH={len(zh_h2)}"
        )

    for img in ("docs/diagrams/overview.en.light.png", "docs/diagrams/overview.en.dark.png"):
        if img not in en_half:
            errors.append(f"README.md English half missing diagram embed: {img}")
    for img in ("docs/diagrams/overview.zh.light.png", "docs/diagrams/overview.zh.dark.png"):
        if img not in zh_half:
            errors.append(f"README.md Chinese half missing diagram embed: {img}")
    return errors


def check_diagram_receipt_sync(root: Path) -> list[str]:
    errors: list[str] = []
    diagrams_dir = root / "docs" / "diagrams"
    receipt_path = diagrams_dir / "overview.generation-receipt.json"
    if not receipt_path.is_file():
        return ["Missing docs/diagrams/overview.generation-receipt.json"]
    try:
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return [f"Invalid JSON in overview.generation-receipt.json: {exc}"]

    diagrams = receipt.get("diagrams", [])
    langs = {d.get("language") for d in diagrams}
    if langs != {"en", "zh"}:
        errors.append(f"Diagram receipt must cover en and zh (found {sorted(langs)})")

    for entry in diagrams:
        items = [entry["specification"]] + list(entry.get("exports", []))
        for item in items:
            file_path = diagrams_dir / item["file"]
            if not file_path.is_file():
                errors.append(f"Missing diagram artifact listed in receipt: {item['file']}")
                continue
            data = file_path.read_bytes()
            actual_size = len(data)
            actual_sha = hashlib.sha256(data).hexdigest()
            matched = actual_size == item["bytes"] and actual_sha == item["sha256"]
            if not matched and file_path.suffix.lower() == ".json":
                norm_size, norm_sha = _sha256_lf_normalized(file_path)
                matched = norm_size == item["bytes"] and norm_sha == item["sha256"]
            if not matched:
                errors.append(
                    f"Diagram artifact out of sync with receipt: {item['file']} "
                    f"(disk={actual_size}B/{actual_sha[:12]}, receipt={item['bytes']}B/{item['sha256'][:12]}). "
                    "Regenerate via generation_commands in overview.generation-receipt.json."
                )
    return errors


def check_agent_entry_pointer(root: Path) -> list[str]:
    claude_md = root / "CLAUDE.md"
    agents_md = root / "AGENTS.md"
    if claude_md.is_file() and agents_md.is_file():
        text = claude_md.read_text(encoding="utf-8")
        if "AGENTS.md" not in text:
            return ["CLAUDE.md must point to AGENTS.md"]
    return []


def run_all_checks(root: Path, check_git_remote: bool = True) -> list[str]:
    errors: list[str] = []
    errors.extend(check_upstream_attribution(root))
    if check_git_remote:
        errors.extend(check_upstream_remote_push_guard(root))
    errors.extend(check_local_dir_isolation(root))
    errors.extend(check_stop_script_contract(root))
    errors.extend(check_ci_isolation_env(root))
    errors.extend(check_bilingual_readme(root))
    errors.extend(check_diagram_receipt_sync(root))
    errors.extend(check_agent_entry_pointer(root))
    return errors


def main(argv: list[str] | None = None) -> int:
    root = Path(__file__).resolve().parents[1]
    errors = run_all_checks(root)
    if errors:
        for err in errors:
            print(f"[POLICY FAIL] {err}", file=sys.stderr)
        return 1
    print("[POLICY OK] All repository policy checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
