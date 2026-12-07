"""Scan the repository for leaked real PII outside tests/fixtures/."""
from __future__ import annotations

import argparse
import re
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SKIP_DIRS = {
    ".git",
    ".venv",
    ".cache",
    ".pytest_cache",
    ".ruff_cache",
    "__pycache__",
    "runs",
    ".hyperframes",  # HyperFrames local cache (gitignored)
    "node_modules",
}
SKIP_PREFIXES = (
    "tests/fixtures",
    "docs/plans",
)
SKIP_EXTS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".gif",
    ".webp",
    ".opus",
    ".mp4",
    ".pptx",
    ".ogg",
    ".wav",
    ".mp3",
    ".pdf",
    ".pyc",
    ".lock",
}

PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "aadhaar_12digit_non_test",
        re.compile(r"(?<![0-9])[2-9](?:\d{11}|\d{3}[\s-]\d{4}[\s-]\d{4})(?![0-9])"),
    ),
    (
        "phone_plus91",
        re.compile(r"(?<![0-9A-Za-z])\+91[\s-]?\d[\d\s-]{8,12}\d(?![0-9])"),
    ),
    (
        "email",
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    ),
    (
        "unmasked_bank_account_labeled",
        re.compile(
            r"(?:account(?:_no|\s*(?:no\.?|number|#))|a/c(?:\s*no\.?)?)\s*[:=#\"']?\s*\d{6,18}\b",
            re.IGNORECASE,
        ),
    ),
    (
        "unmasked_bank_account_digits",
        re.compile(r"(?<![0-9A-Fa-f.-])\d{13,18}(?![0-9A-Fa-f.-])"),
    ),
)


# Inlined images (data URIs in the built single-file pages) are base64 bytes, not text: digit runs inside
# them are coincidence. Strip them before matching so the visible text of those pages is still scanned.
DATA_URI = re.compile(r"data:[\w/+.-]+;base64,[A-Za-z0-9+/=]+")


@dataclass(frozen=True)
class PiiFinding:
    path: str
    line: int
    rule: str
    snippet: str


def _is_skipped(path: Path, root: Path) -> bool:
    if path.suffix.lower() in SKIP_EXTS:
        return True
    rel = path.relative_to(root)
    if any(part in SKIP_DIRS for part in rel.parts):
        return True
    rel_posix = rel.as_posix()
    return any(rel_posix == p or rel_posix.startswith(p + "/") for p in SKIP_PREFIXES)


def scan_repo(root: Path | None = None) -> list[PiiFinding]:
    """Return all PII-like violations under root (excluding tests/fixtures/)."""
    base = (root or ROOT).resolve()
    findings: list[PiiFinding] = []
    for path in sorted(base.rglob("*")):
        if not path.is_file() or _is_skipped(path, base):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for lineno, line in enumerate(text.splitlines(), start=1):
            line = DATA_URI.sub("data:", line)
            for rule, pattern in PATTERNS:
                match = pattern.search(line)
                if match:
                    findings.append(
                        PiiFinding(
                            path=str(path),
                            line=lineno,
                            rule=rule,
                            snippet=match.group(0),
                        )
                    )
    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description="Scan repository for accidental real PII.")
    parser.add_argument("root", nargs="?", type=Path, default=ROOT, help="Repository root to scan")
    args = parser.parse_args()

    findings = scan_repo(args.root)
    for f in findings:
        print(f"PII VIOLATION [{f.rule}] {f.path}:{f.line} -> {f.snippet}")
    print(f"scan_pii: {len(findings)} violations")
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
