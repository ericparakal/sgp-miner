# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""The save routes' required result members (E47). No compiled engine is loaded: the package runs with the faithful
stand-in `_sgpminer` of test_python_boundary.

- The package's one required-members table equals what the writers read unconditionally, taken here from their sources
  (never from the package): the binding source engine/source/python/src/_sgpminer.cpp (the Item(..., true) reads of
  py_save_result and ToRunFromPy; ToLabeledGraph's 'vertex_labels', read by every save's canonical_serialization call)
  and the memory-saving writer's unconditional reads (lib/streaming_interchange.py: _document; since Pass A the one
  document builder it calls, sgpminer/__init__.py: _result_document, _graph_pattern, _envelope, _config_document), plus
  the four members the memory-saving routes keep required as in v1.5 although the one builder reads them with a default
  (STREAMING_KEPT). Two members are outside the table by rule: a graph pattern's 'id' (a save refuses a missing one with
  its own text, T-GP-ID) and the memory-saving writer's 'canonical' (a save derives it).
- Every missing required member is refused with T-NEED in the route's class, before any compiled call and before any
  file is made, on R7, R8, W0e, R4, R1, SRS, fca.save with intents and build_document.
- No valid input is newly refused: the full result is accepted on every route, and each member outside a route's row
  can be left out without a T-NEED refusal."""
import ast, os, re, sys, unittest
import unittest.mock as mock

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(PKG, "lib")]
import test_python_boundary as PB  # noqa: E402
import test_derived_value_rules as DV  # noqa: E402
import test_save_simplification_checks as SC  # noqa: E402
setUpModule, tearDownModule = PB.module_isolation()

T_NEED = "a result part is missing: '{}' (see docs/MANUAL.md, 'Supported input types')"
BINDING = os.path.join(PKG, "engine", "source", "python", "src", "_sgpminer.cpp")
STREAMING = os.path.join(PKG, "lib", "streaming_interchange.py")
BUILDER = os.path.join(PKG, "engine", "source", "python", "sgpminer", "__init__.py")
STREAMING_KEPT = {("record", "provenance"), ("record", "wall_seconds"), ("record", "diagnostics"), ("graph_pattern", "edges")}
ROW = {"R7": "result", "W0e": "result", "R4": "result", "R8": "concept", "R8T": "concept", "R1": "streaming",
       "SRS": "streaming", "BD": "streaming"}


def _body(src, signature):
    """The text of the C++ function that starts with `signature`, up to its closing brace at column 0."""
    start = src.index(signature)
    return src[start:src.index("\n}\n", start)]


def _required(body, item_of):
    """{(part, member)} of the Item(container, "member", true) reads in `body`; item_of(container, position) names the
    part a container is (None: not a result part)."""
    out = set()
    for m in re.finditer(r'Item\(([A-Za-z_.]+), "([a-z_]+)", true\)', body):
        part = item_of(m.group(1), m.start())
        if part is not None:
            out.add((part, m.group(2)))
    return out


def binding_rows():
    with open(BINDING, encoding="utf-8") as fh:
        src = fh.read()
    labelled = _required(_body(src, "sgpminer::LabeledGraph ToLabeledGraph(PyObject* g)"),
                         lambda c, at: "graph_pattern" if c == "g" else None)
    assert labelled == {("graph_pattern", "vertex_labels")}, labelled
    assert "CanonicalSerialization(ToLabeledGraph(g))" in _body(src, "PyObject* py_canonical_serialization(")

    def parts(body):
        gps = body.find('Ref gps = Seq(Item(result, "graph_patterns"')

        def item_of(container, at):
            if container == "result":
                return "result"
            if container == "rec.p":
                return "record"
            if container == "d.p":
                return "graph_pattern" if 0 <= gps < at else "pattern"
            return None
        return _required(body, item_of)
    save = parts(_body(src, "PyObject* py_save_result(PyObject*, PyObject* args, PyObject* kwargs)"))
    concept = parts(_body(src, "bool ToRunFromPy(PyObject* result,"))
    assert "ToRunFromPy(result, g, cfg, run)" in _body(src, "PyObject* py_fca_save_concept_set(")
    # every save makes one canonical_serialization call per graph pattern (D15), which reads 'vertex_labels'
    return {"result": save | labelled, "concept": concept | labelled}


def streaming_row():
    out = set(STREAMING_KEPT)
    for path, functions in ((STREAMING, ("_document",)),
                            (BUILDER, ("_result_document", "_graph_pattern", "_envelope", "_config_document"))):
        out |= _reads(path, functions)
    return out


def _reads(path, functions):
    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    names = {"mined": "result", "r": "result", "record": "record", "p": "pattern", "g": "graph_pattern",
             "d": "graph_pattern"}
    out = set()
    for fn in tree.body:
        if isinstance(fn, ast.FunctionDef) and fn.name in functions:
            for node in ast.walk(fn):
                if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant) and \
                        isinstance(node.slice.value, str):
                    holder = node.value
                    if isinstance(holder, ast.Name) and holder.id in names:
                        out.add((names[holder.id], node.slice.value))
                    elif isinstance(holder, ast.Attribute) and holder.attr == "result":     # req.result["record"]
                        out.add(("result", node.slice.value))
    return out


def table_pairs(s, row):
    return {(part, name) for part, members in s._r.REQUIRED[row].items() for name in members}


class Case(SC.Case):
    def all_routes(self, make):
        si = self.si
        routes = list(self.routes(make()))
        routes = [(n, e, (lambda f: lambda p: f(p))(f)) for n, e, f in routes]
        routes.append(("R8T", self.s.Error, lambda p: self.s.fca.save(DV.graphs(), make(), p, **DV.SETTINGS)))
        routes.append(("BD", si.InterchangeError,
                       lambda p: si.build_document(make(), DV.graphs(), dict(DV.SETTINGS), None, "GC1")))
        return routes


class TableAgainstTheSources(Case):
    def test_the_table_is_what_the_writers_read(self):
        rows = binding_rows()
        self.assertEqual(table_pairs(self.s, "result"), rows["result"] - {("graph_pattern", "id")})
        self.assertEqual(table_pairs(self.s, "concept"), rows["concept"])
        self.assertEqual(table_pairs(self.s, "streaming"),
                         streaming_row() - {("graph_pattern", "id"), ("graph_pattern", "canonical")})

    def test_a_missing_pattern_id_keeps_its_own_text(self):
        for row in ("result", "concept", "streaming"):
            self.assertNotIn("id", self.s._r.REQUIRED[row]["graph_pattern"])


class MissingMembers(Case):
    def without(self, part, name):
        def make():
            r = DV.mined()
            holder = {"result": r, "record": r["record"], "pattern": r["patterns"][0],
                      "graph_pattern": r["graph_patterns"][0]}[part]
            del holder[name]
            return r
        return make

    def test_every_missing_required_member_is_refused_before_any_compiled_call(self):
        seen = 0
        for route in sorted(ROW):
            row = ROW[route]
            for part, members in self.s._r.REQUIRED[row].items():
                for name in members:
                    field = name if part == "result" else part + "." + name     # a nested part as 'record.objects'
                    with self.subTest(route=route, member=field):
                        found = [(n, e, f) for n, e, f in self.all_routes(self.without(part, name)) if n == route]
                        self.assertEqual(len(found), 1)
                        _n, error, save = found[0]
                        self.e.CALLS.clear()
                        before = sorted(os.listdir("."))
                        with self.stand_in():
                            with self.assertRaises(error) as cm:
                                save("need.json")
                        self.assertIs(type(cm.exception), error)
                        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
                        self.assertEqual(self.e.CALLS, [], "a compiled call ran before the refusal")
                        self.assertEqual(sorted(os.listdir(".")), before, "a file or folder was made")
                        seen += 1
        self.assertGreaterEqual(seen, 60)


class NoValidInputNewlyRefused(Case):
    OPTIONAL = {"result": (("record", "input_graphs"), ("record", "provenance"), ("record", "wall_seconds"),
                           ("record", "diagnostics"), ("record", "object_universe"), ("graph_pattern", "edges"),
                           ("graph_pattern", "occurrences")),
                "concept": (("record", "input_graphs"), ("record", "provenance"), ("record", "wall_seconds"),
                            ("record", "diagnostics"), ("record", "object_universe"), ("result", "graph_patterns"),
                            ("graph_pattern", "edges"), ("graph_pattern", "occurrences"),
                            ("graph_pattern", "extent")),
                "streaming": (("record", "object_universe"), ("graph_pattern", "occurrences"))}

    def test_the_full_result_is_accepted_on_every_route(self):
        for route, _error, save in self.all_routes(DV.mined):
            with self.subTest(route=route):
                with self.stand_in():
                    save("ok_%s.json" % route)

    def test_a_member_outside_the_table_is_never_refused_as_missing(self):
        for route in sorted(ROW):
            for part, name in self.OPTIONAL[ROW[route]]:
                self.assertNotIn(name, self.s._r.REQUIRED[ROW[route]].get(part, ()))
                with self.subTest(route=route, member=(part, name)):
                    make = MissingMembers.without(self, part, name)
                    save = [f for n, _e, f in self.all_routes(make) if n == route][0]
                    with self.stand_in():
                        try:
                            save("opt_%s_%s.json" % (part, name))
                        except Exception as error:                      # noqa: BLE001
                            self.assertNotIn("a result part is missing", str(error))
                            self.fail("refused: %s: %s" % (type(error).__name__, error))


if __name__ == "__main__":
    unittest.main()
