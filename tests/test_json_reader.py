# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Tests: the command's JSON graph reader (repeated keys, unknown keys, edge endpoints, other refusals and accepted files)."""
import contextlib
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import traceback
import unittest
import unittest.mock

import cli
import sgpminer
import sgp_miner_api as api
from graph_input import GraphInputError, _read_json, _validate_graph, read_graphs


def read_json(path):
    return _read_json(path)[0]          # graph_input.read_json was this wrapper (removed in Pass A: no product caller)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPTIONS = ["--min-support", "2", "--delta", "1", "--max-patterns", "1000"]
OUTPUT_NAMES = ("patterns.json", "arcs.json", "graph_patterns.json", "frequent_population.json", "mining_result.json.gz",
                "run_record.json", "notes.txt")
FIRST = '{"id": "first", "vertex_labels": ["A", "B"], "edges": [[0, 1, "x"]]}'
GRAPH_KEYS = "'id', 'object_id', 'vertex_labels', 'edges', 'metadata'"
EDGE_KEYS = "'source', 'target', 'label'"
VALUE = "VALUE_FROM_FILE"                # never shown in these messages
KEY = "KEY_FROM_FILE"
REPEAT = '{"%s": 1, "%s": "%s"}' % (KEY, KEY, VALUE)
SHAPES = ("%s", "[0, %s]", "[%s, 0]", '{"b": 0, "c": %s}', '{"b": %s, "c": 0}', '{"b": 0, "c": [0, %s]}', "[[%s]]")


def in_file(graph):
    """A file whose second graph (position 1) is `graph`."""
    return '{"graphs": [%s, %s]}' % (FIRST, graph)


def with_edges(edges):
    return in_file('{"id": "g", "vertex_labels": ["A", "B", "C"], "edges": [%s]}' % edges)


def second_edge(edge):
    """A file whose second graph has `edge` as its second edge (position 1)."""
    return with_edges('[0, 1, "x"], ' + edge)


def repeated_cases():
    """(name, file text, message)"""
    top, graph, edge = "top level of the file", "graph at position 1", "graph at position 1, edge at position 1"
    for key, one, two in (("graphs", "[%s]" % FIRST, "[]"), ("metadata", '{"a": 1}', "null")):
        for other in (one, two):
            base = {"graphs": "[%s]" % FIRST, "metadata": "{}"}
            base[key] = one
            text = "{" + ", ".join('"%s": %s' % kv for kv in base.items()) + ', "%s": %s}' % (key, other)
            yield "top %s %s" % (key, other[:8]), text, "the key '%s' appears more than once — %s" % (key, top)
            first = text.replace("{", '{"%s": %s, ' % (key, other), 1)
            yield "top first %s %s" % (key, other[:8]), first, "the key '%s' appears more than once — %s" % (key, top)
    yield "top unknown", '{"graphs": [%s], "%s": 1, "%s": "%s"}' % (FIRST, KEY, KEY, VALUE), "a key appears more than once — " + top
    base = {"id": '"g"', "object_id": '"h"', "vertex_labels": '["A", "B"]', "edges": '[[0, 1, "x"]]', "metadata": '{"a": 1}'}
    different = {"id": '"%s"' % VALUE, "object_id": '"%s"' % VALUE, "vertex_labels": '["%s", "B"]' % VALUE, "edges": "[]",
                 "metadata": '"%s"' % VALUE}
    for key in base:
        for other in (base[key], different[key]):
            text = "{" + ", ".join('"%s": %s' % kv for kv in base.items()) + ', "%s": %s}' % (key, other)
            yield "graph %s %s" % (key, other[:8]), in_file(text), "the key '%s' appears more than once — %s" % (key, graph)
    yield ("graph unknown", in_file('{"id": "g", "vertex_labels": ["A"], "%s": 1, "%s": "%s"}' % (KEY, KEY, VALUE)),
           "a key appears more than once — " + graph)
    base = {"source": "1", "target": "2", "label": '"x"'}
    different = {"source": "0", "target": "0", "label": '"%s"' % VALUE}
    for key in base:
        for other in (base[key], different[key]):
            text = "{" + ", ".join('"%s": %s' % kv for kv in base.items()) + ', "%s": %s}' % (key, other)
            yield "edge %s %s" % (key, other[:8]), second_edge(text), "the key '%s' appears more than once — %s" % (key, edge)
    yield ("edge repeated, first edge", with_edges('{"source": 0, "source": 0, "target": 1}'),
           "the key 'source' appears more than once — graph at position 1, edge at position 0")
    yield ("an escaped spelling of a plain key", in_file(r'{"id": "g", "\u0069d": "h", "vertex_labels": ["A"]}'),
           "the key 'id' appears more than once — " + graph)
    yield ("edge unknown", second_edge('{"source": 1, "target": 2, "%s": 1, "%s": "%s"}' % (KEY, KEY, VALUE)),
           "a key appears more than once — " + edge)


def unknown_cases():
    for key in ("edge", "Edges", "vertex_label", "name", "label", "source", "", KEY):
        yield ("graph %r" % key, in_file('{"id": "g", "vertex_labels": ["A", "B"], "%s": [[0, 1, "%s"]]}' % (key, VALUE)),
               "a key is not allowed here; the allowed keys are %s — graph at position 1" % GRAPH_KEYS)
    for key in ("lable", "Label", "weight", "id", "metadata", "", KEY):
        yield ("edge %r" % key, second_edge('{"source": 1, "target": 2, "%s": "%s"}' % (key, VALUE)),
               "a key is not allowed here; the allowed keys are %s — graph at position 1, edge at position 1" % EDGE_KEYS)


    yield ("edge unknown, first edge", with_edges('{"source": 0, "target": 1, "weight": 1}'),
           "a key is not allowed here; the allowed keys are %s — graph at position 1, edge at position 0" % EDGE_KEYS)
    yield ("an escaped unknown key", in_file(r'{"id": "g", "vertex_labels": ["A", "B"], "\u0065dge": [[0, 1, "x"]]}'),
           "a key is not allowed here; the allowed keys are %s — graph at position 1" % GRAPH_KEYS)


def endpoint_cases():
    for value in ("1.9", "1.0", "0.0", "1e0", '"1"', '"%s"' % VALUE, "true", "false", "null", "[1]", "{}"):
        for form in ('[%s, %s, "x"]', '{"source": %s, "target": %s, "label": "x"}', '{"target": %s, "source": %s}'):
            for pair in ((value, "2"), ("2", value), (value, value)):
                text = form % pair
                bad = [pair[0], pair[1]] if not form.startswith('{"target"') else [pair[1], pair[0]]
                name = "source" if bad[0] == value else "target"
                yield ("%s in %s" % (value, text), second_edge(text),
                       "edge endpoints must be integers: the %s is not a whole JSON number — graph at position 1, "
                       "edge at position 1" % name)
    for text in ('[0, 1.5, "x"]', '{"source": 0, "target": 1.5}'):
        yield ("first edge " + text, with_edges(text),
               "edge endpoints must be integers: the target is not a whole JSON number — graph at position 1, edge at position 0")
    for form in ('[%s, %s, "x"]', '{"source": %s, "target": %s}'):
        for pair, name in ((("-0.0", "2"), "source"), (("2", "-0.0"), "target")):
            yield ("-0.0 in " + form % pair, second_edge(form % pair),
                   "edge endpoints must be integers: the %s is not a whole JSON number — graph at position 1, "
                   "edge at position 1" % name)


def used_value_cases():
    """A repeated key in each used value, in each shape, with equal and different values."""
    graph = "graph at position 1"
    places = (
        ("id", in_file('{"id": %s, "vertex_labels": ["A"]}'), "the graph identifier — " + graph),
        ("object_id", in_file('{"object_id": %s, "vertex_labels": ["A"]}'), "the graph identifier — " + graph),
        ("first vertex label", in_file('{"id": "g", "vertex_labels": [%s, "B"]}'),
         "a vertex label — graph at position 1, vertex label at position 0"),
        ("second vertex label", in_file('{"id": "g", "vertex_labels": ["A", %s]}'),
         "a vertex label — graph at position 1, vertex label at position 1"),
        ("first list edge", with_edges("[0, 1, %s]"), "an edge label — graph at position 1, edge at position 0"),
        ("second list edge", second_edge("[1, 2, %s]"), "an edge label — graph at position 1, edge at position 1"),
        ("first edge object", with_edges('{"source": 0, "target": 1, "label": %s}'),
         "an edge label — graph at position 1, edge at position 0"),
        ("second edge object", second_edge('{"label": %s, "source": 1, "target": 2}'),
         "an edge label — graph at position 1, edge at position 1"))
    for name, text, where in places:
        for other in ("1", '"%s"' % VALUE):
            for shape in SHAPES:
                value = shape % ('{"%s": 1, "%s": %s}' % (KEY, KEY, other))
                yield "%s %s" % (name, value), text % value, "a key appears more than once in " + where


def list_edge_cases():
    """List edges that don't have exactly three items. Their endpoints aren't checked."""
    message = "a list edge must have exactly three items: [source, target, label] — graph at position 1, edge at position %d"
    for edge in ("[]", "[0]", "[0, 1]", '[0, 1, "x", 2]', '["%s"]' % VALUE, '[1.5, "%s"]' % VALUE,
                 '[true, 1.0, "x", "%s"]' % VALUE):
        yield "first " + edge, with_edges(edge), message % 0
        yield "second " + edge, second_edge(edge), message % 1
    yield "before a bad endpoint", with_edges('[0, 1], [0, 1.5, "x"]'), message % 0
    yield ("after a bad endpoint", with_edges('[0, 1.5, "x"], [0, 1]'),
           "edge endpoints must be integers: the target is not a whole JSON number — graph at position 1, edge at position 0")


def order_cases():
    """Two faults in one file: the message is for the first in the order of the checks."""
    def graph(extra="", ident='"g"', labels='["A", "B", "C"]', edges=""):
        return in_file('{"id": %s, "vertex_labels": %s, "edges": [%s]%s}' % (ident, labels, edges, extra))
    at, edge = "graph at position 1", "graph at position 1, edge at position 0"
    top = "the key 'graphs' appears more than once — top level of the file"
    unknown = "a key is not allowed here; the allowed keys are %s — %s"
    endpoint = "edge endpoints must be integers: the target is not a whole JSON number — " + edge
    used = "a key appears more than once in %s — "
    repeated_edge = '{"source": 0, "source": 0, "target": 1}'
    yield "top-level repeat, then no graphs list", '{"graphs": 5, "graphs": 5}', top
    yield "top-level repeat, then no graphs", '{"graphs": [], "graphs": []}', top
    yield "top-level repeat, then graph repeat", '{"graphs": [], "graphs": [{"id": "g", "id": "g"}]}', top
    yield ("no graphs list, then graph repeat", '{"graphs": {"id": "g", "id": "g"}}',
           "expected a 'graphs' list, or a top-level list of graphs")
    yield "graph repeat, then unknown graph key", graph(', "id": "g", "x": 1'), "the key 'id' appears more than once — " + at
    yield "unknown graph key, then edge repeat", graph(', "x": 1', edges=repeated_edge), unknown % (GRAPH_KEYS, at)
    yield "unknown graph key, then used value", graph(', "x": 1', ident=REPEAT), unknown % (GRAPH_KEYS, at)
    yield ("edge repeat, then unknown edge key", graph(edges='{"source": 0, "source": 0, "target": 1, "x": 1}'),
           "the key 'source' appears more than once — " + edge)
    yield ("unknown edge key, then endpoint", graph(edges='{"source": 0, "target": 1.5, "x": 1}'),
           unknown % (EDGE_KEYS, edge))
    yield ("edge repeat, then endpoint", graph(edges='{"source": 0, "source": 0, "target": 1.5}'),
           "the key 'source' appears more than once — " + edge)
    yield "first edge, then second edge", graph(edges='[0, 1.5, "x"], ' + repeated_edge), endpoint
    yield ("list edge length, then a repeat in the next edge", graph(edges="[0, 1], " + repeated_edge),
           "a list edge must have exactly three items: [source, target, label] — " + edge)
    yield "endpoint, then identifier", graph(ident=REPEAT, edges='[0, 1.5, "x"]'), endpoint
    yield "endpoint, then edge label", graph(edges='[0, 1.5, %s]' % REPEAT), endpoint
    yield ("list edge length, then identifier", graph(ident=REPEAT, edges="[0, 1]"),
           "a list edge must have exactly three items: [source, target, label] — " + edge)
    yield ("identifier, then vertex label", graph(ident=REPEAT, labels="[%s]" % REPEAT), used % "the graph identifier" + at)
    yield ("first vertex label, then second", graph(labels="[%s, %s]" % (REPEAT, REPEAT)),
           used % "a vertex label" + at + ", vertex label at position 0")
    yield ("vertex label, then edge label", graph(labels='["A", "B", %s]' % REPEAT, edges="[0, 1, %s]" % REPEAT),
           used % "a vertex label" + at + ", vertex label at position 2")
    yield ("first edge label, then second", graph(edges='[0, 1, %s], {"source": 1, "target": 2, "label": %s}' % (REPEAT, REPEAT)),
           used % "an edge label" + edge)
    yield "edge label, then a vertex number out of range", graph(edges="[0, 5, %s]" % REPEAT), used % "an edge label" + edge
    yield "identifier, then no vertex labels", in_file('{"id": %s}' % REPEAT), used % "the graph identifier" + at
    yield ("identifier, then edges that are not a list", in_file('{"id": %s, "vertex_labels": ["A"], "edges": 5}' % REPEAT),
           used % "the graph identifier" + at)
    yield ("vertex label, then a null id", in_file('{"id": null, "object_id": %s, "vertex_labels": [%s]}' % (REPEAT, REPEAT)),
           used % "a vertex label" + at + ", vertex label at position 0")
    for later in ('"id": "h", "id": "h"', '"id": "h", "x": 1', '"id": %s' % REPEAT):
        yield ("an older fault in the first graph, then " + later, '[{"id": "g"}, {%s, "vertex_labels": ["A"]}]' % later,
               "'vertex_labels' must be a non-empty list — graph g")
    yield ("a used value in the first graph, then a repeat in the second",
           '[{"id": %s, "vertex_labels": ["A"]}, {"id": "h", "id": "h"}]' % REPEAT, used % "the graph identifier" + "graph at position 0")


def other_refusals():
    """Files refused for other reasons, and their messages."""
    yield "no graphs list", '{"graph": []}', "expected a 'graphs' list, or a top-level list of graphs"
    yield "graphs is an object", '{"graphs": {}}', "expected a 'graphs' list, or a top-level list of graphs"
    yield "text", '"x"', "expected a 'graphs' list, or a top-level list of graphs"
    yield "empty list", "[]", "the graph population is empty: there is nothing to mine"
    yield "empty graphs", '{"graphs": []}', "the graph population is empty: there is nothing to mine"
    yield "a graph that is a number", in_file("5"), "each graph must be an object, got int — graph at position 1"
    yield "no id", in_file('{"vertex_labels": ["A"]}'), "each graph needs an 'id' — graph at position 1"
    yield "a null id", in_file('{"id": null, "object_id": "h", "vertex_labels": ["A"]}'), "each graph needs an 'id' — graph at position 1"
    yield ("the same id twice", in_file(FIRST), "duplicate graph id 'first': identifiers must be unique, because extents are "
           "reported by id — graph at position 1")
    for labels in ("", ', "vertex_labels": []', ', "vertex_labels": "A"'):
        yield "labels" + labels, in_file('{"id": "g"%s}' % labels), "'vertex_labels' must be a non-empty list — graph g"
    for edges in ("{}", "null", '"x"', "0"):
        yield "edges " + edges, in_file('{"id": "g", "vertex_labels": ["A"], "edges": %s}' % edges), "'edges' must be a list — graph g"
    for edge, shown in (("5", "5"), ("null", "None")):
        yield "edge " + edge, with_edges(edge), "each edge must be [source, target, label] or an object, got %s — graph g" % shown
    for edge in ("{}", '{"source": 0}', '{"target": 1, "label": "x"}'):
        yield "edge " + edge, with_edges(edge), "an edge object needs 'source' and 'target' — graph g"
    for a, b in ((-1, 2), (0, 3), (3, 0), (1, -1)):
        for edge in ("[%d, %d, \"x\"]" % (a, b), '{"source": %d, "target": %d}' % (a, b)):
            yield "edge " + edge, with_edges(edge), "edge (%d, %d) refers to a vertex outside 0..2 — graph g" % (a, b)
    yield ("a self-loop", with_edges('[1, 1, "x"]'),
           "self-loop at vertex 1: the accepted graph contract is simple and undirected — graph g")
    yield ("a repeated edge", with_edges('[0, 1, "x"], {"source": 1, "target": 0}'),
           "duplicate edge between 0 and 1: the contract is a SIMPLE graph. Encode bond order or multiplicity in the edge LABEL, "
           "never as a second edge — graph g")
    yield ("a null id, with a repeated key in object_id", in_file('{"id": null, "object_id": %s, "vertex_labels": ["A"]}' % REPEAT),
           "each graph needs an 'id' — graph at position 1")
    yield ("a repeated key in the label of an edge with no target", with_edges('{"source": 0, "label": %s}' % REPEAT),
           "an edge object needs 'source' and 'target' — graph g")
    for edge in ('[-0, 0, "x"]', '[0, -0, "x"]', '{"source": -0, "target": 0}'):
        yield ("a self-loop " + edge, with_edges(edge),
               "self-loop at vertex 0: the accepted graph contract is simple and undirected — graph g")


def accepted():
    """(name, file text, the (object_id, vertex_labels, edges) of each graph)"""
    one = ("first", ["A", "B"], [(0, 1, "x")])
    yield "an object", '{"graphs": [%s]}' % FIRST, [one]
    yield "a list", "[%s]" % FIRST, [one]
    yield "other keys at the top", '{"format": 1, "graphs": [%s], "graph": [], "edges": {"a": 1}, "": 0}' % FIRST, [one]
    yield "file metadata", '{"metadata": {"a": 1}, "graphs": [%s]}' % FIRST, [one]
    for value in ('{"a": 1, "a": 2}', '{"b": {"a": 1, "a": 1}}', '[{"edge": 1, "edge": 2}]', '{"graphs": 1, "graphs": 2}', "5", "null"):
        yield "file metadata " + value, '{"graphs": [%s], "metadata": %s}' % (FIRST, value), [one]
        yield "another key at the top " + value, '{"graphs": [%s], "other": %s}' % (FIRST, value), [one]
        yield ("graph metadata " + value, '[{"id": "first", "vertex_labels": ["A", "B"], "edges": [[0, 1, "x"]], "metadata": %s}]'
               % value, [one])
    yield "object_id", '[{"object_id": "h", "vertex_labels": ["A"], "edges": []}]', [("h", ["A"], [])]
    yield "id and object_id", '[{"object_id": "h", "id": "g", "vertex_labels": ["A"]}]', [("g", ["A"], [])]
    yield "a number as the id", '[{"id": 7, "vertex_labels": ["A"]}]', [("7", ["A"], [])]
    yield "an empty edge list", '[{"id": "g", "vertex_labels": ["A", "B"], "edges": []}]', [("g", ["A", "B"], [])]
    yield "no edges key", '[{"id": "g", "vertex_labels": ["A", "B"]}]', [("g", ["A", "B"], [])]
    yield ("converted labels", '[{"id": "g", "vertex_labels": [1, true, null, 1.5, ""], "edges": [[0, 1, 2], [1, 2, null], '
           '{"source": 3, "target": 4, "label": false}]}]',
           [("g", ["1", "True", "None", "1.5", ""], [(0, 1, "2"), (1, 2, "None"), (3, 4, "False")])])
    yield ("edge objects", '[{"id": "g", "vertex_labels": ["A", "B", "C"], "edges": [{"source": 0, "target": 1}, '
           '{"label": "y", "target": 0, "source": 2}]}]', [("g", ["A", "B", "C"], [(0, 1, ""), (2, 0, "y")])])
    yield ("the same keys in different objects", '[%s, {"id": "g", "vertex_labels": ["A", "B", "C"], "edges": '
           '[{"source": 0, "target": 1}, {"source": 1, "target": 2}]}]' % FIRST,
           [one, ("g", ["A", "B", "C"], [(0, 1, ""), (1, 2, "")])])
    for shape in SHAPES:
        value = shape % ('{"%s": 1, "other": "%s"}' % (KEY, VALUE))
        shown = str(json.loads(value))
        for key in ("id", "object_id"):
            yield "no repeat, %s %s" % (key, value), '[{"%s": %s, "vertex_labels": ["A"]}]' % (key, value), [(shown, ["A"], [])]
        yield ("no repeat, labels " + value, '[{"id": "g", "vertex_labels": ["A", %s, "C"], "edges": [[0, 1, %s], '
               '{"source": 1, "target": 2, "label": %s}]}]' % (value, value, value),
               [("g", ["A", shown, "C"], [(0, 1, shown), (1, 2, shown)])])
    yield "a repeat in an unused object_id", '[{"id": "g", "object_id": %s, "vertex_labels": ["A"]}]' % REPEAT, [("g", ["A"], [])]
    for metadata in ('[{"id": {"a": 1}, "vertex_labels": [{"b": [1]}, "B"], "edges": [[0, 1, [{"c": 2}]]], "metadata": %s}]',
                     '{"metadata": %s, "graphs": [{"id": {"a": 1}, "vertex_labels": [{"b": [1]}, "B"], "edges": [[0, 1, [{"c": 2}]]]}]}'):
        yield ("a repeat in metadata, and other objects as used values " + metadata[:12], metadata % REPEAT,
               [("{'a': 1}", ["{'b': [1]}", "B"], [(0, 1, "[{'c': 2}]")])])
    yield ("escaped allowed keys", r'[{"\u0069d": "g", "vertex_labels": ["A", "B"], "\u0065dges": [[0, 1, "x"]]}]',
           [("g", ["A", "B"], [(0, 1, "x")])])
    for edge, want in (('[-0, 1, "x"]', (0, 1, "x")), ('[1, -0, "x"]', (1, 0, "x")),
                       ('{"source": -0, "target": 1}', (0, 1, "")), ('{"source": 1, "target": -0}', (1, 0, ""))):
        yield "-0 in " + edge, '[{"id": "g", "vertex_labels": ["A", "B"], "edges": [%s]}]' % edge, [("g", ["A", "B"], [want])]


def state(folder):
    """Every item's name, and each file's content, inode and modification time; also the folder's own."""
    def item(p):
        s = os.stat(p)
        content = hashlib.sha256(open(p, "rb").read()).hexdigest() if os.path.isfile(p) else sorted(os.listdir(p))
        return content, s.st_ino, s.st_mtime_ns, s.st_mode
    return {".": item(folder), **{n: item(os.path.join(folder, n)) for n in sorted(os.listdir(folder))}}


def changed(before, after):
    return sorted(n for n in set(before) | set(after) if before.get(n) != after.get(n))


class JsonReader(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.path = os.path.join(self.dir, "graphs.json")

    def write(self, text):
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write(text)

    def write_bytes(self, data):
        with open(self.path, "wb") as fh:
            fh.write(data)

    def command(self, *options):
        """(exit code, stdout, stderr, number of calls to mine); mining is replaced and never runs"""
        out, err = io.StringIO(), io.StringIO()
        with unittest.mock.patch.object(sgpminer, "mine", side_effect=AssertionError("mining was reached")) as mine, \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = cli.main(["--input", self.path, *options], entry_name="sgp-miner", engine_located_by="test")
        return rc, out.getvalue(), err.getvalue(), mine.call_count

    def check_refused(self, text, message):
        self.write(text)
        self.check_input_refused(message)

    def check_input_refused(self, message):
        with self.assertRaises(GraphInputError) as caught:
            read_graphs(self.path)
        self.assertIs(type(caught.exception), GraphInputError)
        self.assertTrue(str(caught.exception))  # wording not compared (RD v1.0 §0.2)
        want = (2, "", "\nGRAPH INPUT ERROR\n  %s\n\nNothing was mined.\n" % message, 0)
        before = state(self.dir)
        self.assertEqual(self.command("--validate-only"), want)
        self.assertEqual(self.command(*OPTIONS, "--output", os.path.join(self.dir, "new", "out")), want)
        self.assertEqual(changed(before, state(self.dir)), [])           # no folder or file was made
        existing = os.path.join(self.dir, "existing")
        if not os.path.exists(existing):
            os.mkdir(existing)
            for name in OUTPUT_NAMES:
                with open(os.path.join(existing, name), "w") as fh:
                    fh.write("existing " + name)
        before, inside = state(self.dir), state(existing)
        self.assertEqual(sorted(inside), sorted((".", *OUTPUT_NAMES)))
        self.assertEqual(self.command(*OPTIONS, "--output", existing, "--export-frequent-population", "--export-interchange"), want)
        self.assertEqual((changed(before, state(self.dir)), changed(inside, state(existing))), ([], []))   # nothing changed

    def check_refusals(self, cases):
        for name, text, message in cases:
            with self.subTest(case=name):
                self.assertNotIn(VALUE, message)
                self.assertNotIn(KEY, message)
                self.check_refused(text, message)

    def test_repeated_keys_are_refused(self):
        self.check_refusals(repeated_cases())

    def test_unknown_keys_are_refused(self):
        self.check_refusals(unknown_cases())

    def test_endpoints_that_are_not_whole_numbers_are_refused(self):
        self.check_refusals(endpoint_cases())

    def test_repeated_keys_in_used_values_are_refused(self):
        self.check_refusals(used_value_cases())

    def test_list_edges_must_have_three_items(self):
        self.check_refusals(list_edge_cases())

    def test_the_first_problem_is_reported(self):
        self.check_refusals(order_cases())

    def check_hidden(self, message):
        """Refused with `message`; a displayed traceback of a direct call shows neither the file's name nor its content."""
        self.check_input_refused(message)
        self.check_direct_call(message)

    def check_direct_call(self, message):
        with self.assertRaises(GraphInputError) as caught:
            read_json(self.path)
        self.assertTrue(str(caught.exception))  # wording not compared (RD v1.0 §0.2)
        shown = "".join(traceback.format_exception(caught.exception))
        for text in (self.dir, "graphs.json", VALUE, "0xff", "Errno"):
            self.assertNotIn(text, shown)

    def test_a_file_that_is_not_utf8_is_refused(self):
        for data in (b"\xff\xfe", b'{"graphs": [{"id": "' + VALUE.encode() + b'\xff"}]}'):
            with self.subTest(data=data):
                self.write_bytes(data)
                self.check_hidden("the JSON input file is not valid UTF-8")

    def test_an_input_that_cannot_be_opened_or_read_is_refused(self):
        message = "cannot open or read the JSON input file"
        self.write("[]")
        with self.subTest(case="open"), unittest.mock.patch("graph_input.open", create=True,
                                                            side_effect=PermissionError(13, VALUE, self.path)):
            self.check_hidden(message)
        with self.subTest(case="read"), unittest.mock.patch("graph_input.json.load", side_effect=OSError(5, VALUE, self.path)):
            self.check_hidden(message)
        os.unlink(self.path)
        os.mkdir(self.path)
        with self.subTest(case="a folder"):
            self.check_hidden(message)

    def test_missing_paths_and_json_syntax_errors(self):
        self.check_direct_call("cannot open or read the JSON input file")
        with self.assertRaises(GraphInputError) as caught:
            read_graphs(self.path)
        self.assertTrue(str(caught.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertEqual(self.command("--validate-only")[0], 2)
        for data in (b"[", b"\xef\xbb\xbf[]"):
            with self.subTest(data=data):
                self.write_bytes(data)
                for read in (read_json, read_graphs):
                    with self.assertRaises(GraphInputError):  # wording not compared (RD v1.0 §0.2)
                        read(self.path)
                self.assertEqual(self.command("--validate-only")[0], 2)

    def test_a_file_that_disappears_after_the_first_check(self):
        """The file exists at the first check, and opening it then fails, as it would if the file had disappeared."""
        self.write("[]")
        with unittest.mock.patch("graph_input.open", create=True, side_effect=FileNotFoundError(2, VALUE, self.path)):
            self.check_hidden("cannot open or read the JSON input file")

    def test_direct_calls_to_the_reader(self):
        self.write("[%s]" % FIRST)
        self.assertEqual(read_json(self.path)["graphs"], [{"vertex_labels": ["A", "B"], "edges": [(0, 1, "x")], "object_id": "first"}])
        self.write('[{"id": "g", "vertex_labels": ["A"], "name": 1}]')
        with self.assertRaises(GraphInputError) as caught:
            read_json(self.path)
        self.assertTrue(str(caught.exception))  # wording not compared (RD v1.0 §0.2)

    def test_the_graph_queries_message_for_list_edges(self):
        whole = {"vertex_labels": ["A", "B"], "edges": [[0, 1, "x"]]}
        for edge in ([0, 1], [0, 1, "x", 2]):
            with self.subTest(edge=edge), self.assertRaises(GraphInputError) as caught:
                api.contains_pattern({"vertex_labels": ["A", "B"], "edges": [edge]}, whole)
            self.assertTrue(str(caught.exception))  # wording not compared (RD v1.0 §0.2)

    def test_other_refusals_and_their_messages(self):
        for name, text, message in other_refusals():
            with self.subTest(case=name):
                self.check_refused(text, message)
        self.write('{"graphs": [')
        with self.assertRaises(GraphInputError):  # wording not compared (RD v1.0 §0.2)
            read_graphs(self.path)
        self.assertEqual(self.command("--validate-only")[0], 2)

    def test_accepted_files(self):
        for name, text, want in accepted():
            with self.subTest(case=name):
                self.write(text)
                got = read_graphs(self.path)
                self.assertEqual([(g["object_id"], g["vertex_labels"], g["edges"]) for g in got["graphs"]], want)
                doc = json.loads(text)
                self.assertEqual(got["dataset_metadata"], doc.get("metadata") if isinstance(doc, dict) else None)
                for g, source in zip(got["graphs"], doc["graphs"] if isinstance(doc, dict) else doc):
                    self.assertTrue(all(type(x) is int for a, b, _ in g["edges"] for x in (a, b)))
                    meta = source.get("metadata")
                    self.assertEqual(g.get("_metadata"), meta if isinstance(meta, dict) else None)
                rc, _, err, calls = self.command("--validate-only")
                self.assertEqual((rc, err, calls), (0, "", 0))

    def test_the_file_is_parsed_once(self):
        self.write(in_file('{"id": "g", "vertex_labels": ["A"]}'))
        with unittest.mock.patch("graph_input.json.load", wraps=json.load) as load, \
                unittest.mock.patch("graph_input.json.loads", wraps=json.loads) as loads:
            read_graphs(self.path)
        self.assertEqual((load.call_count, loads.call_count), (1, 1))    # json.load calls json.loads once

    def test_the_graph_queries_ignore_extra_keys(self):
        """An extra key in an edge object is ignored, as before; a graph key that is not one of the graph keys is refused
        (E-rc25-01(c), registered; it was ignored before)."""
        edge = {"vertex_labels": ["A", "B"], "edges": [{"source": 0, "target": 1, "label": "x", "note": 1}]}
        self.assertTrue(api.contains_pattern(edge, edge))
        with self.assertRaises(api.GraphContractError):
            api.contains_pattern({**edge, "note": 1}, edge)

    def test_the_graph_queries_endpoint_handling_is_separate(self):
        """The graph queries' endpoint handling is separate from the JSON reader's. These fixed results record it as it is;
        they do not say that it is right. Review this test whenever the rule for the graph queries changes."""
        whole = {"vertex_labels": ["A", "B"], "edges": [[0, 1, "x"]]}
        for a, b in ((0, 1.0), (0.0, 1), (0, "1"), ("0", 1)):
            for edge in ([a, b, "x"], {"source": a, "target": b, "label": "x"}):
                with self.subTest(edge=edge):
                    g = {"vertex_labels": ["A", "B"], "edges": [edge]}
                    self.assertEqual([api.contains_pattern(g, whole), api.contains_pattern(whole, g)], [True, True])
                    self.assertEqual([api.find_occurrences(g, whole), api.find_occurrences(whole, g)], [[[0, 1]], [[0, 1]]])

    def test_the_shared_function_endpoint_conversion_is_separate(self):
        """The shared function's endpoint conversion is separate from the JSON reader's checks. These fixed results record it
        as it is; they do not approve it or say that it is right. Review this test whenever its rule changes.
        A number that is not whole, such as 1.9, is refused; it was cut to 1 before."""
        for a, b, want in ((True, 0, (1, 0)), (0, True, (0, 1)), (False, 1, (0, 1)), (1, False, (1, 0))):
            for edge in ([a, b, "x"], {"source": a, "target": b, "label": "x"}):
                with self.subTest(edge=edge):
                    got = _validate_graph({"id": "g", "vertex_labels": ["A", "B"], "edges": [edge]}, 0, set())["edges"]
                    self.assertEqual(got, [(*want, "x")])
                    self.assertEqual([type(x) for x in got[0]], [int, int, str])
        for a, b in ((1.9, 0), (0, 1.9)):
            for edge in ([a, b, "x"], {"source": a, "target": b, "label": "x"}):
                with self.subTest(edge=edge), self.assertRaises(GraphInputError) as caught:
                    _validate_graph({"id": "g", "vertex_labels": ["A", "B"], "edges": [edge]}, 0, set())
                self.assertTrue(str(caught.exception))  # wording not compared (RD v1.0 §0.2)

    def test_the_installed_command(self):
        """The real command, in its own process: each kind of refusal, and the matching correct file, which is mined."""
        graph = '{"id": "%s", "vertex_labels": ["A", "B"], "edges": [[0, 1, "x"]]}'
        good = '{"graphs": [%s]}' % ", ".join(graph % i for i in "abc")
        bad = {"repeated": (good.replace('"edges": [[0, 1, "x"]]}', '"edges": [[0, 1, "x"]], "edges": []}', 1),
                            "the key 'edges' appears more than once — graph at position 0"),
               "unknown": (good.replace('"edges"', '"edge"', 1),
                           "a key is not allowed here; the allowed keys are %s — graph at position 0" % GRAPH_KEYS),
               "endpoint": (good.replace("[0, 1,", "[0, 1.9,", 1), "edge endpoints must be integers: the target is not a whole JSON "
                            "number — graph at position 0, edge at position 0")}

        def run(name):
            out = os.path.join(self.dir, "out-" + name)
            r = subprocess.run([sys.executable, "-B", os.path.join(ROOT, "bin", "sgp-miner"), "--input", self.path, *OPTIONS,
                                "--output", out], capture_output=True, encoding="utf-8",
                               env={**os.environ, "PYTHONIOENCODING": "utf-8"})
            return r.returncode, r.stdout, r.stderr, out
        for name, (text, message) in bad.items():
            with self.subTest(case=name):
                self.assertNotEqual(text, good)
                self.write(text)
                rc, stdout, stderr, out = run(name)
                self.assertEqual((rc, stdout), (2, ""))  # the message inside is not compared (RD v1.0 §0.2); heading, exit code and 'Nothing was mined.' kept
                self.assertTrue(stderr.startswith("\nGRAPH INPUT ERROR\n  ") and stderr.endswith("\n\nNothing was mined.\n"), stderr)
                self.assertFalse(os.path.lexists(out))
                self.write(good)
                rc, _, stderr, out = run(name + "-corrected")
                self.assertEqual((rc, stderr), (0, ""))
                with open(os.path.join(out, "graph_patterns.json"), encoding="utf-8") as fh:
                    self.assertIn('"x"', fh.read())                       # the edge was mined


if __name__ == "__main__":
    unittest.main()
