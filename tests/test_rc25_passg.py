# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Pass G: the eight public lib names removed in rc25 Passes A/B are back with their v1.5 signatures
and behaviour: graph_input.read_json, read_tve; streaming_interchange.Lazy, emit, esc, object_stable_id_fallback;
support_resolver.cap_reached_message, percent_interval_for. Each is compared with v1.5's own output on a few
representative inputs (valid and refused); the references were produced by v1.5's lib (rc24v15) with the same stand-in
engine and are kept in tests/data/v15_reference/passg_public_names.json. Stand-in engine only."""
import importlib, inspect, json, os, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
REFERENCE = os.path.join(DATA, "v15_reference", "passg_public_names.json")
SIGNATURES = {"graph_input.read_json": "(path: 'str') -> 'Dict[str, Any]'",
              "graph_input.read_tve": "(path: 'str') -> 'Dict[str, Any]'",
              "streaming_interchange.Lazy": "(make)", "streaming_interchange.emit": "(v)",
              "streaming_interchange.esc": "(s)",
              "streaming_interchange.object_stable_id_fallback": "(graph, token, graph_contract)",
              "support_resolver.cap_reached_message": "(record: 'Dict[str, Any]') -> 'str'",
              "support_resolver.percent_interval_for":
                  "(target_support: 'int', population_size: 'int') -> 'Dict[str, str]'"}


# E-rc25-11 (registered): an integer outside 0 to 2**64 - 1 is refused before any byte of it is written. v1.5's emit wrote
# 2**64 and yielded a negative number's digits before refusing it; these three cases take the row's outcome instead.
REGISTERED = {"emit 1": ["raise", "InterchangeError", "not an unsigned 64-bit number", "[b'[', b'0', b',']"],
              "emit 5": ["raise", "InterchangeError", "not an unsigned 64-bit number", "[]"],
              "emit 6": ["raise", "InterchangeError", "not an unsigned 64-bit number", "[b'[', b'1', b',']"]}


def tve_reader(path):
    """A stand-in for the engine's .tve reader (t / v id label / e source target label)."""
    graphs = []
    with open(path, "rb") as fh:
        for line in fh.read().split(b"\n"):
            p = line.split()
            if not p:
                continue
            if p[0] == b"t":
                graphs.append({"vertex_labels": [], "edges": []})
            elif p[0] == b"v":
                graphs[-1]["vertex_labels"].append(p[2].decode("utf-8"))
            elif p[0] == b"e":
                graphs[-1]["edges"].append((int(p[1]), int(p[2]), p[3].decode("utf-8")))
    return graphs


def _outcome(call):
    try:
        return ["ok", repr(call())]
    except Exception as e:
        return ["raise", type(e).__name__, str(e)]


def _pieces(emit, value):
    out = []
    try:
        for piece in emit(value):
            out.append(piece)
        return ["ok", repr(out)]
    except Exception as e:
        return ["raise", type(e).__name__, str(e), repr(out)]


def observe(gi, si, sr, folder):
    """{case: outcome} of the eight names on the representative inputs; `folder` is an empty private folder."""
    def write(name, data):
        path = os.path.join(folder, name)
        with open(path, "wb") as fh:
            fh.write(data)
        return path
    with open(os.path.join(DATA, "generic_40.json"), "rb") as fh:
        generic_json = fh.read()
    with open(os.path.join(DATA, "generic_40.tve"), "rb") as fh:
        generic_tve = fh.read()
    json_inputs = {"generic_40": generic_json,
                   "small": json.dumps({"graphs": [{"id": "a", "vertex_labels": ["A", "B"], "edges": [[0, 1, "x"]]},
                                                   {"id": 7, "vertex_labels": ["é"]}],
                                        "metadata": {"k": "v"}}).encode("utf-8"),
                   "top_level_list": b'[{"object_id": "g", "vertex_labels": ["A"]}]',
                   "not_json": b"{", "empty": b"[]", "not_utf8": b"\xff[]", "no_list": b'{"graphs": 3}',
                   "repeated_key": b'{"graphs": [{"id": "a", "id": "b", "vertex_labels": ["A"]}]}',
                   "unknown_edge_key": b'{"graphs": [{"id": "a", "vertex_labels": ["A", "B"], '
                                       b'"edges": [{"source": 0, "target": 1, "colour": "x"}]}]}'}
    tve_inputs = {"generic_40": generic_tve, "small": b"t # 0\nv 0 A\nv 1 B\ne 0 1 x\nt # 1\nv 0 C\n",
                  "empty": b"", "no_vertex": b"t # 0\nt # 1\nv 0 A\n"}
    out = {}
    for name, data in json_inputs.items():
        out["read_json " + name] = _outcome(lambda: gi.read_json(write(name + ".json", data)))
    out["read_json missing"] = _outcome(lambda: gi.read_json(os.path.join(folder, "missing.json")))
    for name, data in tve_inputs.items():
        out["read_tve " + name] = _outcome(lambda: gi.read_tve(write(name + ".tve", data)))
    out["read_tve missing"] = _outcome(lambda: gi.read_tve(os.path.join(folder, "missing.tve")))
    for i, s in enumerate(("abc", 'a"b\\c\n\t\r\x01\x08\x0c\x1f\x7f', "é中", "", b"\x00\xff\"", 5)):
        out["esc %d" % i] = _outcome(lambda: si.esc(s))
    make = lambda: iter([1, "y", {"k": []}])                  # noqa: E731
    lazy = si.Lazy(make)
    out["Lazy"] = ["ok", repr((lazy.make is make, type(lazy).__slots__, hasattr(lazy, "__dict__")))]
    for i, v in enumerate(({"b": [1, 2, {"z": True, "a": False}], "a": "x\n", "é": si.Lazy(make), "": ()},
                           (0, 18446744073709551616), [si.Lazy(lambda: iter(()))], True, "q", -3, [1, -2], 1.5,
                           {"k": None}, [b"x"])):
        out["emit %d" % i] = _pieces(si.emit, v)
    graphs = [{"vertex_labels": ["A"], "edges": []},
              {"vertex_labels": ["A", "B", "C"], "edges": [[2, 0, "x"], [0, 1, "y"]]},
              {"vertex_labels": ["é", "中", "A"], "edges": [(1, 0, "ß"), (2, 1, "e")]},
              {"vertex_labels": [], "edges": []},
              {"vertex_labels": ["A", "A"], "edges": [[1, 0, "b"], [0, 1, "a"], [0, 1, "é"]], "object_id": "o"}]
    for i, g in enumerate(graphs):
        for token in ("raw", "té-1"):
            for contract in ("GC1", "GCé"):
                out["fallback %d %s %s" % (i, token, contract)] = _outcome(
                    lambda: si.object_stable_id_fallback(g, token, contract))
    records = {"percent": sr.resolve_support(population_size=5075, population_identity="synthetic train",
                                             requested_percent="4.9134"),
               "absolute": sr.resolve_support(population_size=40, population_identity="generic 40",
                                              requested_absolute=7),
               "one": sr.resolve_support(population_size=3, population_identity="three", requested_absolute=1)}
    for name, record in records.items():
        out["cap_reached_message " + name] = _outcome(lambda: sr.cap_reached_message(record))
    for target, size in ((250, 5075), (500, 5075), (1, 7), (3, 3), (254, 5080)):
        out["percent_interval_for %d %d" % (target, size)] = _outcome(lambda: sr.percent_interval_for(target, size))
    return {case: [x.replace(folder, "FOLDER") for x in v] for case, v in out.items()}   # the private folder's name


def setUpModule():
    sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "lib")]
    import test_python_boundary as iso
    setUpModule.iso = iso
    setUpModule.restore = iso.module_isolation()
    setUpModule.restore[0]()


def tearDownModule():
    setUpModule.restore[1]()


class PublicNamesAsInV15(unittest.TestCase):
    def setUp(self):
        iso = setUpModule.iso
        iso.engine_not_loaded()
        self.s, self.e = iso.load_package()
        self.s._read_graph_file = tve_reader
        self.gi, self.si, self.sr = (importlib.import_module(m) for m in
                                     ("graph_input", "streaming_interchange", "support_resolver"))
        self.folder = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.folder, ignore_errors=True)
        setUpModule.iso.engine_not_loaded()

    def test_the_eight_names_have_their_v15_signatures(self):
        mods = {"graph_input": self.gi, "streaming_interchange": self.si, "support_resolver": self.sr}
        for route, want in SIGNATURES.items():
            with self.subTest(route=route):
                module, name = route.split(".")
                self.assertEqual(str(inspect.signature(getattr(mods[module], name))), want)

    def test_the_eight_names_give_v15s_outputs(self):
        with open(REFERENCE, encoding="utf-8") as fh:
            want = json.load(fh)
        got = observe(self.gi, self.si, self.sr, self.folder)
        self.assertEqual(sorted(got), sorted(want))
        for case in sorted(want):
            with self.subTest(case=case):
                self.assertEqual(got[case], REGISTERED.get(case, want[case]))
        for case in REGISTERED:                       # v1.5 wrote these digits (the row's "before")
            self.assertNotEqual(want[case], REGISTERED[case])

    def test_the_valid_cases_are_accepted(self):
        """The twin of the refused cases: the valid inputs give a result (so an agreement on refusals is not all)."""
        with open(REFERENCE, encoding="utf-8") as fh:
            want = json.load(fh)
        for case in ("read_json generic_40", "read_json small", "read_tve generic_40", "read_tve small", "esc 0",
                     "emit 0", "fallback 2 raw GC1", "cap_reached_message percent", "percent_interval_for 250 5075"):
            with self.subTest(case=case):
                self.assertEqual(want[case][0], "ok")

    def test_no_engine_call_is_made(self):
        observe(self.gi, self.si, self.sr, self.folder)
        self.assertEqual([c[0] for c in self.e.CALLS], [])


if __name__ == "__main__":
    unittest.main()
