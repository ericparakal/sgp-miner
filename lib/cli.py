#!/usr/bin/env python3
# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""SGP Miner — stable graph-pattern mining over a labelled graph population.

    sgp-miner --input graphs.json --min-support 500 --delta 5 --output results/
    sgp-miner --input graphs.tve --support-percent 5 --output results/

**Three mining settings can be chosen separately.** Their names, accepted values and defaults are those of the
Python interface. The accepted values and defaults are read from it, so the command has no second list:

    --include-single-vertex   whether graph patterns with one vertex and no edges are included
    --support-universe        which graphs are counted for support: the objects, or all input graphs
    --tie-rule                what happens when patterns with equal Δ lie on both sides of the cut at the pattern cap

**Support is chosen outside the engine.** Either an absolute count or a percentage of the supplied population;
the engine always receives an integer.

**Cap and threshold are two different mechanisms**, and the documentation elsewhere has confused them before:

    * if the pattern cap is not exceeded, the requested Δ remains the effective Δ;
    * if the cap is exceeded and the boundary is separable, the engine may RAISE Δ and CONTINUE;
    * if an equal-Δ tie straddles the cap boundary, the tie rule decides: "fail" stops the run; "evict-all" removes
      every tied pattern and continues.

Only a fail-closed tie stops the run. A run may therefore complete at a Δ higher than requested, so every run reports
`requested_delta`, `effective_delta` and `threshold_raised_above_requested`.

**Input graphs and objects are two different universes.** By default every input graph is an object. With
`--object-universe` a smaller set of input positions is declared as the objects; every input graph is still read
and passed to the engine, and `--support-universe` decides whether support is counted over the objects only or over
all input graphs. Extents only ever contain objects.

**The run record gives both the requested and the effective settings.** The settings recorded as effective come
from this run's own `mine()` result (its record and `effective_config`), never inferred from what this wrapper passed.
Only the object-universe size and digest and the serialised size are kept from a pattern-free temporary save of the
result (the run's own record, no patterns, arcs or graph patterns), whose writer is named in the record. No value is
verified.

**Object positions and object identifiers are kept apart.** The engine mines graphs by 0-based input position;
extents are mapped to the input's own identifiers only for output. `--object-id-scheme` declares what those
identifiers are (default `raw`). It is recorded, and passed to the engine as a declaration it hashes into its
object stable IDs; it never changes which graphs are mined or any scientific result.

**Entry point.** The public command is `sgp-miner`, which calls `main()` in this module.

**Output contract v3.** Every completed run writes `patterns.json` (unchanged since contract 2), `arcs.json` (the
covering relation over the stable patterns) and `graph_patterns.json` (the graph patterns passed to the stability
step: SGP1 id, canonical form, topology, extent). Two exports are opt-in: `--export-frequent-population` (the
ordinary frequent-pattern population, from the engine's own enumeration with the run's universe, support and
single-vertex rule) and `--export-interchange` (the engine's reloadable mining result, `sgpminer.load_result`).
"""

from __future__ import annotations

import argparse
import datetime
import errno
import hashlib
import io
import json
import os
import platform
import resource
import stat
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from graph_input import (read_graphs, engine_graphs, population_identity,   # noqa: E402
                         GraphInputError, GRAPH_CONTRACT_VERSION)
from support_resolver import resolve_support, SupportConfigurationError      # noqa: E402
import result_writer                                                         # noqa: E402
import engine_file_check                                                     # noqa: E402

PACKAGE_ROOT = os.path.dirname(HERE)     # the package folder: its engine/prebuilt is the bundled engine

VERSION = "1.0.0"
OUTPUT_CONTRACT_VERSION = "sgp-miner-output-2"       # patterns.json: contract 2
RUN_RECORD_VERSION = "sgp-miner-run-record-7"
OUTPUT_CONTRACT_V3 = "sgp-miner-output-3"                # arcs.json, graph_patterns.json
FREQUENT_POPULATION_VERSION = "sgp-miner-frequent-population-4"
OBJECT_ID_SCHEME_PATTERN = r"[A-Za-z0-9][A-Za-z0-9._:+-]{0,63}"


def _mining_options(args):
    """The three mining settings: what was asked for, and what the engine is given.

    The defaults and the accepted values come from the Python interface and the serializer's own tables. A value the
    tables do not have raises InterchangeError, whose text lists the accepted ones.
    """
    import sgpminer
    import streaming_interchange as si
    requested = {}
    for name in ("include_single_vertex", "support_universe", "tie_rule"):
        value = getattr(args, name)
        requested[name] = sgpminer._DEFAULTS[name] if value is None else value
    if isinstance(requested["include_single_vertex"], str):
        requested["include_single_vertex"] = requested["include_single_vertex"] == "true"
    si._canonical("support_universe", requested["support_universe"])
    si._canonical("tie_rule", requested["tie_rule"])
    return requested


def _named_option_help(name, table, about, meanings):
    """Help for a named setting: its accepted names and default, from the tables the command uses."""
    import sgpminer
    parts = []
    for canonical in dict.fromkeys(table.values()):
        names = [n for n in table if table[n] == canonical]
        parts.append("%s = %s" % (" or ".join(names), meanings.get(canonical, canonical)))
    return "%s: %s (default %s)" % (about, "; ".join(parts), sgpminer._DEFAULTS[name])


def build_parser(entry_name="dev_cli") -> argparse.ArgumentParser:
    import sgpminer
    import streaming_interchange as si
    ap = argparse.ArgumentParser(
        prog=entry_name,
        description="Mine Δ-stable graph patterns over a labelled graph population.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
input formats
  .json   explicit graph ids; extents are reported using YOUR identifiers
  .tve    t/v/e text format; no id field, so extents are reported as graph_0, graph_1, … in file order

support
  --min-support N        an absolute count of graphs
  --support-percent P    a percentage of the supplied population; resolved by CEILING, so "5" means at least 5%%

cap and threshold
  If the pattern cap is exceeded the engine may raise Δ and continue; if an equal-Δ tie straddles the cap
  boundary --tie-rule decides (fail: the run stops; evict-all: every tied pattern is removed).
  Check `threshold_raised_above_requested` in the run record before comparing results.

object universe
  Default: every input graph is an object. --object-universe declares a smaller set of objects by 0-based input
  position (file order), e.g. "0..99" or "0..9,20,30..39". All input graphs are still read and mined; nothing
  is dropped from the input. --support-universe decides whether support is counted over the objects or over ALL
  input graphs; extents always contain objects only. With --object-universe, support must be absolute
  (--min-support), because a percentage's base would depend on the support universe.

outputs (each file records its own version)
  patterns.json          stable patterns: index, support, delta, extent (your ids), extent hash
  arcs.json              covering relation over the stable patterns, by pattern index: [general, specific]
  graph_patterns.json    graph patterns passed to stability: SGP1 id, canonical form, topology, extent
  run_record.json        provenance, requested regime and the run's reported settings, output file hashes
  --export-frequent-population  frequent_population.json (ordinary frequent-pattern population)
  --export-interchange          mining_result.json.gz (engine's reloadable result; full-size serialisation)
  patterns.json lists every extent in full and can be large (hundreds of MB on thousands of graphs).

object identifiers
  The engine mines by 0-based input position; extents are reported with the input's own identifiers. Use
  --object-id-scheme NAME to declare what those identifiers are (default raw). NAME: letters, digits and . _ : + -,
  at most 64 characters. It is refused for .tve input (positional names graph_0, graph_1, ... are not external
  identifiers). The scheme never changes mining results; it enters the engine's object stable IDs and the record.
""")
    ap.add_argument("--input", required=True, help="graph population file (.json or .tve)")
    ap.add_argument("--input-format", choices=("json", "tve"), default=None,
                    help="override detection by file extension")
    ap.add_argument("--include-single-vertex", choices=("true", "false"), default=None,
                    help="include graph patterns with one vertex and no edges (default %s)"
                         % str(sgpminer._DEFAULTS["include_single_vertex"]).lower())
    ap.add_argument("--support-universe", metavar="NAME", default=None,
                    help=_named_option_help("support_universe", sgpminer._r.SUPPORT_SPELLINGS, "graphs counted for support",
                                            {"scientific": "the objects", "all-transactions": "every input graph"}))
    ap.add_argument("--tie-rule", metavar="NAME", default=None,
                    help=_named_option_help("tie_rule", sgpminer._r.TIE_SPELLINGS, "equal-Δ ties at the pattern cap",
                                            {"fail-closed": "the run stops",
                                             "evict-all-tied": "every tied pattern is removed"}))

    sup = ap.add_mutually_exclusive_group()
    sup.add_argument("--min-support", type=int, help="absolute number of graphs")
    sup.add_argument("--support-percent", help="percentage of the population, e.g. 5 or 4.9134")

    ap.add_argument("--delta", type=int, default=5, help="requested Δ-stability threshold (default 5)")
    ap.add_argument("--max-patterns", type=int, default=100000,
                    help="pattern cap; see the note above on threshold raising (default 100000)")
    ap.add_argument("--object-universe", metavar="SPEC",
                    help="objects as 0-based input positions: indices and inclusive ranges, e.g. 0..99 "
                         "(default: all input graphs are objects; see 'object universe' above)")
    ap.add_argument("--object-id-scheme", metavar="NAME", default="raw",
                    help="declares the scheme of the graph identifiers in the input, e.g. my-object-id-v1 "
                         "(default: raw). A declaration only: recorded and passed to the engine, never interpreted; "
                         "not applicable to .tve input, whose graphs have positional names only")
    ap.add_argument("--export-frequent-population", action="store_true",
                    help="also write frequent_population.json: the ordinary frequent-pattern population "
                         "(one extra engine enumeration)")
    ap.add_argument("--export-interchange", action="store_true",
                    help="also write mining_result.json.gz, the engine's reloadable result (sgpminer.load_result); "
                         "costs a full serialisation of the result (memory and disk)")
    ap.add_argument("--output", help="new directory for results; it must not already exist (required unless --validate-only)")
    ap.add_argument("--validate-only", action="store_true",
                    help="check the input against the graph contract and exit without mining")
    ap.add_argument("--version", action="version", version=f"{entry_name} {VERSION}")
    return ap


def parse_object_universe(spec: str, n: int) -> list:
    """Parse "0..99" / "0..9,20,30..39" into sorted unique input positions. Fails closed on anything else."""
    out, spans = set(), []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            raise ValueError(f"empty element in object universe {spec!r}")
        if ".." in part:
            a, b = part.split("..", 1)
            if not (a.strip().isdigit() and b.strip().isdigit()):
                raise ValueError(f"range {part!r} must be two non-negative integers, e.g. 0..99")
            lo, hi = int(a), int(b)
            if lo > hi:
                raise ValueError(f"range {part!r} is descending")
            spans.append((lo, hi))
        else:
            if not part.isdigit():
                raise ValueError(f"object position {part!r} is not a non-negative integer")
            spans.append((int(part), int(part)))
    bad = set()
    for lo, hi in spans:          # positions outside the input, found before any range is expanded (the first five suffice)
        start = max(lo, n)
        bad.update(range(start, min(hi, start + 4) + 1))
    bad = sorted(bad)
    if bad:
        raise ValueError(f"object positions {bad[:5]} are outside the input (0..{n - 1})")
    for lo, hi in spans:
        out.update(range(lo, hi + 1))
    return sorted(out)


_AD_TEXT = {"support_universe": ("scientific", "all-transactions"), "tie_rule": ("fail-closed", "evict-all-tied")}


def _ad_from_run(mined):
    """Settings rows taken from this run's own result. `R` is the record mine() returned, `E` its
    effective_config. Returns (values, None), or (None, the name of the first field that is missing or of an
    unexpected type). Exact types; nothing is guessed or worked out from another field."""
    R = mined.get("record") if type(mined) is dict else None
    E = R.get("effective_config") if type(R) is dict else None
    if type(E) is not dict:
        return None, "effective_config"
    out = {}
    for key, name in (("support_universe", "support_universe"), ("tie_rule", "tie_policy")):
        v = E.get(key)
        if type(v) is not str or v not in _AD_TEXT[key]:
            return None, key
        out[name] = v
    for key in ("include_single_vertex", "adjust_threshold"):
        if type(E.get(key)) is not bool:
            return None, key
        out[key] = E[key]
    for key in ("measure", "object_id_scheme", "backend"):
        if type(E.get(key)) is not str:
            return None, key
        out[key] = E[key]
    for key, name in (("min_support", "min_support"), ("delta_threshold", "delta_threshold_requested"),
                      ("max_pattern_number", "max_pattern_number")):
        if type(E.get(key)) is not int:
            return None, key
        out[name] = E[key]
    for key in ("final_threshold", "objects"):
        if type(R.get(key)) is not int:
            return None, key
        out[key] = R[key]
    if type(R.get("input_graphs")) is not int:
        return None, "input_graphs"
    out["input_graph_count"] = R["input_graphs"]
    mgs = E.get("max_graph_size")
    if type(mgs) is not str or not mgs.lstrip("-").isdigit() or mgs.count("-") > (1 if mgs.startswith("-") else 0):
        return None, "max_graph_size"
    out["max_graph_size"] = int(mgs)
    return out, None


def effective_regime(sgpminer, mined, graphs, config) -> dict:
    """The settings recorded as effective for this run. Never a statement of what the
    engine executed, and never verified.

    Rows 1-14 except 15 and 16 come from this run's own result (`_ad_from_run`): its record and effective_config.
    The rows still open (object_universe_size and object_universe_sha256, and `serialised_bytes`) are kept exactly as
    before, from a PATTERN-FREE temporary save of the result; its writer is named in `source`. `object_id_method`,
    `object_stable_ids_sha256` and `object_universe_id` have no source in the run's result, so they are null.
    """
    import tempfile
    own, missing = _ad_from_run(mined)
    tmp = tempfile.mkdtemp(prefix="sgp_regime_")
    path = os.path.join(tmp, "result.sgpr")
    try:
        pattern_free = {"patterns": [], "arcs": [], "graph_patterns": [], "record": mined["record"]}
        writer = result_writer._save_result(sgpminer, pattern_free, graphs, path, **config)
        with open(path, "r", encoding="utf-8") as fh:
            doc = json.load(fh)
        uni = doc["universe"]
        kept = {"object_universe_size": len(uni["object_universe"]),
                "object_universe_sha256": hashlib.sha256(json.dumps(
                    uni["object_universe"], separators=(",", ":")).encode()).hexdigest(),
                "serialised_bytes": os.path.getsize(path)}
        if missing is not None:
            return {"derived": False,
                    "reason": f"a value from this run's own result was missing or had an unexpected type: {missing}"}
        return {"derived": True,
                "source": ("this run's own mine() result: support_universe, tie_policy, include_single_vertex, "
                           "min_support, delta_threshold_requested, max_pattern_number, adjust_threshold, backend, "
                           "measure, object_id_scheme, max_graph_size (effective_config); input_graph_count, "
                           "final_threshold, objects (record). Kept as before, from a pattern-free temporary save written "
                           f"by the {writer} writer (not yet taken from this run's result): object_universe_size, "
                           "object_universe_sha256, serialised_bytes. Null (no source in the result): object_id_method, "
                           "object_stable_ids_sha256, object_universe_id. No value here is verified"),
                **{k: own[k] for k in ("support_universe", "tie_policy", "include_single_vertex")},
                "min_support": own["min_support"],
                "delta_threshold_requested": own["delta_threshold_requested"],
                "final_threshold": own["final_threshold"],
                "max_pattern_number": own["max_pattern_number"],
                "adjust_threshold": own["adjust_threshold"],
                "max_graph_size": own["max_graph_size"],
                "backend": own["backend"], "measure": own["measure"],
                "object_id_scheme": own["object_id_scheme"],
                "object_id_method": None,
                "object_stable_ids_sha256": None,
                "input_graph_count": own["input_graph_count"],
                "objects": own["objects"],
                "object_universe_size": kept["object_universe_size"],
                "object_universe_sha256": kept["object_universe_sha256"],
                "object_universe_id": None,
                "serialised_bytes": kept["serialised_bytes"]}
    except Exception as exc:                      # never substitute a guess for the engine's statement
        return {"derived": False, "reason": f"{type(exc).__name__}: {exc}"}
    finally:
        for remove, name in ((os.remove, path), (os.rmdir, tmp)):     # each one, so a missing file still lets the folder go
            try:
                remove(name)
            except OSError:
                pass


def _extent_record(ids, extent):
    ext = [ids[j] for j in extent]
    return {"extent": ext, "extent_size": len(ext),
            "extent_sha256": hashlib.sha256(json.dumps(sorted(ext), separators=(",", ":")).encode()).hexdigest()}


_FOLDER_REPLACED = "the output folder was moved or replaced during the run; no run record was written"
_FOLDER_REPLACED_KEPT = ("the output folder was moved or replaced during the run; a run record may remain in the moved "
                         "folder; do not use it")


_STAGING_LEFT = "; a staging entry of mining_result.json.gz may remain in the output folder; do not use it"
_NAME_APPEARED = "an output name appeared during the run; nothing was replaced and no run record was written"


def _refused(what, text):
    """A refusal before mining: printed to stderr; returns exit code 2."""
    print(f"\n{what}\n  {text}\n\nNothing was mined.", file=sys.stderr)
    return 2


class _FolderReplaced(Exception):
    """The output folder at the given name is no longer the folder this run made."""


class _Folder:
    """The output folder this run made. Where the platform allows it, it is held by a descriptor (opened without
    following a link): it is accepted only if, when opened, it is empty and owned by this user (a folder put in place of
    the new one after its identity was recorded is refused; see docs/OUTPUTS.md for the interval before that); output files are created and published relative to it, and `same()` tells
    whether the name still refers to it. `identity` is the (device, inode) recorded when the folder was made; the opened
    folder must be that one. Elsewhere it is used by name, as before."""

    def __init__(self, path, identity=None):
        self.path, self.fd, self.stat = path, None, None
        if os.open in os.supports_dir_fd and hasattr(os, "O_DIRECTORY") and hasattr(os, "O_NOFOLLOW"):
            self.fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                self.stat = os.fstat(self.fd)
                if identity is not None and (self.stat.st_dev, self.stat.st_ino) != tuple(identity):
                    raise OSError("not the new output folder")
                if self.stat.st_uid != os.geteuid() or os.listdir(self.fd):
                    raise OSError("not the new output folder")
            except BaseException:
                self.close()
                raise

    def same(self):
        if self.fd is None:
            return True
        try:
            return os.path.samestat(os.lstat(self.path), self.stat)
        except OSError:
            return False

    def check(self):
        if not self.same():
            raise _FolderReplaced()

    def close(self):
        if self.fd is not None:
            try:
                os.close(self.fd)
            except OSError:
                pass
            self.fd = None


class _HashedFile(io.RawIOBase):
    """The writing side of one publication's staged file (its descriptor `fd`, never a name; not closed here): counts
    and hashes the bytes as they are written. `name`: the output file's name."""

    def __init__(self, name, fd):
        self.raw = None
        super().__init__()
        self.name = name
        self.raw = io.FileIO(fd, "w", closefd=False)
        info = os.fstat(self.raw.fileno())
        self.identity = (info.st_dev, info.st_ino)            # the staged file: the one published under the name
        self.sha256, self.bytes = hashlib.sha256(), 0

    def writable(self):
        return True

    def write(self, data):
        n = self.raw.write(data)
        if n:
            self.sha256.update(memoryview(data)[:n])
            self.bytes += n
        return n

    def close(self):
        try:
            super().close()
        finally:
            if self.raw is not None:
                self.raw.close()


class _NotVerified(Exception):
    """The publication mechanism found the stored file different from the bytes written (or unreadable)."""


class _NotPublished(Exception):
    """One of the command's JSON files failed and its publication is not confirmed. `name`; `kind` (the failure);
    `report` (what was found after the failure, each entry by its path): nothing at the name ("nothing was published
    under NAME"), an entry found at the name (its publication by this run is not confirmed: never "nothing was
    published"), or a name that could not be checked (unknown: never "nothing was published"); and any staging entry
    that remains or could not be checked. `at_name`, `left`: the paths found or not ruled out (or None)."""

    def __init__(self, name, cause, folder, at_name, staged=None, left=None):
        super().__init__(name)
        self.kind = "the stored file did not verify" if isinstance(cause, _NotVerified) else type(cause).__name__
        found = os.path.join(folder, name)
        self.name, self.at_name = name, None if at_name is None else found
        self.left = None if left is None or staged is None else os.path.join(folder, staged)
        if at_name is None:
            self.report = "nothing was published under " + name
        elif at_name is True:
            self.report = ("%s was not confirmed as published by this run; an entry was found at %s; do not use it"
                           % (name, found))
        else:                                     # the observation failed: unknown, never "nothing was published"
            self.report = "%s could not be checked after the failure (%s); do not use it" % (found, _why(at_name))
        if left is True:
            self.report += "; an entry remains at %s; do not use it" % self.left
        elif self.left is not None:
            self.report += "; %s could not be checked (%s); do not use it" % (self.left, _why(left))


def _why(error):
    return error.strerror or type(error).__name__


class _PublishedUnconfirmed(Exception):
    """One of the command's JSON files was published (verified, under its name), but the folder could not be
    synchronised afterwards: its durability is unconfirmed. Message from the publication mechanism; `name`, `entry`
    (its run-record entry) set by _dump."""


def _dump(path, obj, folder=None, identity=None, **options):
    """Write a new JSON file through the one publication mechanism of the package (sgpminer._publish; the same as
    mining_result.json.gz): staged without a name in the output folder (a named staging file only where the system
    cannot make an unnamed one), fsynced, the stored bytes read back once in bounded pieces (their SHA-256 must equal
    that of the bytes written), and published exclusively under the name (a link of the verified file; an existing name
    is never replaced), then the folder fsynced. Returns its entry for the run record, from the bytes as written and
    verified. With a held output folder, the file is published relative to it. `identity` (a list), if given, receives
    the staged file's (device, inode), which is the file published under the name.
    Raises: FileExistsError (the name exists: nothing replaced); _NotPublished (any other failure: nothing at the
    name, or an entry found there whose publication is not confirmed); _PublishedUnconfirmed (published; the folder
    fsync failed)."""
    import sgpminer
    pub_ = sgpminer._publish
    name = os.path.basename(path)
    held = folder is not None and folder.fd is not None
    if held:
        folder.check()
    dfd, staged = None, None
    try:
        dfd = folder.fd if held else os.open(os.path.dirname(path) or os.curdir,
                                             os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_CLOEXEC", 0))
        # mode 0666 at creation: the kernel applies the umask and a default ACL, as for any new file (v1.5's create)
        with pub_.Publication(dfd, name, writer=pub_.STREAMING, exclusive=True, fail=_NotVerified,
                              unconfirmed=_PublishedUnconfirmed, display=path, mode=0o666) as pub:
            staged = None if pub.staged is None else os.path.join(pub.folder, pub.staged)   # None: unnamed; else its
                                                      # path in the output folder (inside the save's private folder)
            hashed = _HashedFile(name, pub.fd)
            if identity is not None:
                identity.append(hashed.identity)
            with io.TextIOWrapper(io.BufferedWriter(hashed), encoding="utf-8") as fh:
                json.dump(obj, fh, indent=1, **options)
                fh.write("\n")
            entry = {"sha256": hashed.sha256.hexdigest(), "bytes": hashed.bytes}
            pub.commit(entry["sha256"])
        return entry
    except (FileExistsError, _FolderReplaced):
        raise
    except _PublishedUnconfirmed as error:
        error.name, error.entry = name, entry
        raise
    except Exception as error:
        at_name, left = None, None                # each: None (observed absent), True (present) or the OSError
        if dfd is not None:
            at_name = _lexists_at(dfd, name)      # e.g. a failure after the link
            if staged is not None and staged != name:
                left = _lexists_at(dfd, staged)
        else:                                     # the folder was never opened: no observation was made (unknown)
            at_name = OSError(0, "the output folder could not be opened, so nothing was observed")
        raise _NotPublished(name, error, os.path.dirname(path), at_name, staged, left) from error
    finally:
        if dfd is not None and not held:
            os.close(dfd)


def _lexists_at(dfd, name):
    """What is observed at `name` after a failure: None (absent: ENOENT, ENOTDIR), True (an entry), or the OSError
    that prevented the observation (unknown: never taken as absent)."""
    try:
        os.stat(name, dir_fd=dfd, follow_symlinks=False)
        return True
    except OSError as error:
        return None if error.errno in (errno.ENOENT, errno.ENOTDIR) else error


def _make_output_folder(path):
    """Make the new output folder (mode 0700). Returns (None, its (device, inode) taken right after it was made), or
    (why it was refused, None). Nothing that already exists is used. A parent folder that other users can write to
    (group or others, without the sticky bit) is refused before anything is made at the name."""
    name = path.rstrip(os.sep)
    while name.endswith(os.sep + os.curdir):
        name = name[:-2].rstrip(os.sep)
    name = name or path[:1]
    exists = "the output name already exists; choose a new name"
    if os.path.basename(name) in (os.curdir, os.pardir):
        return exists, None
    try:
        parent = os.path.dirname(name)
        if parent:
            os.makedirs(parent, exist_ok=True)
        mode = os.stat(parent or os.curdir).st_mode
    except (OSError, ValueError):
        return "the output folder could not be created", None
    if mode & (stat.S_IWGRP | stat.S_IWOTH) and not mode & stat.S_ISVTX:
        return "the parent folder can be written by other users; choose a parent folder that only you can write to", None
    try:
        os.mkdir(name, 0o700)
    except FileExistsError:
        return exists, None
    except (OSError, ValueError):
        return "the output folder could not be created", None
    try:
        made = os.lstat(name)
    except (OSError, ValueError):
        return "the output folder was moved or replaced before mining", None
    if not stat.S_ISDIR(made.st_mode):
        return "the output folder was moved or replaced before mining", None
    return None, (made.st_dev, made.st_ino)


def _print_all(show):
    """Run show(), which prints, and flush. Returns False if printing failed; nothing is redirected."""
    try:
        show()
        print(end="", flush=True)
        print(end="", file=sys.stderr, flush=True)
        return True
    except (OSError, ValueError):
        return False


def write_v3_outputs(sgpminer, mined, graphs, config, ids, args, record):
    """Contract-v3 files. Every value is taken from the engine result or an engine call; nothing is recomputed here.
    With the output folder held by main() (`args._output_folder`), files are created relative to it."""
    out, outputs = args.output, record["outputs"]
    folder = getattr(args, "_output_folder", None)
    outputs["arcs.json"] = _dump(os.path.join(out, "arcs.json"), folder=folder, obj={
        "output_contract_version": OUTPUT_CONTRACT_V3,
        "relation": "covering relation over the stable patterns of patterns.json",
        "direction": "[general, specific]: pattern indices; the specific pattern's extent is a proper subset of the "
                     "general pattern's extent",
        "arcs": [[int(a), int(b)] for a, b in mined["arcs"]]})
    outputs["graph_patterns.json"] = _dump(os.path.join(out, "graph_patterns.json"), folder=folder, obj={
        "output_contract_version": OUTPUT_CONTRACT_V3,
        "population": "graph patterns passed to the stability step (engine stream)",
        "label_scheme": mined["record"].get("label_scheme_token"),
        "graph_patterns": [{"id": g["id"], "canonical": g["canonical"], "vertex_labels": list(g["vertex_labels"]),
                            "edges": [[int(a), int(b), str(l)] for a, b, l in g["edges"]], **_extent_record(ids, g["extent"])}
                           for g in mined["graph_patterns"]]})
    if args.export_frequent_population:
        keep = ("objects", "object_universe", "min_support", "max_graph_size", "include_single_vertex",
                "support_universe", "object_id_scheme")
        pop_cfg = {k: v for k, v in config.items() if k in keep}
        pop = sgpminer.enumerate_frequent(graphs, None, None, **pop_cfg)
        outputs["frequent_population.json"] = _dump(os.path.join(out, "frequent_population.json"), folder=folder, obj={
            "output_contract_version": FREQUENT_POPULATION_VERSION,
            "population": "ordinary frequent-pattern population (engine enumerate_frequent); stability plays no part",
            "configuration_passed_to_engine": pop_cfg,
            "configuration_note": ("the values passed to the engine's enumerate_frequent, which reports none itself; the "
                                   "mining run's settings are in run_record.json"),
            "support_note": ("extent_size counts objects. With support_universe \"all\", support is counted over all input "
                             "graphs, so a pattern's support can exceed its extent_size; the engine's enumeration does "
                             "not report that count and none is computed here"),
            "counts": {k: pop.get(k) for k in ("enumerated", "output", "pruned")},
            "patterns": [{"id": q["id"],
                          "canonical": sgpminer.canonical_serialization(
                              {"vertex_labels": list(q["vertex_labels"]), "edges": [tuple(e) for e in q["edges"]]}),
                          "vertex_labels": list(q["vertex_labels"]),
                          "edges": [[int(a), int(b), str(l)] for a, b, l in q["edges"]], **_extent_record(ids, q["extent"])}
                         for q in pop["patterns"]]})
        del pop
    if args.export_interchange:
        name = "mining_result.json.gz"
        if folder is not None:
            folder.check()
        args._export_started = True                   # a failure from here on may leave a staging entry (docs/OUTPUTS.md)
        import streaming_interchange
        try:
            writer, digest, size = result_writer._write_result(sgpminer, mined, graphs, os.path.join(out, name),
                                                               config, exclusive=True,
                                                               dir_fd=folder.fd if folder is not None else None)
        except (sgpminer._publish.DurabilityUnconfirmed, streaming_interchange.DurabilityUnconfirmed) as error:
            args._export_started = False              # published (the file is kept); its folder fsync failed
            unconfirmed = _PublishedUnconfirmed(str(error))
            unconfirmed.name, unconfirmed.entry = name, {"sha256": None, "bytes": None}   # not recorded: not returned
            raise unconfirmed from error
        args._export_started = False
        if folder is not None:
            folder.check()
        # streaming: the SHA-256 and count of the bytes written, confirmed by a read of the stored file before
        # publication (E-rc25-24); engine: null (the compiled writer returns no digest)
        outputs[name] = {"sha256": digest, "bytes": size}
        return writer
    return None


def _engine_artifact(sgpminer, located_by, checked):
    """The record's engine_artifact, from the engine file check made before mining (engine_file_check.LIMIT)."""
    return engine_file_check._record_entry(checked, located_by, getattr(sgpminer, "ENGINE_VERSION", None))


def main(argv=None, entry_name="dev_cli", engine_located_by="development PYTHONPATH") -> int:
    tokens = list(argv) if argv is not None else sys.argv[1:]
    parser = build_parser(entry_name)
    args = parser.parse_args(tokens)
    from streaming_interchange import InterchangeError
    try:
        requested = _mining_options(args)
    except InterchangeError as exc:
        parser.error(str(exc))
    if not args.validate_only:
        if args.min_support is None and args.support_percent is None:
            parser.error("one of --min-support or --support-percent is required (unless --validate-only)")
        if args.output is None:
            parser.error("--output is required (unless --validate-only)")
    started = time.time()

    # ---- 1. read and validate the graph population --------------------------------------------
    try:
        population = read_graphs(args.input, args.input_format)
    except GraphInputError as exc:
        return _refused("GRAPH INPUT ERROR", exc)

    n = population["population_size"]
    print(f"input    : {population['input_file']}  [{population['format']}]  {n} graphs")
    print(f"identity : {population_identity(population)[:16]}…")
    if population["format"] == "tve":
        print("           note: .tve carries no graph ids, so extents are reported positionally")
    import re
    if not re.fullmatch(OBJECT_ID_SCHEME_PATTERN, args.object_id_scheme or ""):
        return _refused("OBJECT ID SCHEME ERROR", f"{args.object_id_scheme!r} is not a valid scheme name (letters, "
                        "digits and . _ : + -, 1-64 characters, starting with a letter or digit)")
    if population["format"] == "tve" and args.object_id_scheme != "raw":
        return _refused("OBJECT ID SCHEME ERROR", f"--object-id-scheme {args.object_id_scheme} cannot apply to .tve "
                        "input: its graphs carry positional names only (graph_0, graph_1, ...), not external "
                        "identifiers of any scheme. Use JSON input with explicit ids, or omit the option.")
    universe = None
    if args.object_universe is not None:
        try:
            universe = parse_object_universe(args.object_universe, n)
        except ValueError as exc:
            return _refused("OBJECT UNIVERSE ERROR", exc)
        if not universe:
            return _refused("OBJECT UNIVERSE ERROR", "the object universe is empty")
        print(f"objects  : {len(universe)} of {n} input graphs (object universe {args.object_universe}); "
              "all input graphs are still mined")
    if args.validate_only:
        print("\nInput satisfies the graph contract. Nothing was mined (--validate-only).")
        return 0
    if universe is not None and args.support_percent is not None:
        return _refused("SUPPORT CONFIGURATION ERROR", "--support-percent cannot be combined with --object-universe: "
                        "the percentage's base would depend on the support universe. Give --min-support as an "
                        "absolute count.")
    if universe is not None and args.export_frequent_population and universe != list(range(len(universe))):
        return _refused("FREQUENT POPULATION ERROR", "--export-frequent-population needs an object universe of the "
                        "first input graphs (version 1.0): the engine's frequent enumeration takes no other universe. "
                        "Omit the export or the object universe.")

    # ---- 2. resolve support, OUTSIDE the engine -----------------------------------------------
    try:
        support = resolve_support(
            population_size=n,
            population_identity=f"{population['input_file']} sha256={population['input_sha256'][:16]}",
            requested_percent=args.support_percent,
            requested_absolute=args.min_support,
            pattern_enumeration_cap=args.max_patterns)
    except SupportConfigurationError as exc:
        return _refused("SUPPORT CONFIGURATION ERROR", exc)
    resolved = support["resolved_min_support_count"]
    if args.max_patterns % 2 ** 64 == 0:          # the engine receives the cap as an unsigned 64-bit number
        reason = "0 is not supported" if args.max_patterns == 0 else (
            f"{args.max_patterns} is not supported: the engine would receive it as 0")
        return _refused("PATTERN CAP ERROR", f"--max-patterns {reason}; use a positive pattern cap.")

    if support["request_mode"] == "percent":
        print(f"support  : {support['requested_support_percent']}% of {n} → ceiling → {resolved}")
    else:
        print(f"support  : {resolved} graphs (absolute)")
    if support.get("warning"):
        print(f"  WARNING: {support['warning']}")
    print(f"settings : include_single_vertex {requested['include_single_vertex']}, support_universe "
          f"{requested['support_universe']}, tie_rule {requested['tie_rule']}")

    # ---- 3. mine ------------------------------------------------------------------------------
    import sgpminer
    graphs = engine_graphs(population)
    if universe is None:
        engine_universe = {"objects": n}
        universe_parameter = "objects (default: all input graphs)"
    elif universe == list(range(len(universe))):
        engine_universe = {"objects": len(universe)}          # contiguous prefix: the engine's prefix-form parameter
        universe_parameter = f"objects={len(universe)} (contiguous prefix 0..{len(universe) - 1})"
    else:
        engine_universe = {"objects": 0, "object_universe": universe}
        universe_parameter = "object_universe (explicit input positions)"
    config = {
        **engine_universe, "min_support": resolved, "delta_threshold": args.delta,
        "max_pattern_number": args.max_patterns, "adjust_threshold": True,
        "max_graph_size": -1, **requested, "occurrences": False,
        "object_id_scheme": args.object_id_scheme,
    }

    try:                       # the file at the loaded module's path, checked once, before mining, not repeated after it
        checked = engine_file_check._check_loaded_engine(PACKAGE_ROOT)
    except engine_file_check._EngineFileError as exc:
        return _refused("ENGINE ERROR", exc)
    refused, identity = _make_output_folder(args.output)
    folder = None
    if not refused:
        try:
            folder = _Folder(args.output, identity)
        except OSError:
            refused = "the output folder was moved or replaced before mining"
    if refused:
        return _refused("OUTPUT FOLDER ERROR", refused)
    status, failure_reason, tie_at_cap = "completed", None, False
    t0 = time.time()
    try:
        mined = sgpminer.mine(graphs, **config)
    except Exception as exc:
        name = type(exc).__name__
        if name == "TieUnresolvedError":
            status, failure_reason = "failed_closed_on_boundary_tie", (
                f"an equal-Δ tie straddles the pattern cap of {args.max_patterns}. The engine will not invent a "
                "tie-break, so it stopped rather than returning an arbitrary subset. Raise --max-patterns, or "
                "raise the support to reduce the number of frequent patterns.")
        elif name == "ResourceError":
            status, failure_reason = "resource_limit", str(exc)
        else:
            status, failure_reason = "error", f"{name}: {exc}"
        tie_at_cap = name == "TieUnresolvedError"
        mined = None
    mine_seconds = time.time() - t0

    ids = [g["object_id"] for g in population["graphs"]]

    record = {
        "output_contract_version": OUTPUT_CONTRACT_VERSION,
        "sgp_miner_version": VERSION,
        "run_record_version": RUN_RECORD_VERSION,
        "entry_point": {"name": entry_name},
        "run_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "status": status,
        "failure_reason": failure_reason,
        "input": {
            "file": population["input_file"], "format": population["format"],
            "file_sha256": population["input_sha256"],
            "graph_contract_version": GRAPH_CONTRACT_VERSION,
            "population_identity_sha256": population_identity(population),
            "population_size": n,
            "input_graph_count": n,
            "object_identity": population["object_identity"],
        },
        "object_universe": {
            "requested": args.object_universe if args.object_universe is not None else "all input graphs (default)",
            "object_universe_size": len(universe) if universe is not None else n,
            "engine_parameter": universe_parameter,
            "positions": "0-based input positions in file order",
        },
        "export_options": {"frequent_population": bool(args.export_frequent_population),
                           "interchange": bool(args.export_interchange)},
        "outputs": {},
        "object_ids": {
            "requested_scheme": args.object_id_scheme,
            "requested_scheme_source": ("--object-id-scheme" if any(str(t).startswith("--object-id-scheme")
                                                                    for t in (argv if argv is not None else sys.argv[1:]))
                                        else "default"),
            "effective_scheme": None,
            "effective_method": None,
            "engine_positions": "the engine mines by 0-based input position (file order)",
            "external_identifiers": population["object_identity"],
        },
        "regime": {
            "requested_support_universe": requested["support_universe"],
            "requested_tie_policy": requested["tie_rule"],
            "requested_include_single_vertex": requested["include_single_vertex"],
            "effective": None,
        },
        "single_vertex_patterns": "included" if requested["include_single_vertex"] else "excluded",
        "support": support,
        "min_support_used": resolved,
        "delta": {
            "requested": args.delta,
            "effective": None,
            "threshold_raised_above_requested": None,
            "policy": ("adaptive: if the pattern cap is exceeded and the boundary is separable the engine raises "
                       "Δ and continues; the requested Δ is a floor, not a guarantee"),
        },
        "cap": {
            "pattern_cap": args.max_patterns,
            "cap_reached": None,
            "tie_policy": "see regime.effective.tie_policy (the engine's effective rule, recorded after the run)",
            "cap_reached_basis": ("true if the engine raised Δ (it does so only when the cap is exceeded), if the "
                                  "run failed closed on a boundary tie, or if the returned pattern count is at "
                                  "the cap; the returned count alone understates this after a Δ raise"),
        },
        "environment": {"python": platform.python_version(), "platform": platform.platform()},
    }

    write_record, interchange_writer = True, None
    record["engine_artifact"] = _engine_artifact(sgpminer, engine_located_by, checked)
    if tie_at_cap:
        record["cap"]["cap_reached"] = True
        record["regime"]["effective"] = {"derived": False, "reason": (
            "run did not complete; the engine raised TieUnresolvedError, which only the fail-closed tie rule raises")}
    if mined is not None:
        deltas = [p["delta"] for p in mined["patterns"] if p.get("delta") is not None]
        effective = mined.get("record", {}).get("final_threshold")
        if type(effective) is not int:               # never the requested Delta in its place
            effective = None
        record["engine_version"] = mined.get("record", {}).get("engine_version")
        eff = effective_regime(sgpminer, mined, graphs, config)
        record["regime"]["effective"] = eff
        if eff.get("derived"):
            record["object_ids"]["effective_scheme"] = eff["object_id_scheme"]
            record["object_ids"]["effective_method"] = eff["object_id_method"]
        erec = mined.get("record", {})
        record["object_universe"]["engine_reported_objects"] = erec.get("objects")
        record["object_universe"]["engine_reported_input_graphs"] = erec.get("input_graphs")
        record["delta"]["effective"] = effective
        record["delta"]["threshold_raised_above_requested"] = None if effective is None else effective > args.delta
        record["delta"]["realized_min"] = min(deltas) if deltas else None
        record["delta"]["realized_max"] = max(deltas) if deltas else None
        record["cap"]["cap_reached"] = (record["delta"]["threshold_raised_above_requested"]
                                        or len(mined["patterns"]) >= args.max_patterns)
        record["results"] = {
            "stable_patterns": len(mined["patterns"]),
            "graph_patterns_streamed": len(mined.get("graph_patterns", [])),
        }
        record["seconds"] = round(mine_seconds, 2)
        record["peak_rss_mb"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024

        patterns = []
        for i, p in enumerate(mined["patterns"]):
            ext = _extent_record(ids, p["extent"])
            patterns.append({"index": i, "support": p["support"], "delta": p.get("delta"),
                             "extent_size": ext["extent_size"], "extent": ext["extent"],
                             "extent_sha256": ext["extent_sha256"]})
        obj_ids = [ids[j] for j in (universe if universe is not None else range(n))]
        try:
            record["outputs"]["patterns.json"] = _dump(os.path.join(args.output, "patterns.json"), folder=folder, obj={
                "output_contract_version": OUTPUT_CONTRACT_VERSION, "input_graph_count": n,
                "objects": obj_ids, "patterns": patterns})
            del patterns
            args._output_folder = folder
            interchange_writer = write_v3_outputs(sgpminer, mined, graphs, config, ids, args, record)
        except _FolderReplaced:
            write_record = False                  # the name no longer refers to this run's folder
            status, failure_reason = "error", _FOLDER_REPLACED
        except FileExistsError:
            write_record = False                  # the folder may hold another run's files
            status, failure_reason = "error", _NAME_APPEARED
        except _NotPublished as exc:              # that file: not confirmed as published; the run is not completed
            status, failure_reason = "error", f"the output files could not be completed ({exc.kind}); {exc.report}"
            record.update(status=status, failure_reason=failure_reason)   # entries of files published stay
        except _PublishedUnconfirmed as exc:      # that file is published; the run is not completed
            record["outputs"][exc.name] = exc.entry
            status, failure_reason = "error", f"the output files could not be completed; {exc.name}: {exc}"
            record.update(status=status, failure_reason=failure_reason)
        except Exception as exc:
            status, failure_reason = "error", f"the output files could not be completed ({type(exc).__name__})"
            if getattr(args, "_export_started", False) and hasattr(exc, "published"):
                args._export_started = False      # the publication observed and reports what its final name holds
                failure_reason += "; " + "; ".join([str(exc)] + list(getattr(exc, "__notes__", ())))
            elif getattr(args, "_export_started", False):
                failure_reason += _STAGING_LEFT
            record.update(status=status, failure_reason=failure_reason)   # entries of files completely written stay

    if write_record:
        try:
            # Published only if the name does not exist, never through a link; a failure before publication leaves
            # nothing at the name. A published record is never removed: a record published before the folder was moved
            # stays where it is (docs/OUTPUTS.md). Its status is that of the run when it was written: the run is
            # completed only if this publication and everything after it succeed (exit code 0, no RUN STOPPED).
            _dump(os.path.join(args.output, "run_record.json"), record, folder=folder, sort_keys=True)
            if folder is not None and not folder.same():  # moved while it was written: the record is left in place
                raise _FolderReplaced(True)
        except _FolderReplaced as moved:
            write_record = False
            status, failure_reason = "error", _FOLDER_REPLACED_KEPT if moved.args == (True,) else _FOLDER_REPLACED
        except FileExistsError:
            write_record = False
            status, failure_reason = "error", _NAME_APPEARED
        except _NotPublished as exc:
            write_record = False
            status, failure_reason = "error", f"the run record could not be written ({exc.kind}); {exc.report}; " \
                                              "do not use this folder"
        except _PublishedUnconfirmed as exc:      # the record is published, but the run is not confirmed as completed
            write_record = False
            status, failure_reason = "error", f"run_record.json: {exc}; do not use this folder"
        except Exception as exc:                  # not from the publication (it reports what is at the name itself)
            write_record = False
            status, failure_reason = "error", f"the run record could not be written ({type(exc).__name__}); do not " \
                                              "use this folder"

    if getattr(args, "_export_started", False) and status != "completed" and isinstance(failure_reason, str) \
            and _STAGING_LEFT not in failure_reason:
        failure_reason += _STAGING_LEFT               # the export started and did not finish: on every stop message

    def show():
        if status != "completed":
            print(f"\nRUN STOPPED: {status}\n  {failure_reason}", file=sys.stderr)
        else:
            show_result()
        if write_record:
            print(f"written  : {args.output}/run_record.json")
            for name in record["outputs"]:
                print(f"           {args.output}/{name}")
            if interchange_writer == "engine" and "mining_result.json.gz" in record["outputs"]:
                print("note: mining_result.json.gz was written by the engine; its run-record sha256 is null "
                      "(the stored file was checked against its own content hash before publication)")
        print(f"total    : {round(time.time() - started, 2)}s")

    def show_result():
        if record["delta"]["threshold_raised_above_requested"]:
            print(f"\n*** Δ WAS RAISED: requested {args.delta}, effective {effective}. The pattern cap was "
                  "exceeded and the engine raised the threshold to continue. This result is NOT at the Δ you "
                  "requested.", flush=True)
        print(f"result   : {len(mined['patterns'])} stable patterns, Δ effective {effective}"
              f"{' (RAISED from ' + str(args.delta) + ')' if record['delta']['threshold_raised_above_requested'] else ''}")
        if eff.get("derived"):
            print(f"regime   : support universe {eff['support_universe']}, tie policy {eff['tie_policy']}, "
                  f"{eff['object_universe_size']} objects of {eff['input_graph_count']} input graphs  "
                  "[recorded from this run's result and a temporary save; not verified]")
        else:
            print(f"regime   : effective regime NOT derived ({eff['reason']})")
        print(f"cost     : {record['seconds']}s, peak {record['peak_rss_mb']} MB")

    if folder is not None:
        folder.close()
    if not _print_all(show):
        _print_all(lambda: print("SUMMARY NOT PRINTED: the run record was not changed", file=sys.stderr))
        return 1
    return 0 if status == "completed" else 1

