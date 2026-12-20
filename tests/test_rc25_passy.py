# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Two registered changes. Stand-in engine only (no compiled engine is loaded).

- The memory-saving (streaming) writer stages inside the save's private 0700 folder, the one the engine's writer uses
  (one mechanism, `Publication.private`): a replacing save's temporary name and the named staged file (only where an
  unnamed file cannot be made) are never named in the destination folder. A program acting on names in that folder
  (for example on the earlier `<name>.partial-<hex>` names) can therefore not get its own file removed by the save.
- A NEW mining request's max_graph_size must be -1 (no limit) or 1 ... 2^63-1; 0 and values below -1 are refused with
  ValueError before any engine call, on every mining route, by one rule (`_rules.graph_size_limit`). Stored files and
  their recorded values are read and saved again unchanged.

Numbers outside 1..1000 are built here by arithmetic."""
import copy
import gzip
import hashlib
import json
import os
import stat
import sys
import unittest
from unittest import mock

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "lib")]
import test_python_boundary as _iso  # noqa: E402
import test_rc25_publish as TP  # noqa: E402
import test_mine_checks as MC  # noqa: E402
import test_load_result_checks as LR  # noqa: E402  (its file-hash rule: finish)
setUpModule, tearDownModule = _iso.module_isolation()

P = TP.P
W_BYTES = b"another program's own file"
ONE = 1
ZERO = ONE - ONE
MINUS_ONE = ONE - 2
MINUS_TWO = ONE - 3
LOWEST = -(ONE << 63)                     # the lowest signed 64-bit value
HIGHEST = (ONE << 63) - ONE               # the highest signed 64-bit value
MANY_BELOW = 7 - 1000


def staging_entries(folder, name):
    """The entries of `folder` other than the destination `name`."""
    return sorted(n for n in os.listdir(folder) if n != name)


class PrivateStaging(TP.Base):
    """No staging or temporary entry of the memory-saving writer is named in the destination folder."""

    def save(self, exclusive=False):
        return self.streaming("t.json", TP.document(), exclusive)

    def previous(self):
        with open(self.target, "wb") as fh:
            fh.write(b"previous")

    @property
    def target(self):
        return os.path.join(self.out, "t.json")

    def look(self, seen):
        """A recorder of what the destination folder holds at a step: each entry other than t.json, with its kind and
        mode (a private folder must be a folder of mode 0700)."""
        def record():
            for n in staging_entries(self.out, "t.json"):
                st = os.lstat(os.path.join(self.out, n))
                seen.append((n, stat.S_ISDIR(st.st_mode), stat.S_IMODE(st.st_mode)))
        return record

    def check_seen(self, seen):
        self.assertTrue(seen, "nothing was observed")
        for n, is_dir, mode in seen:
            self.assertNotIn(".partial", n)
            self.assertTrue(n.startswith(".sgp-stage-"), n)
            self.assertTrue(is_dir, n)
            self.assertEqual(mode, 0o700, n)

    def test_the_destination_folder_holds_only_the_private_folder_while_saving(self):
        for unnamed in (True, False):
            for exclusive in (False, True):
                with self.subTest(unnamed=unnamed, exclusive=exclusive):
                    seen, real_verify, real_rename = [], P.verify_stored, P._renameat2
                    record = self.look(seen)

                    def verify(fd, *a):
                        digest = real_verify(fd, *a)
                        record()
                        return digest

                    def rename(*a):
                        record()
                        return real_rename(*a)
                    if not exclusive:
                        self.previous()
                    patches = [mock.patch.object(P, "verify_stored", verify), mock.patch.object(P, "_renameat2", rename)]
                    if not unnamed:
                        patches.append(mock.patch.object(os, "O_TMPFILE", ZERO))
                    first, second, *third = patches
                    with first, second, (third[-1] if third else mock.patch.dict({})):
                        self.save(exclusive)
                    self.assertEqual(TP.read(self.target), TP.document())
                    self.assertEqual(self.entries(), ["t.json"])           # nothing left after the save
                    if unnamed and exclusive:                               # a link of the unnamed file: no entry at all
                        self.assertEqual(seen, [])
                    else:
                        self.check_seen(seen)
                    os.unlink(self.target)

    def act_on_old_names(self, how):
        """Another program, in the instant before the save removes the previous file, acts on every entry of the
        destination folder named like the earlier temporary name (`t.json.partial-...`): `rename` puts its own file over
        it (J10), `recreate` removes it and makes its own file there (J11). Its file is otherwise at `w.own`."""
        own = os.path.join(self.out, "w.own")
        with open(own, "wb") as fh:
            fh.write(W_BYTES)
        real_unlink, done = os.unlink, []

        def unlink(path, *a, **k):
            if not done:
                done.append(True)
                for n in os.listdir(self.out):
                    if n.startswith("t.json.partial-"):
                        if how == "rename":
                            os.rename(own, os.path.join(self.out, n))
                        else:
                            real_unlink(os.path.join(self.out, n))
                            with open(os.path.join(self.out, n), "wb") as fh:
                                fh.write(W_BYTES)
                            real_unlink(own)
            return real_unlink(path, *a, **k)
        return mock.patch.object(P.os, "unlink", unlink), done

    def test_a_program_acting_on_the_old_temporary_name_cannot_get_its_file_removed(self):
        for unnamed in (True, False):
            for how in ("rename", "recreate"):
                with self.subTest(unnamed=unnamed, how=how):
                    self.previous()
                    patch, done = self.act_on_old_names(how)
                    with patch, (mock.patch.dict({}) if unnamed else mock.patch.object(os, "O_TMPFILE", ZERO)):
                        self.save()
                    self.assertEqual(done, [True], "the previous file was not removed")
                    self.assertEqual(TP.read(self.target), TP.document())
                    kept = [n for n in self.entries() if TP.read(os.path.join(self.out, n)) == W_BYTES]
                    self.assertEqual(kept, ["w.own"], "the other program's file was removed or moved")
                    self.assertEqual(self.entries(), ["t.json", "w.own"])
                    for n in self.entries():
                        os.unlink(os.path.join(self.out, n))

    def test_an_interruption_without_cleanup_leaves_no_staged_file_in_the_destination_folder(self):
        """A process stopped hard (no cleanup runs: _release is not reached) at a step of the save: whatever it leaves is
        inside its private 0700 folder, never a staged or temporary file named in the destination folder."""
        def stop(*a, **k):
            raise KeyboardInterrupt("stopped")
        for unnamed in (True, False):
            for step in ("verify_stored", "_renameat2"):
                with self.subTest(unnamed=unnamed, step=step):
                    self.previous()
                    with mock.patch.object(P, step, stop), mock.patch.object(P.Publication, "_release", lambda *a: None), \
                            (mock.patch.dict({}) if unnamed else mock.patch.object(os, "O_TMPFILE", ZERO)), \
                            self.assertRaises(KeyboardInterrupt):
                        self.save()
                    self.assertEqual(TP.read(self.target), b"previous")    # the destination is untouched
                    left = staging_entries(self.out, "t.json")
                    if unnamed and step == "verify_stored":
                        self.assertEqual(left, [])                          # the unnamed file has no name
                    for n in left:
                        st = os.lstat(os.path.join(self.out, n))
                        self.assertTrue(n.startswith(".sgp-stage-") and stat.S_ISDIR(st.st_mode), n)
                        self.assertEqual(stat.S_IMODE(st.st_mode), 0o700)
                    for n in left:
                        folder = os.path.join(self.out, n)
                        for m in os.listdir(folder):
                            os.unlink(os.path.join(folder, m))
                        os.rmdir(folder)
                    os.unlink(self.target)

    def test_an_interruption_with_cleanup_leaves_nothing(self):
        def stop(*a, **k):
            raise KeyboardInterrupt("stopped")
        for unnamed in (True, False):
            for step in ("verify_stored", "_renameat2"):
                with self.subTest(unnamed=unnamed, step=step):
                    self.previous()
                    with mock.patch.object(P, step, stop), self.assertRaises(KeyboardInterrupt), \
                            (mock.patch.dict({}) if unnamed else mock.patch.object(os, "O_TMPFILE", ZERO)):
                        self.save()
                    self.assertEqual(self.entries(), ["t.json"])
                    self.assertEqual(TP.read(self.target), b"previous")
                    os.unlink(self.target)

    def test_the_published_bytes_and_digest_are_those_written(self):
        for unnamed in (True, False):
            for exclusive in (False, True):
                with self.subTest(unnamed=unnamed, exclusive=exclusive):
                    if not exclusive:
                        self.previous()
                    with (mock.patch.dict({}) if unnamed else mock.patch.object(os, "O_TMPFILE", ZERO)):
                        got = self.save(exclusive)
                    self.assertEqual(got, hashlib.sha256(TP.document()).hexdigest())
                    self.assertEqual(TP.read(self.target), TP.document())
                    self.assertEqual(self.entries(), ["t.json"])
                    os.unlink(self.target)


class GraphSizeLimit(unittest.TestCase):
    """E-rc25-51: every mining route (the four routes of test_mine_checks for both package copies, and
    orchestration.mine_by_group) refuses 0 and values below -1 before the engine; -1 and 1 ... 2^63-1 reach it."""
    setUp = MC.Checks.setUp
    accepted = MC.Checks.accepted
    refused = MC.Checks.refused

    def by_group(self, s, value):
        self.calls.clear()
        return s.orchestration.mine_by_group([MC.graph(), MC.graph()], {"g": [ZERO, ONE]}, max_graph_size=value)

    def test_zero_and_values_below_minus_one_are_refused_before_the_engine(self):
        for value in (ZERO, MINUS_TWO, MANY_BELOW, LOWEST):
            self.refused([MC.graph()], {"max_graph_size": value}, ValueError, "")
            for route, s, _ in self.routes[::4]:
                with self.subTest(route=route.replace(" mine", " mine_by_group"), value=value):
                    with self.assertRaises(ValueError) as cm:
                        self.by_group(s, value)
                    self.assertEqual(self.calls, [])
                    self.assertIn("'max_graph_size' must be -1 (no limit) or from 1 to", str(cm.exception))

    def test_minus_one_and_positive_values_reach_the_engine_unchanged(self):
        for value in (MINUS_ONE, ONE, 1000, HIGHEST):
            self.accepted([MC.graph(), MC.graph()], {"max_graph_size": value})
            for route, s, _ in self.routes[::4]:
                with self.subTest(route=route.replace(" mine", " mine_by_group"), value=value):
                    self.by_group(s, value)
                    self.assertEqual([c[1]["max_graph_size"] for c in self.calls], [value])

    def test_the_rule_is_one_function_of_the_rules_module(self):
        for route, s, _ in self.routes[::4]:
            with self.subTest(route=route):
                R = s._r
                self.assertEqual(R.graph_size_limit(MINUS_ONE), MINUS_ONE)
                self.assertEqual(R.graph_size_limit(HIGHEST), HIGHEST)
                for value in (ZERO, MINUS_TWO, LOWEST):
                    with self.assertRaises(R.Refusal) as cm:
                        R.graph_size_limit(value)
                    self.assertEqual((cm.exception.rule, cm.exception.kind), ("R04", "value"))
                    with self.assertRaises(R.Refusal):
                        R.count(value, "max_graph_size")
                with self.assertRaises(R.Refusal) as cm:          # outside the signed 64-bit range: the range rule first
                    R.count(HIGHEST + ONE, "max_graph_size")
                self.assertIn("must be from", str(cm.exception))


DATA = os.path.join(HERE, "data", "interchange_1x")


def result_of(doc):
    """The mining result a 1.x file holds, as mine() returns it, with the settings to save it again."""
    mp, u, sc, ns = doc["mining_parameters"], doc["universe"], doc["scientific"], doc["non_scientific"]
    ls = mp["label_scheme"]
    rec = {"objects": u["objects"], "input_graphs": u["input_graph_count"], "final_threshold": sc["final_threshold"],
           "object_universe": list(u["object_universe"]), "engine_version": doc["engine_version"],
           "provenance": doc["provenance"], "wall_seconds": float(ns["wall_seconds"]),
           "diagnostics": {k: float(v) for k, v in ns["diagnostics"].items()}, "label_scheme_token": ls["token"]}
    gps = [{k: g[k] for k in ("id", "canonical", "vertex_labels", "extent")} | {"edges": [list(e) for e in g["edges"]]}
           for g in sc["graph_patterns"]]
    pats = [{"extent": p["extent"], "delta": p["delta"], "support": len(p["extent"])} for p in sc["patterns"]]
    cfg = {k: mp[k] for k in ("min_support", "delta_threshold", "max_pattern_number", "adjust_threshold",
                              "include_single_vertex", "support_universe", "tie_rule")}
    cfg["max_graph_size"] = int(mp["max_graph_size"])
    if mp["object_universe"]:
        cfg["object_universe"] = list(mp["object_universe"])
    else:
        cfg["objects"] = mp["objects"]
    scheme = {k: ls[k] for k in ("name", "vertex_attributes", "edge_attributes")}
    return {"patterns": pats, "arcs": [list(a) for a in sc["arcs"]], "graph_patterns": gps, "record": rec}, cfg, scheme


class StoredValues(_iso.Base):
    """A stored file with a historical max_graph_size (0, -2, the lowest signed 64-bit value) is loaded with its
    recorded value and saved again byte-identically by the memory-saving writer: the narrowing applies to new mining
    requests only."""

    def test_a_historical_value_loads_and_saves_again_unchanged(self):
        import streaming_interchange as si
        with open(os.path.join(DATA, "MANIFEST.json"), encoding="utf-8") as fh:
            graphs = json.load(fh)["graphs"]
        with open(os.path.join(DATA, "all_default_streaming.json"), "rb") as fh:
            original = json.loads(fh.read())
        for value in (ZERO, MINUS_TWO, LOWEST):
            with self.subTest(value=value):
                doc = copy.deepcopy(original)
                doc["mining_parameters"]["max_graph_size"] = str(value)
                data = LR.finish(doc)
                path = os.path.join(self._tmp, "h%d.json" % value)
                with open(path, "wb") as fh:
                    fh.write(data)
                loaded = self.s.load_result(path)
                self.assertEqual(loaded["record"]["effective_config"]["max_graph_size"], str(value))
                result, cfg, scheme = result_of(json.loads(data))
                for suffix in (".json", ".json.gz"):
                    out = path + ".again" + suffix
                    si.save_result_streaming(result, graphs, out, scheme, **cfg)
                    again = TP.read(out)
                    self.assertEqual(gzip.decompress(again) if suffix.endswith(".gz") else again, data)


if __name__ == "__main__":
    unittest.main()
