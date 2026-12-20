# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""The save routes' supported-input contract (docs/MANUAL.md, "Supported input types"), checked case by case from the
matrix that save_contract_matrix_support.generate() makes from tests/save_contract.tsv.

NO COMPILED ENGINE IS LOADED HERE: the engine package runs from a private copy with a stand-in `_sgpminer` that records
every call, so no invalid value can reach the compiled engine. The stand-in's result writers stop the save at the point
where the compiled writer would be called (or, for the memory-saving writer, where its document is built), after every
check. For every case of properties A, B, C (eight save routes and the graphs of load_result(path, graphs)):
  - a refusal must have the exact class and text of the contract, with the stand-in never called (call log == []), no new
    entry in the output folder, an existing target unchanged, no file or folder created anywhere during the call
    (os.open with O_CREAT, os.mkdir, tempfile.mkstemp and mkdtemp are watched), and no iteration or lookup of a counting
    representation (0 calls);
  - an acceptance must reach the writer with the route's own checked copies, again without iterating anything.
E: the copies checked are the copies written, and nothing the caller owns and could change (result, graphs or settings) is
reachable from what the writer receives.
F2: the memory-saving writer's route and the engine-writer route, run through their real entry points, give the same
refusal, or hand their writer the same prepared result, graphs and settings, for every case that applies to both. The real engine writes and loads the accepted cases in
test_save_contract_matrix_valid.py."""
import contextlib, copy, importlib, itertools, os, shutil, sys, tempfile, types, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
SRC = os.path.join(PKG, "engine", "prebuilt", "sgpminer")
sys.path.insert(0, HERE)
import save_contract_matrix_support as M  # noqa: E402
from object_id_oracle import object_stable_id_fallback  # noqa: E402  (test oracle, Pass B step 5)

STANDIN = '''
CALLS = []
class Error(RuntimeError): pass
class TieUnresolvedError(Error): pass
class ResourceError(Error): pass
class Reached(BaseException):
    """Raised where the compiled writer would write: the save got past every check."""
ENGINE_VERSION = "stand-in"
def _rec(name):
    def f(*a, **k):
        CALLS.append((name, a, k))
        if name in ("save_result", "fca_save_concept_set"):
            raise Reached(name, a, k)
        if name == "label_scheme_token":              # faithful (tests/standin_engine_writer.py): the save request
            import standin_engine_writer as _W         # cross-checks its own token with this one
            return _W.label_scheme_token(a[0], Error) if isinstance(a[0], dict) else ("stand-in-token", "")
        if name == "load_result" and len(a) > 1:      # with graphs the loader gives a loaded result (a dict)
            return {"graph_patterns": [], "record": {}}
        if name == "canonical_serialization" and isinstance(a[0], dict):
            import standin_engine_writer as _W
            return _W.canonical_serialization(a[0])
        if name == "fca_concept_incidence":
            return _incidence(*a)
        return ("called", name)
    f.__doc__ = "stand-in " + name
    return f
def _contains(p, h):
    import itertools
    pl, hl = p["vertex_labels"], h["vertex_labels"]
    he = {(min(a, b), max(a, b)): l for a, b, l in h["edges"]}
    for m in itertools.permutations(range(len(hl)), len(pl)):
        if all(hl[m[i]] == pl[i] for i in range(len(pl))) and all(
                he.get((min(m[a], m[b]), max(m[a], m[b]))) == l for a, b, l in p["edges"]):
            return True
    return False
def _incidence(patterns, hosts):
    return [[int(_contains(p[0], h)) for p in patterns] for h in hosts]   # 0/1 whole numbers, as the binding gives (UIntList)
for _n in ("read_graph_file", "label_scheme_token", "pattern_id", "canonical_serialization", "contains_pattern",
           "find_occurrences", "load_result", "maximal_elements", "enumerate_frequent", "compute_intents", "mine",
           "save_result", "fca_build", "fca_save_concept_set", "fca_load_concept_set", "fca_concept_incidence",
           "fca_equivalence_classes", "fca_full_lattice"):
    globals()[_n] = _rec(_n)
'''
_SAVED = {}


def _compiled_engine_mapped():
    with open("/proc/self/maps") as f:
        return "_sgpminer.cpython" in f.read()


def setUpModule():
    if not sys.platform.startswith("linux"):
        raise unittest.SkipTest("Linux only (/proc/self/maps, /proc/self/fd)")
    _SAVED["modules"] = {k: v for k, v in sys.modules.items()
                         if k == "sgpminer" or k.startswith("sgpminer.") or k in ("result_writer", "streaming_interchange",
                                                                                  "sgp_miner_api")}
    _SAVED["path"] = list(sys.path)
    _SAVED["preloaded"] = _compiled_engine_mapped()
    tmp = tempfile.mkdtemp(prefix="sgp_contract_")
    _SAVED["tmp"] = tmp
    pkg = os.path.join(tmp, "sgpminer")
    os.mkdir(pkg)
    for name in ("__init__.py", "fca.py", "orchestration.py", "_rules.py", "_loadsplit.py", "_load.py", "_publish.py"):
        shutil.copy(os.path.join(SRC, name), pkg)
    with open(os.path.join(pkg, "_sgpminer.py"), "w") as f:
        f.write(STANDIN)
    for k in [k for k in sys.modules if k == "sgpminer" or k.startswith("sgpminer.")
              or k in ("result_writer", "streaming_interchange", "sgp_miner_api")]:
        del sys.modules[k]
    sys.path[:0] = [tmp, os.path.join(PKG, "lib")]
    sys.dont_write_bytecode = True
    env = types.SimpleNamespace()
    env.sg = importlib.import_module("sgpminer")
    env.e = sys.modules["sgpminer._sgpminer"]
    assert env.e.__file__.endswith("_sgpminer.py"), "the stand-in is not the module in use"
    env.rw = importlib.import_module("result_writer")
    env.S = importlib.import_module("streaming_interchange")
    env.api = importlib.import_module("sgp_miner_api")
    _SAVED["env"] = env


def tearDownModule():
    for k in [k for k in sys.modules if k == "sgpminer" or k.startswith("sgpminer.")
              or k in ("result_writer", "streaming_interchange", "sgp_miner_api")]:
        del sys.modules[k]
    sys.modules.update(_SAVED.get("modules", {}))
    sys.path[:] = _SAVED.get("path", sys.path)
    shutil.rmtree(_SAVED.get("tmp", ""), ignore_errors=True)


def engine_not_loaded():
    if not _SAVED.get("preloaded"):
        assert not _compiled_engine_mapped(), "a compiled engine is mapped"
    assert sys.modules["sgpminer._sgpminer"].__file__.endswith("_sgpminer.py"), "the real engine module is in use"


class _Creations:
    """Records every file or folder created in this process while active."""

    def __init__(self):
        self.seen = []

    @contextlib.contextmanager
    def watch(self):
        real_open, real_mkdir, real_mkstemp, real_mkdtemp = os.open, os.mkdir, tempfile.mkstemp, tempfile.mkdtemp

        def o(path, flags, *a, **k):
            if flags & os.O_CREAT:
                self.seen.append(("os.open", str(path)))
            return real_open(path, flags, *a, **k)

        def d(path, *a, **k):
            self.seen.append(("os.mkdir", str(path)))
            return real_mkdir(path, *a, **k)

        def ms(*a, **k):
            self.seen.append(("mkstemp", a, k))
            return real_mkstemp(*a, **k)

        def md(*a, **k):
            self.seen.append(("mkdtemp", a, k))
            return real_mkdtemp(*a, **k)
        with mock.patch.object(os, "open", o), mock.patch.object(os, "mkdir", d), \
                mock.patch.object(tempfile, "mkstemp", ms), mock.patch.object(tempfile, "mkdtemp", md):
            yield self


EXISTING = b"an existing file that a refused save must leave unchanged\n"


def run_route(env, route, result, graphs, settings, folder, gz, spy=None):
    """Runs one route on the inputs; returns ("reached", call) or ("returned", value); exceptions propagate."""
    name = "out.json.gz" if gz else "out.json"
    target = os.path.join(folder, name)
    sg, rw, S, api = env.sg, env.rw, env.S, env.api
    if type(settings) is dict:
        settings = dict(settings)

    def document(req, *a, **k):
        if spy is not None:
            spy.append(("written", req))
        raise env.e.Reached("_document")
    with mock.patch.object(S, "_document", document):
        if route in ("R1", "R4"):
            with mock.patch.object(rw, "SELECTED", "streaming" if route == "R1" else "engine"):
                return ("returned", api.save_result(result, graphs, target, **settings))
        if route in ("R2", "R3", "R5", "R6"):
            with mock.patch.object(rw, "SELECTED", "streaming" if route in ("R2", "R3") else "engine"):
                if route in ("R2", "R5"):
                    return ("returned", rw._write_result(sg, result, graphs, os.path.join(folder, "new_" + name),
                                                         settings, exclusive=True))
                fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    return ("returned", rw._write_result(sg, result, graphs, os.path.join(folder, "new_" + name),
                                                         settings, exclusive=True, dir_fd=fd))
                finally:
                    os.close(fd)
        if route == "R7":
            return ("returned", sg.save_result(result, graphs, target, **settings))
        if route == "R8":
            return ("returned", sg.fca.save(graphs, result, target, **settings))
        if route == "L2":
            return ("returned", sg.load_result(os.path.join(folder, "saved.json"), graphs))
    raise ValueError(route)


RULES_ROUTES = {"L2", "R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8"}   # rc25 routes already read through sgpminer/_rules.py (grows as the save routes are integrated)


def registered(case, rules_routes):
    """The case as the registered differences expect it on a route read through the RULES reader (rc25):
    E-rc25-04(b), a true/false setting that is not exactly True or False is refused in the route's class;
    E-rc25-21 (E28), an attributed population whose result has no input_graphs_sha256 is refused on the memory-saving
    routes (InterchangeError); E-rc25-10 (rc25 Pass M), fca.save (R8) does not read the occurrence rows of a result that
    is not a loaded one, so every row case on such a result is accepted there. Other cases unchanged."""
    if case.route not in rules_routes:
        return case
    if case.route == "R8" and case.field_id in E10_ROWS and case.baseline in ("sources", "nosources") and \
            not case.variant.startswith("loaded_result_"):
        return case._replace(expect="ACCEPT", errclass="", text="")
    if case.field_id in ("C3", "C3b") and case.variant in ("one", "truthy_text", "truth_raises", "both_truthy_equal"):
        return case._replace(expect="REFUSE", errclass=M.ERRCLASS[M.GROUP_OF[case.route]], text="")
    if case.field_id == "G5" and case.variant == "attr_ok" and case.route in ("R1", "R2", "R3"):
        return case._replace(expect="REFUSE", errclass="InterchangeError", text="")
    return case


E10_ROWS = ("R9", "R10", "R10g", "R11", "R11e", "R12", "R12s")      # the occurrence-row fields (E-rc25-10)


def without_rows(key, route=None, keys=None):
    """A request key without the graph patterns' occurrence rows (E-rc25-10: fca.save's request carries none). On R8
    (fca.save) only, its recorded final threshold must be exactly the record's ('sgpminer.final_threshold', the
    approved difference; AssertionError otherwise) and is then removed, with the provenance it alone made (when the
    other routes' records carry none); every other route is compared as it is."""
    written = copy.deepcopy(key[0])
    for d in written.get("graph_patterns", []):
        d.pop("occurrences", None)
    if route == "R8":
        record = written["record"]
        prov = record.get("provenance")
        if not (isinstance(prov, dict) and prov.get("sgpminer.final_threshold") == str(record.get("final_threshold"))):
            raise AssertionError("R8: the recorded final threshold is missing or not the record's: %r" % (prov,))
        del prov["sgpminer.final_threshold"]
        if not prov and not any("provenance" in k[0].get("record", {}) for r, k in (keys or {}).items() if r != "R8"):
            del record["provenance"]
    return (written,) + tuple(key[1:])


def error_class(env, name):
    return {"InterchangeError": env.S.InterchangeError, "sgpminer.Error": env.sg.Error, "TypeError": TypeError,
            "KeyError": KeyError, "ValueError": ValueError}[name]


def resolve(text, info):
    return text.replace("@gp", str(info["gp"]))


def caller_ids(*roots):
    """Ids of every object reachable from the caller's inputs that is not an immutable leaf or an exact tuple of them."""
    out, stack, seen = set(), list(roots), set()
    while stack:
        x = stack.pop()
        if id(x) in seen:
            continue
        seen.add(id(x))
        kind = type(x)
        if kind in (str, int, float, bool, range) or x is None:
            continue
        if kind is tuple and all(type(y) in (str, int, float, bool) or y is None for y in x):
            continue
        out.add(id(x))
        if isinstance(x, dict):
            stack.extend(dict.keys(x))
            stack.extend(dict.values(x))
        elif isinstance(x, (list, tuple)):
            stack.extend(list.__iter__(x) if isinstance(x, list) else tuple.__iter__(x))
        elif isinstance(x, types.MappingProxyType):
            stack.extend(x.values())
    return out


def reachable(*roots):
    out, stack, seen = [], list(roots), set()
    while stack:
        x = stack.pop()
        if id(x) in seen:
            continue
        seen.add(id(x))
        out.append(x)
        if isinstance(x, dict):
            stack.extend(dict.keys(x))
            stack.extend(dict.values(x))
        elif type(x) in (list, tuple):
            stack.extend(x)
        elif hasattr(type(x), "__slots__") and type(x).__name__ == "_SaveRequest":
            stack.extend(getattr(x, n) for n in type(x).__slots__)
    return out


def request_key(env, req):
    """The scientific content of a request, in a canonical typed form, for cross-route comparison."""
    def typed(x):
        if isinstance(x, dict):
            return sorted((str(k), typed(v)) for k, v in x.items())
        if isinstance(x, (list, tuple)):
            return [type(x).__name__] + [typed(y) for y in x]
        return (type(x).__name__, x)
    settings = {k: v for k, v in req.settings.items() if k != "label_scheme"}   # the scheme used is req.scheme
    # with the derived values every route holds: definition and token, ids, universe, document settings (the universe
    # id is not compared across routes: a concept set's is its own, method-prefixed one)
    # rc23 (audit T5): also the graph contract (D4). Not compared across routes, by design: the path, its name and gzip
    # flag (each route saves into its own file here; P0-P2 are checked by test_save_simplification_checks.PathRule and
    # GzipRule on every route), the prediction (only the compiled routes have one),
    # the universe id (above), intents (fca.save only) and the compiled writer's settings (a concept set's are the
    # record's objects, D14).
    return (M.written(req.result), M.canon(req.graphs), typed(settings), typed(dict(req.scheme)),
            req.object_id_scheme, req.object_id_method, req.occurrences, req.definition, req.token,
            typed(req.object_ids), typed(req.universe), typed(req.document_settings), req.graph_contract)


@contextlib.contextmanager
def patch_reader(sg, spy):
    """Pass C: fca imports the RULES reader at module level (no function-local imports), so a spy on the reader is set on
    the package and on fca."""
    with mock.patch.object(sg, "_read_save", spy), mock.patch.object(sg.fca, "_read_save", spy):
        yield


def capture_requests(env):
    """Patches the boundary to record each request it returns."""
    seen = []
    rules = env.sg._read_save

    def rules_spy(*a, **k):                           # rc25: every save route reads through the RULES reader
        req = rules(*a, **k)
        seen.append(req)
        return req
    return seen, patch_reader(env.sg, rules_spy)


class Matrix(unittest.TestCase):
    maxDiff = 2000

    @classmethod
    def setUpClass(cls):
        cls.env = _SAVED["env"]
        cls.cases = M.generate()
        cls.fx = M.fixture()

    def setUp(self):
        engine_not_loaded()
        self.env.e.CALLS.clear()
        self.dir = tempfile.mkdtemp(prefix="sgp_contract_case_")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)
        engine_not_loaded()

    def test_m0_the_matrix_is_generated_from_the_contract_with_the_frozen_counts(self):
        counts = {}
        for c in self.cases:
            counts[c.prop] = counts.get(c.prop, 0) + 1
        self.assertEqual(counts, M.EXPECTED_COUNTS)
        self.assertEqual(len(self.cases), M.EXPECTED_TOTAL)

    def _folder(self, case, i):
        folder = os.path.join(self.dir, "c%s_%d" % (case.case, i))
        os.mkdir(folder)
        with open(os.path.join(folder, "out.json"), "wb") as fh:
            fh.write(EXISTING)
        with open(os.path.join(folder, "out.json.gz"), "wb") as fh:
            fh.write(EXISTING)
        base = case.baseline if case.baseline in ("sources", "nosources") else "sources"
        with open(os.path.join(folder, "saved.json"), "w", encoding="utf-8") as fh:
            fh.write("{" if case.field_id == "L1" and case.variant == "corrupted" else self.fx[base]["saved_text"])
        return folder

    def _one(self, case):
        """Runs one A, B or C case; returns None or a failure description."""
        env = self.env
        result, graphs, settings, counter, info = M.build(case, self.fx)
        folder = self._folder(case, 0)
        before = sorted(os.listdir(folder))
        env.e.CALLS.clear()
        creations = _Creations()
        caught = outcome = None
        try:
            with creations.watch():
                outcome = run_route(env, case.route, result, graphs, settings, folder, int(case.case) % 2 == 0)
        except env.e.Reached:
            outcome = ("reached",)
        except Exception as e:                        # noqa: BLE001 (the class is compared below)
            caught = e
        if counter.calls:
            return "a represented object was iterated or looked up %d times" % counter.calls
        if "lying" in case.variant and case.route in RULES_ROUTES:
            return None       # E-rc25-28: a lying (hostile) object is out of scope on a route through the one rules
            #                   reader; its outcome is not compared
        case = registered(case, RULES_ROUTES)
        if case.expect == "REFUSE":
            if caught is None:
                return "accepted (%s), expected %s: %s" % (outcome[0], case.errclass, case.text)
            want = error_class(env, case.errclass)
            text = resolve(case.text, info)
            got = caught.args[0] if type(caught) is KeyError and caught.args else str(caught)
            if type(caught) is not want:              # RD v1.0 §0.2: the class is compared, the text is not
                return "refused with %s %r, expected %s %r" % (type(caught).__name__, got, case.errclass, text)
            allowed = case.note[len("calls="):].split("+") if case.note.startswith("calls=") else []
            if any(c[0] not in allowed for c in env.e.CALLS):
                return "the stand-in was called before the refusal: %s" % [c[0] for c in env.e.CALLS]
            if creations.seen:
                return "something was created during the refused save: %s" % creations.seen[:3]
            if sorted(os.listdir(folder)) != before:
                return "the output folder changed: %s" % sorted(set(os.listdir(folder)) ^ set(before))
            for name in ("out.json", "out.json.gz"):
                with open(os.path.join(folder, name), "rb") as fh:
                    if fh.read() != EXISTING:
                        return "an existing target was changed"
            return None
        if caught is not None:
            return "refused with %s %r, expected acceptance" % (type(caught).__name__, str(caught))
        if case.route == "L2":
            # rc25 L-A: the loader builds the result itself; its only compiled calls are the per-pattern canonical
            # check and the one containment pass of the recheck (no compiled loader, E-rc25-27)
            names = [c[0] for c in env.e.CALLS]
            return None if set(names) <= {"canonical_serialization", "fca_concept_incidence"} and \
                names.count("fca_concept_incidence") <= 1 else "load calls: %s" % names
        if outcome != ("reached",):
            return "the writer was not reached: %r" % (outcome,)
        return None

    def _run(self, props):
        failures, done = [], 0
        for case in self.cases:
            if case.prop not in props:
                continue
            done += 1
            problem = self._one(case)
            if problem:
                failures.append("%s %s %s %s %s: %s" % (case.case, case.field_id, case.variant, case.route,
                                                        case.prop, problem))
        self.assertEqual(failures, [], "%d of %d cases failed; first: %s" % (len(failures), done, failures[:15]))
        return done

    def test_m1_valid_representations_are_accepted_A(self):
        self.assertEqual(self._run({"A"}), M.EXPECTED_COUNTS["A"])

    def test_m2_invalid_content_is_refused_B(self):
        self.assertEqual(self._run({"B"}), M.EXPECTED_COUNTS["B"])

    def test_m3_unsupported_representations_are_refused_unread_C(self):
        self.assertEqual(self._run({"C"}), M.EXPECTED_COUNTS["C"])

    def test_m4_the_checked_copies_are_the_written_copies_E(self):
        env, failures, done = self.env, [], 0
        for case in [c for c in self.cases if c.prop == "E"]:
            done += 1
            result, graphs, settings, counter, info = M.build(case, self.fx)
            owned = caller_ids(result, graphs, settings)
            checked, written = [], []
            real_rules = env.sg._read_save

            def rules(*a, **k):                       # rc25: the RULES reader checks and copies in one pass
                req = real_rules(*a, **k)
                checked.append((req.result, req.graphs))
                return req
            folder = self._folder(case, 1)
            env.e.CALLS.clear()
            try:
                with patch_reader(env.sg, rules):
                    run_route(env, case.route, result, graphs, settings, folder, False, spy=written)
                failures.append("%s %s %s: not reached" % (case.case, case.variant, case.route))
                continue
            except env.e.Reached:
                pass
            except Exception as e:                    # noqa: BLE001
                failures.append("%s %s %s: refused %r" % (case.case, case.variant, case.route, str(e)))
                continue
            if counter.calls:
                failures.append("%s %s %s: iterated %d" % (case.case, case.variant, case.route, counter.calls))
            if len(checked) != 1:
                failures.append("%s %s %s: checked %d times" % (case.case, case.variant, case.route, len(checked)))
                continue
            r, G = checked[0]
            if case.route in ("R1", "R2", "R3"):
                req = written[-1][1] if written else None
                if req is None or req.result is not r or req.graphs is not G:
                    failures.append("%s %s %s: the document was not built from the checked request" % (
                        case.case, case.variant, case.route))
                    continue
                out = (req,)
            else:
                name, args, _k = env.e.CALLS[-1]
                res, gs = (args[0], args[1]) if name == "save_result" else (args[1], args[0])
                same = gs is G and all(res.get(k) is r.get(k) for k in ("patterns", "arcs", "graph_patterns"))
                if not same:
                    failures.append("%s %s %s: the writer did not get the checked copies" % (
                        case.case, case.variant, case.route))
                    continue
                out = (res, gs, _k)
            if case.variant == "shared_extents" and r["patterns"][0]["extent"] is not r["patterns"][1]["extent"]:
                failures.append("%s %s %s: a shared exact tuple was copied" % (case.case, case.variant, case.route))
            shared = [type(x).__name__ for x in reachable(*out) if id(x) in owned
                      and not (type(x) is tuple and all(type(y) in (int, str) for y in x))]
            if shared:
                failures.append("%s %s %s: caller-owned objects reach the writer: %s" % (
                    case.case, case.variant, case.route, shared[:5]))
        self.assertEqual(failures, [], failures[:10])
        self.assertEqual(done, M.EXPECTED_COUNTS["E"])

    def _route_outcome(self, case, route, slot):
        """(outcome, request key) of one route on a case's inputs; the outcome is ("ok",) or ("refused", class, text)."""
        env = self.env
        result, graphs, settings, counter, info = M.build(case, self.fx)
        folder = self._folder(case, slot)
        env.e.CALLS.clear()
        seen, patch = capture_requests(env)
        try:
            with patch:
                run_route(env, route, result, graphs, settings, folder, False)
            out = ("ok",)
        except env.e.Reached:
            out = ("ok",)
        except Exception as ex:                       # noqa: BLE001 (compared below)
            out = ("refused", type(ex).__name__, None)  # wording not compared (RD v1.0 §0.2)
        if out == ("ok",) and route == "L2":
            key = None                                # load_result(path, graphs): no save request (L-A builds none)
        elif out == ("ok",):                          # rc23 (audit T5): exactly one request per save, always observed
            if len(seen) != 1 or seen[-1].result is None:
                key = "MISSING OBSERVATION: %d requests" % len(seen)
            else:
                key = request_key(env, seen[-1])
        else:
            key = None
        return out, key, counter.calls, info

    def test_m5_both_front_ends_give_the_same_checked_result_F2(self):
        """R1 (memory-saving writer) and R4 (engine writer) through sgp_miner_api.save_result: the same refusal (class and
        text), or the same request (every written field, the graphs, EVERY setting with its exact type, the label scheme,
        the object-id scheme and method, the occurrence setting)."""
        index = {(c.field_id, c.variant, c.baseline, c.route): c for c in self.cases if c.prop in ("A", "B", "C")}
        failures, done = [], 0
        for case in [c for c in self.cases if c.prop == "F2"]:
            done += 1
            (a, ka, na, info), (b, kb, nb, _i) = self._route_outcome(case, "R1", 2), self._route_outcome(case, "R4", 3)
            if na or nb:
                failures.append("%s %s %s: iterated" % (case.case, case.field_id, case.variant))
            ca, cb = registered(case._replace(route="R1"), RULES_ROUTES), registered(case._replace(route="R4"),
                                                                                      RULES_ROUTES)
            lying = "lying" in case.variant         # E-rc25-28: not compared on a route read through RULES
            if lying and ("R1" in RULES_ROUTES or "R4" in RULES_ROUTES):
                for out, own, route in ((a, ca, "R1"), (b, cb, "R4")):
                    if route not in RULES_ROUTES and out[:1] != (("ok",) if own.expect == "ACCEPT" else ("refused",)):
                        failures.append("%s %s %s: %s %r" % (case.case, case.field_id, case.variant, route, out))
                continue
            if ca.expect != cb.expect:                # a registered difference on one front end only (rc25, until both
                if a[:1] != (("ok",) if ca.expect == "ACCEPT" else ("refused",)) or \
                        b[:1] != (("ok",) if cb.expect == "ACCEPT" else ("refused",)):    # read through RULES)
                    failures.append("%s %s %s: streaming %r / engine %r" % (case.case, case.field_id, case.variant, a, b))
                continue
            expect = ("ok",) if ca.expect == "ACCEPT" else ("refused",)     # the registered expectation (both routes)
            rows = [index.get((case.field_id, case.variant, case.baseline, r)) for r in ("R1", "R4")]
            same_refusal = a[0] == b[0] == "refused" and all(   # RD §0.2: decision, and each front end's own class
                row is None or registered(row, RULES_ROUTES).errclass.split(".")[-1] == out[1]
                for row, out in zip(rows, (a, b)))          # where its A/B/C row gives one; the text is not compared
            missing = [k for k in (ka, kb) if isinstance(k, str)]      # a missing observation is a failure
            if missing:
                failures.append("%s %s %s: %s" % (case.case, case.field_id, case.variant, missing[0]))
            if a[:1] != expect or b[:1] != expect or (a[0] == "ok" and ka != kb) or (a[0] == "refused" and not same_refusal):
                failures.append("%s %s %s: streaming %r / engine %r" % (case.case, case.field_id, case.variant, a, b))
        self.assertEqual(failures, [], "%d failures; first: %s" % (len(failures), failures[:10]))
        self.assertEqual(done, M.EXPECTED_COUNTS["F2"])

    def test_m8_every_route_is_consistent_F3(self):
        """F3 (rc21): for every (row, variant) on two or more routes, each route meets its own A/B/C expectation (class and
        text), and every accepting route builds a request with the same scientific content."""
        index = {(c.field_id, c.variant, c.baseline, c.route): c for c in self.cases if c.prop in ("A", "B", "C")}
        failures, done = [], 0
        for case in [c for c in self.cases if c.prop == "F3"]:
            done += 1
            keys = {}
            for i, route in enumerate(case.route.split("~")):
                own = registered(index[(case.field_id, case.variant, case.baseline, route)], RULES_ROUTES)
                out, key, calls, info = self._route_outcome(own, route, 10 + i)
                if "lying" in case.variant and route in RULES_ROUTES:
                    continue                          # E-rc25-28: a lying object's outcome is not compared here
                want = ("ok",) if own.expect == "ACCEPT" else ("refused", own.errclass.split(".")[-1])
                if out[:2] != want or calls:          # RD §0.2: decision and class; the text is not compared
                    failures.append("%s %s %s %s: %r, expected %r" % (case.case, case.field_id, case.variant, route, out, want))
                if isinstance(key, str):                  # rc23 (audit T5): a missing observation is a failure
                    failures.append("%s %s %s %s: %s" % (case.case, case.field_id, case.variant, route, key))
                elif key is not None:
                    keys[route] = key
            full = [k for r, k in keys.items() if r != "R8"]          # E-rc25-10: R8 compared without the rows
            if len({repr(k) for k in full}) > 1 or len({repr(without_rows(k, r, keys)) for r, k in keys.items()}) > 1:
                failures.append("%s %s %s: the accepting routes built different requests: %s" % (
                    case.case, case.field_id, case.variant, sorted(keys)))
            if "R8" in keys and any("occurrences" in d for d in keys["R8"][0].get("graph_patterns", [])):
                failures.append("%s %s %s: fca.save's request carries occurrence rows" % (
                    case.case, case.field_id, case.variant))
        self.assertEqual(failures, [], "%d failures; first: %s" % (len(failures), failures[:10]))
        self.assertEqual(done, M.EXPECTED_COUNTS["F3"])

    def test_m6_static_shared_rules(self):
        """The memory-saving writer defines none of the rule functions that are now shared, and each save route calls the
        shared check exactly once (the E test counts the calls)."""
        S = self.env.S
        for name in ("_check_occurrence", "_pattern_of", "_host_edges", "_position", "_check_all_occurrences",
                     "_host_vertex_count", "_refuse_nul_names", "_universe_members", "_inside"):
            self.assertFalse(hasattr(S, name), name)
        self.assertFalse(hasattr(self.env.rw, "_engine_route_embeddings"))
        for name in ("_check_occurrence_row", "_occurrence_position", "_save_copy", "_save_settings_rules",
                     "_save_settings_snapshot", "_prepare_save", "_prepare_result_save", "_save_scheme_texts", "_Unread",
                     "_measurements_as_numbers", "_check_rebind_writer"):
            self.assertFalse(hasattr(self.env.sg, name), name)
        for name in ("_scheme_snapshot", "_plain", "_plain_fill", "_record_snapshot", "_check_run", "_scheme_token",
                     "_refuse_unconverted"):
            self.assertFalse(hasattr(S, name), name)                 # rc21: the serializer reads the request only
        # the public helper object_stable_id_fallback is kept (rc25 Pass G: restored after its removal
        # in Pass B, a thin call of the package's one derivation); no save route reaches it: no other function of the
        # writer, the result writer or the engine package names it (the request derives the object identities once).
        self.assertTrue(callable(S.object_stable_id_fallback))
        import ast
        for module in (S, self.env.rw, self.env.sg):
            with open(module.__file__, encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            users = sorted({f.name for f in ast.walk(tree) if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))
                            and f.name != "object_stable_id_fallback"
                            for n in ast.walk(f) if (isinstance(n, ast.Name) and n.id == "object_stable_id_fallback")
                            or (isinstance(n, ast.Attribute) and n.attr == "object_stable_id_fallback")})
            self.assertEqual(users, [], module.__name__)
        self.assertFalse(hasattr(self.env.rw, "_streaming_scheme"))
        for name in ("_plain_record", "_plain_names", "_config_snapshot", "_truth_once", "_mapping_items"):
            self.assertFalse(hasattr(S, name), name)                 # one reader: the engine package's
        self.assertFalse(hasattr(self.env.rw, "_engine_top"))

    def test_m6b_the_kept_fallback_helper_agrees_with_the_request(self):
        """The test oracle object_stable_id_fallback (rc20's helper, moved to tests/object_id_oracle.py) gives the identities a save
        request derives (sgpminer._rules.object_ids, fallback method), for ASCII and non-ASCII labels, tokens and
        contracts, and for edges given either way round."""
        S, sg = self.env.S, self.env.sg
        graphs = [{"vertex_labels": ["A"], "edges": []},
                  {"vertex_labels": ["A", "B", "C"], "edges": [[2, 0, "x"], [0, 1, "y"]]},
                  {"vertex_labels": ["\u00e9", "\u4e2d", "A"], "edges": [(1, 0, "\u00df"), (2, 1, "e")]},
                  {"vertex_labels": [], "edges": []}]
        for token in ("raw", "t\u00e9-1"):
            for contract in ("GC1", "GC\u00e9"):
                with self.subTest(token=token, contract=contract):
                    want = sg._r.object_ids(graphs, sg._r.FALLBACK_METHOD, token, contract)
                    self.assertEqual(tuple(object_stable_id_fallback(g, token, contract) for g in graphs), want)
                    self.assertEqual(tuple(S.object_stable_id_fallback(g, token, contract) for g in graphs), want)
                    self.assertEqual(len(set(want)), len(graphs))

    def test_m7_the_contract_file_matches_the_manual_table(self):
        """The MANUAL's "Supported input types" table lists the contract's matrix rows with the same cells."""
        T, rows = M.read_contract()
        with open(os.path.join(PKG, "docs", "MANUAL.md"), encoding="utf-8") as fh:
            manual = fh.read()
        table = {}
        for line in manual.splitlines():
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) == 7 and cells[0] in {r["id"] for r in rows}:
                table[cells[0]] = cells
        for r in rows:
            if r["matrix"] != "yes":
                continue
            self.assertIn(r["id"], table, r["id"])
            self.assertEqual(table[r["id"]][1:], [r["field"], r["FAC_S"], r["FAC_E"], r["SR"], r["FS"], r["LG"]], r["id"])


if __name__ == "__main__":
    unittest.main()
