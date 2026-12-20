# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""REAL engine, VALID data only: the accepted cases of the save routes' supported-input contract (docs/MANUAL.md, "Supported
input types"), from the matrix that save_contract_matrix_support.generate() makes from tests/save_contract.tsv. Every refusal
is checked in test_save_contract_matrix.py, where no compiled engine is loaded; no refused case is run here.

A: every accepted representation is written by the real writers, as .json and as .json.gz (gzip bytes if and only if the name
   ends in .gz), with the bytes of the field's plain form on the same route (and of the unchanged result, except where the
   plain form is itself another valid input: PLAIN_DIFFERS); the eight save routes give the same bytes (R1 to R7: the
   result file; R8, fca.save: the concept-set file, compared with its own plain form). The graphs of load_result(path, graphs)
   in every accepted representation give the plain loaded result.
D: every file written in A by R1, R4 and R7 is loaded by load_result(path) and load_result(path, graphs), and every R8 file by
   fca.load; each gives the result (or concept set) of the plain form.
G: controls. The plain form is accepted with the reference bytes; one changed extent member (a valid member, but not the
   run's result) must change the bytes or be refused. That changed result is never given to a compiled function: on the
   memory-saving routes (R1 to R3) the writer builds its bytes in Python and only label_scheme_token, which reads the label
   scheme only, may be called; on R4 to R8 the compiled writer is replaced by a recorder for that case, and the result it
   would have received must differ from the plain form's.

While a case runs, PlainGuard wraps every compiled function the engine package exposes: a call whose arguments are not
plain data (exact dict, list, tuple, str, int, float, bool or None; True and False only as the value of a boolean
setting; a range only as an object universe) fails the case without reaching the compiled function. Linux only, as the other real-engine tests."""
import copy, gzip, hashlib, os, shutil, sys, tempfile, types, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_native_controls as N  # noqa: E402
sgpminer = N.sgpminer
import sgp_miner_api  # noqa: E402
import result_writer  # noqa: E402
import streaming_interchange  # noqa: E402
import save_contract_matrix_support as M  # noqa: E402

BOOL_KEYS = {"occurrences", "include_single_vertex", "adjust_threshold", "collect_occurrences", "intents"}   # the boolean settings
CANONICAL = {"SEQ": "list", "MAP": "dict", "W": "same", "X": "same", "B": "true", "ROW": "pair_list", "DICTROW": "ok_lists",
             "CFGW": "int_subclass_lying", "ALIAS": "both_true", "PV": "same", "F": "float", "ATTR": "attr_ok",
             # the rc21 frozen matrix's kinds (see the save contract, tests/save_contract.tsv): each one's plain form
             "CFG": "dict", "FILE": "valid", "IDDIG": "valid", "IDSTORED": "valid", "IDTOK": "valid", "NAMES": "known_names",
             "OID": "same", "OIDS": "absent", "ORDER": "valid_inputs_in_order", "OSRC": "valid", "PROVSET": "absent",
             "RUNCFG": "effective_config_absent", "SCHEME": "raw_lists", "SPELL": "same"}
# The rc21 matrix's baselines other than the fixture's two (save_contract_matrix_support.build): the loaded result, labelled
# graphs with adapter object IDs, and attributed graphs (memory-saving routes only, O1).
BASELINE_ROUTES = dict({b: ("R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8") for b in ("sources", "nosources", "loaded",
                                                                                    "adapter")},
                       attributed=("R1", "R2", "R3"))
# Accepted variants that are another VALUE of the field, not another representation of its plain form: written and loaded
# (A and D), but not compared with the field's plain form.
VALUE_VARIANTS = {("C3b", "both_false"), ("R16dv", "int"), ("R17w", "int")}
WRITERS = ("save_result", "fca_save_concept_set")
# Fields whose plain form is itself a different valid input from the baseline, so its bytes may differ from the baseline's
# (every representation of the field must still give the bytes of the field's plain form): C3, a boolean setting given as
# True, on every route; C6, a settings object universe [0, 1], on fca.save, whose concept-set file records the declared
# universe (the result file does not).
# The provenance and measurement rows add or change a written value, and G5 writes attributed graphs.
PLAIN_DIFFERS = dict({r: ("C3", "C3b", "R16pv", "R16dv", "R17w", "G5") for r in ("R1", "R2", "R3", "R4", "R5", "R6", "R7")},
                     R8=("C2a", "C3", "C3b", "C6", "C6e", "R16pv", "R16dv", "R17w"))


# rc25 registered differences (Pass I) that take an accepted case of
# the rc21 matrix out of this valid-only module (its A cases, and the D cases that load their files):
# - E-rc25-28: an object written to deceive (LyingStr, LyingInt: the variants below) is out of scope and its
#   outcome is not compared, as in test_save_contract_matrix.py. The honest-subclass variants (list/tuple/dict
#   *_subclass_lying*, honest since E-rc25-28) keep their outcome and stay here.
# - E-rc25-04(b): a true/false setting given as anything but exactly True or False is refused on every route in the
#   route's class (T-BOOL): a refused case, checked without the engine in test_save_contract_matrix.registered().
LYING_VARIANTS = {"str_subclass_lying", "int_subclass_lying"}                                  # E-rc25-28
NON_BOOL_TRUE_FALSE = ("one", "truthy_text", "truth_raises", "both_truthy_equal")               # E-rc25-04(b)


def registered_out(case):
    """True for a case that E-rc25-28 or E-rc25-04(b) takes out of this module (see above)."""
    return case.variant in LYING_VARIANTS or (case.field_id in ("C3", "C3b") and case.variant in NON_BOOL_TRUE_FALSE)


class Reached(BaseException):
    """Raised by the recorder that replaces the compiled writer for a G mismatch case on R4 to R8."""


def _plain(value, key=None, depth=0):
    if depth > 40:
        return False
    kind = type(value)
    if kind is bool:
        return key in BOOL_KEYS
    if kind in (str, int, float) or value is None:
        return True
    if kind is range:                                  # an object universe may be a range (contract: Rg)
        return key == "object_universe"
    if kind is dict:
        return all(type(k) is str and _plain(v, k, depth + 1) for k, v in dict.items(value))
    if kind in (list, tuple):
        return all(_plain(v, key if key in BOOL_KEYS else None, depth + 1) for v in value)
    return False


class PlainGuard:
    """Wraps every compiled function the engine package and its modules expose (see the module text). With
    `record_writers`, the compiled result and concept-set writers are replaced by a recorder that raises Reached."""

    def __init__(self, record_writers=False):
        self.record_writers = record_writers

    def __enter__(self):
        compiled = sys.modules["sgpminer._sgpminer"]
        real = {id(v): (k, v) for k, v in vars(compiled).items() if isinstance(v, types.BuiltinFunctionType)}
        self.calls, self.bad, self.recorded, self.saved = [], [], [], []
        for module in [compiled, sgpminer, sgpminer.fca, sgpminer.orchestration]:
            for name, value in list(vars(module).items()):
                if id(value) in real:
                    self.saved.append((module, name, value))
                    setattr(module, name, self._wrap(*real[id(value)]))
        if not any(m is compiled and n == "save_result" for m, n, _ in self.saved):
            raise AssertionError("guard: the compiled result writer was not found")
        return self

    def _wrap(self, name, function):
        def wrapped(*args, **kwargs):
            self.calls.append(name)
            named = list(args)
            if name == "fca_save_concept_set" and len(named) > 2 and type(named[2]) is bool:
                named[2] = None                        # its `intents` argument is a boolean setting
            if not (_plain(named) and _plain(dict(kwargs))):
                self.bad.append(name)
                raise AssertionError("guard: arguments that are not plain data reached %s" % name)
            if self.record_writers and name in WRITERS:
                self.recorded.append((name, args, kwargs))
                raise Reached(name)
            return function(*args, **kwargs)
        return wrapped

    def __exit__(self, *exc):
        for module, name, value in self.saved:
            setattr(module, name, value)
        return False


def save(route, result, graphs, settings, folder, name):
    """Writes with one route into the empty `folder` under `name`; returns the bytes written."""
    target = os.path.join(folder, name)
    settings = dict(settings)
    if route in ("R1", "R4"):
        with mock.patch.object(result_writer, "SELECTED", "streaming" if route == "R1" else "engine"):
            got = sgp_miner_api.save_result(result, graphs, target, **settings)
        assert got == ("streaming" if route == "R1" else "engine"), got
    elif route in ("R2", "R3", "R5", "R6"):
        with mock.patch.object(result_writer, "SELECTED", "streaming" if route in ("R2", "R3") else "engine"):
            if route in ("R2", "R5"):
                result_writer._write_result(sgpminer, result, graphs, target, settings, exclusive=True)
            else:
                fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    result_writer._write_result(sgpminer, result, graphs, target, settings, exclusive=True, dir_fd=fd)
                finally:
                    os.close(fd)
    elif route == "R7":
        sgpminer.save_result(result, graphs, target, **settings)
    elif route == "R8":
        sgpminer.fca.save(graphs, result, target, **settings)
    else:
        raise ValueError(route)
    assert sorted(os.listdir(folder)) == [name], os.listdir(folder)
    with open(target, "rb") as fh:
        data = fh.read()
    assert (data[:2] == b"\x1f\x8b") == name.endswith(".gz"), "gzip bytes if and only if the name ends in .gz"
    return data


def concepts(cs):
    return M.canon({k: v for k, v in vars(cs).items()})


def with_attributed_digest(result, graphs, settings):
    """rc25 (E-rc25-21, E28): an attributed save without record['input_graphs_sha256'] is refused (checked, without the
    engine, in test_save_contract_matrix.registered). The valid attributed result carries the graphs' digest under the
    run's scheme, as the run's own result does (E-rc25-18); it is accepted with v1.5's bytes of the result without it
    (E-rc25-19). The digest is derived by the package's one rule (sgpminer._rules), as test_single_reader_checks does."""
    r = sgpminer._r
    result["record"]["input_graphs_sha256"] = r.graphs_digest(r.read_graphs(graphs), r.scheme(settings.get("label_scheme")))


class ValidMatrix(unittest.TestCase):
    maxDiff = 2000

    @classmethod
    def setUpClass(cls):
        if not sys.platform.startswith("linux"):
            raise unittest.SkipTest("Linux only")
        cls.cases = M.generate()
        cls.fx = M.fixture()
        cls.kind = {r["id"]: r["kind"] for r in M.read_contract()[1]}
        cls.dir = tempfile.mkdtemp(prefix="sgp_contract_valid_")
        cls.n = 0
        try:
            cls._references()
        except BaseException:
            shutil.rmtree(cls.dir, ignore_errors=True)
            raise

    @classmethod
    def _references(cls):
        cls.ref = {}                                   # (baseline, route, name) -> plain bytes
        for base, routes in BASELINE_ROUTES.items():
            for route in routes:
                for name in ("out.json", "out.json.gz"):
                    r, g, s = cls._baseline(base)
                    with PlainGuard():
                        cls.ref[base, route, name] = save(route, r, g, s, cls.folder(), name)

    @classmethod
    def _baseline(cls, base):
        """(result, graphs, settings) of a baseline's plain form: fresh copies, as save_contract_matrix_support.build makes
        them before a case's change."""
        b = cls.fx[base if base in ("sources", "nosources") else "sources"]
        result = copy.deepcopy(b["loaded"] if base == "loaded" else b["mined"])
        graphs, settings = copy.deepcopy(b["graphs"]), copy.deepcopy(cls.fx["settings"])
        if base == "attributed":
            graphs = M.attributed_graphs(graphs)
        if base in ("attributed", "adapter"):
            if base == "adapter":
                for i, g in enumerate(graphs):
                    g["object_id"] = "o%d" % i
            del result["record"]["input_graphs_sha256"]
            settings["object_id_scheme"] = "s"
            result["record"]["effective_config"]["object_id_scheme"] = "s"
        if base == "attributed":
            with_attributed_digest(result, graphs, settings)
        return result, graphs, settings

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)

    @classmethod
    def folder(cls):
        cls.n += 1
        path = os.path.join(cls.dir, "f%d" % cls.n)
        os.mkdir(path)
        return path

    def test_v0_the_plain_form_gives_the_same_bytes_on_every_result_route(self):
        for base in ("sources", "nosources"):
            for name in ("out.json", "out.json.gz"):
                first = self.ref[base, "R1", name]
                for route in ("R2", "R3", "R4", "R5", "R6", "R7"):
                    self.assertEqual(self.ref[base, route, name], first, (base, route, name))
                self.assertNotEqual(self.ref[base, "R8", name], first)
            self.assertEqual(gzip.decompress(self.ref[base, "R1", "out.json.gz"]), self.ref[base, "R1", "out.json"])

    def _written(self):
        """A: {case: {name: bytes}} for every accepted save-route case (computed once)."""
        if getattr(type(self), "_a", None) is None:
            out, failures = {}, []
            for case in [c for c in self.cases if c.prop == "A" and c.route != "L2" and not registered_out(c)]:
                got = {}
                for name in ("out.json", "out.json.gz"):
                    r, g, s, counter, info = M.build(case, self.fx)    # fresh inputs for each file
                    if case.baseline == "attributed":
                        with_attributed_digest(r, g, s)
                    try:
                        with PlainGuard() as guard:
                            got[name] = save(case.route, r, g, s, self.folder(), name)
                    except Exception as e:             # noqa: BLE001
                        failures.append("%s %s %s %s: %s %r" % (case.case, case.field_id, case.variant, case.route,
                                                                type(e).__name__, str(e)[:200]))
                        break
                    if guard.bad or counter.calls:
                        failures.append("%s: not plain data reached %s / iterated %d" % (case.case, guard.bad, counter.calls))
                out[case.case] = got
            type(self)._a, type(self)._a_failures = out, failures
        return self._a, self._a_failures

    def test_v1_every_accepted_representation_is_written_with_the_plain_bytes_A(self):
        written, failures = self._written()
        failures = list(failures)
        by = {}
        for case in [c for c in self.cases if c.prop == "A" and c.route != "L2" and not registered_out(c)]:
            by.setdefault((case.field_id, case.locator, case.route, case.baseline), {})[case.variant] = case
        for (fid, locator, route, base), variants in sorted(by.items()):
            canon = CANONICAL[self.kind.get(fid, "DICTROW" if fid in ("R12", "R12s") else "W")]
            if fid == "R12s":
                canon = "list"
            if fid == "R12" and base == "nosources":
                canon = "ok_no_sources_empty"
            if fid == "R17t" and base == "sources":     # rc21: a token is 'valid' on the loaded baseline; on a mined
                canon = "absent_on_mined"               # result its plain form is the record without one
            ref_case = variants.get(canon)
            if ref_case is None or ref_case.case not in written:
                failures.append("%s %s %s: no %s form" % (fid, locator, route, canon))
                continue
            for variant, case in variants.items():
                for name in ("out.json", "out.json.gz"):
                    got = written.get(case.case, {}).get(name)
                    if got is None:
                        continue                       # already listed as a failure
                    ref = written[ref_case.case][name]
                    if (fid, variant) in VALUE_VARIANTS:
                        continue
                    if got != ref:
                        failures.append("%s %s %s %s %s: bytes differ from the %s form" % (
                            case.case, fid, variant, route, name, canon))
                    if fid not in PLAIN_DIFFERS.get(route, ()) and got != self.ref[case.baseline, route, name]:
                        failures.append("%s %s %s %s %s: bytes differ from the plain result" % (
                            case.case, fid, variant, route, name))
        # R1 = R2 = ... = R7 for the same field and representation
        groups = {}
        for case in [c for c in self.cases if c.prop == "A" and c.route not in ("L2", "R8") and not registered_out(c)]:
            groups.setdefault((case.field_id, case.locator, case.variant, case.baseline), []).append(case)
        for key, cases in groups.items():
            for name in ("out.json", "out.json.gz"):
                seen = {written.get(c.case, {}).get(name) for c in cases} - {None}
                if len(seen) > 1:
                    failures.append("%s: the routes %s give different bytes (%s)" % (
                        key, [c.route for c in cases], name))
        n = sum(1 for c in self.cases if c.prop == "A")
        self.assertEqual(n, M.EXPECTED_COUNTS["A"])
        self.assertEqual(failures, [], "%d failures; first: %s" % (len(failures), failures[:12]))

    def test_v2_the_graphs_of_load_result_in_every_accepted_representation_A(self):
        failures, done = [], 0
        for case in [c for c in self.cases if c.prop == "A" and c.route == "L2"]:
            done += 1
            if registered_out(case):
                continue                                # E-rc25-28 (lying object): not compared
            _r, graphs, _s, counter, info = M.build(case, self.fx)
            base = self.fx[case.baseline if case.baseline in ("sources", "nosources") else "sources"]
            folder = self.folder()
            path = os.path.join(folder, "saved.json")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(base["saved_text"])
            try:
                with PlainGuard() as guard:
                    loaded = sgpminer.load_result(path, graphs)
            except Exception as e:                      # noqa: BLE001
                failures.append("%s %s %s: %s %r" % (case.case, case.field_id, case.variant, type(e).__name__, str(e)))
                continue
            if guard.bad or counter.calls:
                failures.append("%s: not plain %s / iterated %d" % (case.case, guard.bad, counter.calls))
            if M.canon(loaded) != M.canon(base["loaded"]):
                failures.append("%s %s %s: a different loaded result" % (case.case, case.field_id, case.variant))
        self.assertEqual(failures, [], failures[:10])
        self.assertEqual(done, 33)                    # the rc21 frozen matrix (generated from the save contract): 33 L2 A cases

    def test_v3_every_written_file_loads_as_the_plain_form_D(self):
        written, _ = self._written()
        src = {(c.field_id, c.locator, c.variant, c.route, c.baseline): c for c in self.cases if c.prop == "A"}
        refs, failures, done = {}, [], 0

        def load(route, path, base):
            with PlainGuard() as guard:
                if route == "L1":
                    out = M.canon(sgpminer.load_result(path))
                elif route == "L2":
                    out = M.canon(sgpminer.load_result(path, self._baseline(base)[1]))   # the baseline's own graphs
                else:
                    out = concepts(sgpminer.fca.load(path))
            if guard.bad:
                raise AssertionError("not plain data reached %s" % guard.bad)
            return out
        for case in [c for c in self.cases if c.prop == "D"]:
            done += 1
            if registered_out(case):
                continue                                # E-rc25-28 / E-rc25-04(b): its A file is not written here
            route, loader = case.route.split(">")
            a = src.get((case.field_id, case.locator, case.variant, route, case.baseline))
            for name in ("out.json", "out.json.gz"):
                data = written.get(a.case, {}).get(name) if a else None
                if data is None:
                    failures.append("%s: no A file" % case.case)
                    break
                key = (case.baseline, route, loader, name)
                ref_bytes = self.ref[case.baseline, route, name]
                if case.field_id in PLAIN_DIFFERS.get(route, ()):      # compared with the field's own plain form
                    canon = src.get((case.field_id, case.locator, CANONICAL[self.kind[case.field_id]], route, case.baseline))
                    ref_bytes = written.get(canon.case, {}).get(name) if canon else None
                    key = key + (case.field_id, case.locator)
                    if (case.field_id, case.variant) in VALUE_VARIANTS:  # another value: it must load; not compared
                        ref_bytes = data
                        key = key + (case.variant,)
                try:
                    if key not in refs:
                        path = os.path.join(self.folder(), name)
                        with open(path, "wb") as fh:
                            fh.write(ref_bytes)
                        refs[key] = load(loader, path, case.baseline)
                    path = os.path.join(self.folder(), name)
                    with open(path, "wb") as fh:
                        fh.write(data)
                    if load(loader, path, case.baseline) != refs[key]:
                        failures.append("%s %s %s %s: loads differently" % (case.case, case.field_id, case.variant, name))
                except Exception as e:                  # noqa: BLE001
                    failures.append("%s %s %s %s: %s %r" % (case.case, case.field_id, case.variant, name,
                                                            type(e).__name__, str(e)[:200]))
        if ("sources", "R1", "L1", "out.json") in refs:
            self.assertEqual(M.canon(refs["sources", "R1", "L1", "out.json"]), M.canon(self.fx["sources"]["loaded"]))
        self.assertEqual(failures, [], "%d failures; first: %s" % (len(failures), failures[:10]))
        self.assertEqual(done, M.EXPECTED_COUNTS["D"])

    def test_v4_controls_G(self):
        failures, done = [], 0
        for case in [c for c in self.cases if c.prop == "G"]:
            done += 1
            for name in ("out.json", "out.json.gz"):
                r, g, s, counter, info = M.build(case, self.fx)
                folder = self.folder()
                ref = self.ref[case.baseline, case.route, name]
                if case.variant == "positive_baseline":
                    with PlainGuard() as guard:
                        got = save(case.route, r, g, s, folder, name)
                    if got != ref or guard.bad:
                        failures.append("%s %s %s: the plain form is not written with the reference bytes" % (
                            case.case, case.route, name))
                    continue
                stream = case.route in ("R1", "R2", "R3")
                outcome = None
                try:
                    with PlainGuard(record_writers=not stream) as guard:
                        got = save(case.route, r, g, s, folder, name)
                    outcome = "changed" if got != ref else "SAME BYTES"
                except Reached:
                    rec = guard.recorded[-1]
                    res = rec[1][0] if rec[0] == "save_result" else rec[1][1]
                    plain = self.fx[case.baseline]["mined"]
                    outcome = "changed" if M.canon(res["patterns"]) != M.canon(plain["patterns"]) else "SAME RESULT"
                except (sgpminer.Error, streaming_interchange.InterchangeError):
                    outcome = "refused"
                # the save request's derivations: the token cross-check and one canonical call per graph pattern
                if stream and [c for c in guard.calls if c not in ("label_scheme_token", "canonical_serialization")]:
                    failures.append("%s %s: a compiled function other than label_scheme_token was called: %s" % (
                        case.case, case.route, guard.calls))
                if outcome not in ("changed", "refused"):
                    failures.append("%s %s %s: the changed extent member was not detected (%s)" % (
                        case.case, case.route, name, outcome))
        self.assertEqual(failures, [], failures[:10])
        self.assertEqual(done, M.EXPECTED_COUNTS["G"])


if __name__ == "__main__":
    unittest.main()
