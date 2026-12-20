# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Engine runtime check: which engine file this Python loads, which C++ runtime and zlib it loaded, and a fixed run.

Usage:  python3 -B tests/check_engine_runtime.py [ENGINE_DIR] [--expect SHA256]

ENGINE_DIR is the folder that contains the `sgpminer` package (default: SGP_MINER_ENGINE_DIR if set, otherwise this
package's engine/prebuilt). The check loads `sgpminer` from that folder only: the package's `__init__.py` by its file
path, and the engine file named for this Python (`_sgpminer` + this Python's extension suffix) as the launcher loads it
(lib/engine_file_check.py): the file is opened once and copied, while it is hashed, into a sealed in-memory file, and the
engine is loaded from that copy, so the bytes loaded are the bytes hashed; the import path (`sys.path`) is never
searched for either. Before anything is loaded, it refuses a symbolic link at `sgpminer`, `sgpminer/__init__.py` or the
engine file, and checks that both files resolve inside ENGINE_DIR; the SHA-256 is printed and compared with --expect
(when given) BEFORE anything is loaded or initialised (a different digest: nothing is loaded); after loading it checks
that the sealed copy is the only engine mapped. It prints:
- this Python's executable and version;
- the SHA-256 of the engine file's bytes (the bytes loaded; compared with --expect when given) and its resolved path;
- the libstdc++ and libz files actually mapped into this process (read from /proc/self/maps);
- the number of graph patterns mined from tests/data/generic_40.json with fixed settings, and a SHA-256 of the
  result's patterns, arcs and graph patterns (to compare runs of the same engine file under different Pythons).
The engine is loaded only if its SHA-256 equals --expect when given. The fixed run starts only if the loaded engine
is the file in ENGINE_DIR, loaded from the sealed copy of its hashed bytes, which is the only engine mapped, and exactly
one libstdc++ and one libz are mapped.
Every run ends with the line `RESULT: OK` (exit code 0) or, after the reason, `RESULT: FAILED` (exit code 1).
This check does not use the bundled engine's authorisation check (engine/BUNDLED_ENGINE.sha256): `RESULT: OK` does
not mean that an engine is authorised. Nothing is written (the sealed copy is in memory). Linux only (it reads
/proc/self/maps and loads through /proc/self/fd)."""
import hashlib
import importlib.machinery
import importlib.util
import json
import os
import re
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
SETTINGS = dict(min_support=3, delta_threshold=2, max_pattern_number=100000, include_single_vertex=True,
                support_universe="scientific", tie_rule="fail", adjust_threshold=True)
USAGE = "usage: check_engine_runtime.py [ENGINE_DIR] [--expect SHA256]"


class Failed(Exception):
    """A check failed; the message is the reason."""


def mapped(*parts):
    with open("/proc/self/maps") as fh:
        names = {f[5].strip() for f in (line.split(None, 5) for line in fh) if len(f) == 6}
    return sorted({os.path.realpath(n) for n in names if any(p in os.path.basename(n) for p in parts)})


def engine_inodes():
    """The (device, inode) fields of every mapping of an engine file in this process (by its path or a sealed copy)."""
    with open("/proc/self/maps") as fh:
        return sorted({" ".join(f[3:5]) for f in (line.split(None, 5) for line in fh)
                       if len(f) == 6 and "_sgpminer.cpython" in os.path.basename(f[5].strip())})


def file_check():
    """lib/engine_file_check.py of this package (the launcher's engine check and load), by its file path."""
    path = os.path.join(PKG, "lib", "engine_file_check.py")
    spec = importlib.util.spec_from_file_location("engine_file_check", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def arguments(argv):
    expect, rest = None, list(argv)
    if "--expect" in rest:
        i = rest.index("--expect")
        if i + 1 >= len(rest) or not re.fullmatch(r"[0-9a-fA-F]{64}", rest[i + 1]):
            raise Failed("--expect needs a SHA-256 (64 hexadecimal characters); " + USAGE)
        expect = rest[i + 1].lower()
        del rest[i:i + 2]
    if len(rest) > 1 or any(a.startswith("--") for a in rest):
        raise Failed(USAGE)
    engine_dir = rest[0] if rest else os.environ.get("SGP_MINER_ENGINE_DIR") or os.path.join(PKG, "engine", "prebuilt")
    return os.path.realpath(engine_dir), expect


def load(engine_dir, expect=None):
    """Load the package (its `__init__.py` by its file path) and its engine file from engine_dir (resolved) only. Before
    anything is loaded: no symbolic link at `sgpminer`, its `__init__.py` or the engine file, and both files must resolve
    inside engine_dir; the engine file is opened once and copied, while it is hashed, into a sealed in-memory file; its
    SHA-256 is printed and compared with `expect` (when given). Otherwise nothing is loaded. The engine is loaded from
    the sealed copy (engine_file_check._load_extension: the bytes loaded are the bytes hashed). Returns (package, file,
    SHA-256, (device, inode) of the copy loaded)."""
    if any(n == "sgpminer" or n.startswith("sgpminer.") for n in sys.modules):
        raise Failed("an sgpminer module is already loaded in this process")
    folder = os.path.join(engine_dir, "sgpminer")
    init = os.path.join(folder, "__init__.py")
    engine_file = os.path.join(folder, "_sgpminer" + importlib.machinery.EXTENSION_SUFFIXES[0])
    for path in (folder, init, engine_file):
        if os.path.islink(path):
            raise Failed("a symbolic link is not accepted: " + os.path.relpath(path, engine_dir) + "; nothing was loaded")
    for path in (init, engine_file):
        if not os.path.isfile(path):
            raise Failed("not in the engine folder: sgpminer/" + os.path.basename(path))
        if os.path.realpath(path) != path or not path.startswith(engine_dir + os.sep):
            raise Failed("not inside the engine folder: sgpminer/" + os.path.basename(path) + "; nothing was loaded")
    K, hold = file_check(), []
    try:
        try:                                            # the one open: hashed while copied into the sealed copy
            digest = K._read_regular(engine_file, K._ENGINE_FILE_LIMIT, hold=hold)[0]
        except (OSError, ValueError) as exc:
            raise Failed("the engine file could not be read into a sealed copy (%s); nothing was loaded" % exc) from None
        print("engine sha256:", digest)
        if expect is not None:                          # before anything is loaded or initialised
            print("expected sha256:", "matched" if digest == expect else "DIFFERENT")
            if digest != expect:
                raise Failed("the engine file's SHA-256 is not the expected one; nothing was loaded; the fixed run was "
                             "not started")
        try:
            package_spec = importlib.util.spec_from_file_location("sgpminer", init, submodule_search_locations=[folder])
            package = importlib.util.module_from_spec(package_spec)
            sys.modules["sgpminer"] = package
            engine, ident = K._load_extension("sgpminer._sgpminer", engine_file, hold[0])
            package._sgpminer = engine
            package_spec.loader.exec_module(package)
        except Exception as exc:                        # the reason is shown: this is a diagnostic tool
            print("IMPORT FAILED:", type(exc).__name__, exc)
            print("See INSTALL.md, 'What you need' and 'If the engine cannot be imported'.")
            raise Failed("the engine could not be imported from the engine folder") from None
    finally:
        for fd in hold:
            os.close(fd)
    return package, engine_file, digest, ident


def outside(folder):
    """The sgpminer modules in this process whose file is not in `folder`."""
    out = []
    for name, module in sorted(sys.modules.items()):
        if name == "sgpminer" or name.startswith("sgpminer."):
            path = getattr(module, "__file__", None)
            if not path or not os.path.realpath(path).startswith(folder + os.sep):
                out.append(name)
    return out


def check(argv):
    engine_dir, expect = arguments(argv)
    print("python:", sys.executable, sys.version.split()[0])
    print("engine folder:", engine_dir)
    if not os.path.isdir(engine_dir):
        raise Failed("the engine folder is not a folder")
    sgpminer, engine_file, digest, ident = load(engine_dir, expect)
    folder = os.path.realpath(os.path.join(engine_dir, "sgpminer"))
    so = os.path.realpath(sgpminer._sgpminer.__file__)
    copy = "%02x:%02x %d" % (os.major(ident[0]), os.minor(ident[0]), ident[1])
    problems = []
    if not (sgpminer._sgpminer is sys.modules["sgpminer._sgpminer"] and so == os.path.realpath(engine_file)
            and so.startswith(engine_dir + os.sep) and engine_inodes() == [copy] and not outside(folder)):
        problems.append("the loaded engine file is not the selected one, or not the only one mapped")
    print("engine file:", so, "(NOT the selected engine)" if problems else "(in the engine folder and the only one mapped)")
    print("engine loaded from: a sealed in-memory copy of the bytes hashed (sha256 %s)" % digest)
    for part in ("libstdc++", "libz.so"):
        found = mapped(part)
        print("loaded %s:" % part.split(".")[0], ", ".join(found) if found else "none")
        if len(found) != 1:
            problems.append("not exactly one %s mapped" % part.split(".")[0])
    if problems:
        raise Failed("; ".join(problems) + "; the fixed run was not started")
    with open(os.path.join(HERE, "data", "generic_40.json")) as fh:
        graphs = json.load(fh)["graphs"]
    result = sgpminer.mine(graphs, **SETTINGS)
    body = json.dumps([result["patterns"], result["arcs"], result["graph_patterns"]], sort_keys=True, default=repr)
    print("mined generic_40.json:", len(result["graph_patterns"]), "graph patterns; result sha256",
          hashlib.sha256(body.encode()).hexdigest())
    if outside(folder):
        raise Failed("an sgpminer module was loaded from outside the engine folder during the run")


def main(argv):
    try:
        check(argv)
    except Failed as exc:
        print("FAILED:", exc)
        print("RESULT: FAILED")
        return 1
    except Exception as exc:                            # the reason is shown: this is a diagnostic tool
        print("FAILED:", type(exc).__name__, exc)
        print("RESULT: FAILED")
        return 1
    print("RESULT: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
