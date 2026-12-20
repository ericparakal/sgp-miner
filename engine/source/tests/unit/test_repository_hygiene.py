#!/usr/bin/env python3
# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""StableGraph Engine — repository hygiene check.

Contains no scientific logic. Scans the repository tree itself for:
  - prohibited identifiers (recorded only as SHA-256 digests of the exact
    text, so the names themselves never appear in the tree);
  - a prohibited reference-fixture file name (also recorded as a digest);
  - obvious credential/secret patterns;
  - presence of a .gitignore covering build/temp/editor junk.
"""
import hashlib
import pathlib
import re
import sys

REPO_ROOT = pathlib.Path(__file__).parent.parent.parent

# (length, SHA-256 of the exact text) of identifiers that must never
# appear in any StableGraph source file, anywhere in its text.
PROHIBITED_IDENTIFIER_DIGESTS = [
    (17, "1e9c914b88499afae023058486026c9ee098e36471740e18ef86b35c2722971f"),
    (17, "33c6e7a950302de24c0eda2f483710fbdd2d8417b793315ed22bb58e28b53c5d"),
    (7, "51e87ab99a01210ec47f83e8c6eb80aaa5a93669735baa2fff642479c88cc639"),
    (29, "58c0a98794002d120a9925a25bd91f4c1ffd349ec57cd158fb4137dd9216cb4d"),
    (28, "6411e577236fcc801ca1cf1bf20f096c7f157b8eb179fd19f0f95c6e0c5bd817"),
    (30, "649dd4066c0e4081c22b115857984f88262c83f9266c2310f3b981b45ccbdc43"),
    (22, "a3eb93d9ffd930e794a8b52b0cc1b27a79373bb665ea97f1bfcdba07efaa4472"),
]
# (length, SHA-256) of a file-name fragment that must never appear in the tree.
PROHIBITED_FILE_NAME_DIGESTS = [
    (12, "c14008f3dcf7ed494df0f31e2e1c33087bb95c2e329a8d5abd4a23ea04855bf9"),
]


def _digest_hits(text, digests):
    """Return the digests of `digests` whose text occurs anywhere in `text` (exact substring)."""
    want = {}
    for n, d in digests:
        want.setdefault(n, set()).add(d)
    found = set()
    raw = text.encode("utf-8", errors="ignore")
    for n, ds in want.items():
        for i in range(0, len(raw) - n + 1):
            d = hashlib.sha256(raw[i:i + n]).hexdigest()
            if d in ds:
                found.add(d)
    return found


SOURCE_EXTENSIONS = {".cpp", ".hpp", ".h", ".py", ".cmake"}
SOURCE_FILENAMES = {"CMakeLists.txt"}

SECRET_PATTERNS = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)api[_-]?key\s*=\s*['\"][A-Za-z0-9]{16,}"),
    re.compile(r"(?i)password\s*=\s*['\"].+['\"]"),
]


def iter_source_files():
    self_path = pathlib.Path(__file__).resolve()
    for p in REPO_ROOT.rglob("*"):
        if ".git" in p.parts:
            continue
        if p.resolve() == self_path:
            # This checker holds only digests; it is excluded so that its
            # own digest table is never scanned as source text.
            continue
        if p.is_file() and (p.suffix in SOURCE_EXTENSIONS or p.name in SOURCE_FILENAMES):
            yield p


def main() -> int:
    ok = True

    # 1. Prohibited identifiers (by digest).
    hits = []
    for f in iter_source_files():
        try:
            text = f.read_text(errors="ignore")
        except Exception:
            continue
        for d in sorted(_digest_hits(text, PROHIBITED_IDENTIFIER_DIGESTS)):
            hits.append((f, d))
    if hits:
        print("STOP: prohibited identifiers found in source (digest shown):")
        for f, d in hits:
            print(f"  {f}: {d[:16]}")
        ok = False
    else:
        print(f"OK: no prohibited identifiers found across "
              f"{sum(1 for _ in iter_source_files())} source files.")

    # 2. Prohibited reference-fixture file name (by digest), anywhere in the tree.
    bad_files = [p for p in REPO_ROOT.rglob("*")
                 if ".git" not in p.parts and _digest_hits(p.name, PROHIBITED_FILE_NAME_DIGESTS)]
    if bad_files:
        print(f"STOP: prohibited reference fixture present: {bad_files}")
        ok = False
    else:
        print("OK: no prohibited reference fixture present anywhere in this "
              "repository.")

    # 3. Obvious secret patterns.
    secret_hits = []
    for f in iter_source_files():
        try:
            text = f.read_text(errors="ignore")
        except Exception:
            continue
        for pat in SECRET_PATTERNS:
            if pat.search(text):
                secret_hits.append((f, pat.pattern))
    if secret_hits:
        print("STOP: possible credential/secret pattern found:")
        for f, pat in secret_hits:
            print(f"  {f}: matched {pat}")
        ok = False
    else:
        print("OK: no obvious credential/secret patterns found in source files.")

    # 4. .gitignore presence and basic coverage.
    gitignore = REPO_ROOT / ".gitignore"
    if not gitignore.exists():
        print("STOP: no .gitignore present.")
        ok = False
    else:
        content = gitignore.read_text()
        needed = ["build/", "__pycache__", "*.o"]
        missing = [n for n in needed if n not in content]
        if missing:
            print(f"STOP: .gitignore missing expected entries: {missing}")
            ok = False
        else:
            print("OK: .gitignore present and covers build/, __pycache__/, and object files.")

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
