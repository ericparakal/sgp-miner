# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""A source check of the engine package's rechecks (no engine is loaded; the package's Python source is parsed).

Every recheck is tri-state: MATCH, MISMATCH or UNKNOWN, and UNKNOWN refuses. The rules, checked on the source:
(A) a verdict function returns only the three verdict constants (or another verdict function's result);
(B) no test of None, _UNREADABLE or _UNKNOWN leads to MATCH, True, a bare return or a skip in a check function;
(C) no `except` in a check function returns True or None, and no check function has `pass`;
(D) an early exit (an `if` whose whole body is a bare return, return None or continue) in a check function is taken
    only on an _ABSENT test, and each one is listed with its reason in tests/recheck_early_exits.tsv (the dispatcher
    _require itself returns on MATCH);
(E) a verdict is consumed only by _require (or returned by another verdict function): nothing bypasses it.
A control checks that the rules flag the fail-open pattern `MATCH if given is None or run is None or ...`."""
import ast, csv, os, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(os.path.dirname(HERE), "engine", "prebuilt", "sgpminer", "__init__.py")
ALLOW = os.path.join(HERE, "recheck_early_exits.tsv")
VERDICTS = {"_MATCH", "_MISMATCH", "_UNKNOWN"}
UNSURE = {"None", "_UNREADABLE", "_UNKNOWN"}
# The rechecks of a save (and of the routes that reuse a run), and the read-back's gate.
# rc25: the save routes' rechecks are RULES' (sgpminer/_rules.py, require: tri-state, fail closed); v1.5's save-boundary
# rechecks (_identity_request, _recheck_request, _verified_entry, _value/_computed/_scheme/_token_verdict) are deleted
# pass B: the rebind routes' own rechecks (_check_identity, _check_settings, _same_scheme, _check_saved_result and the
# verdict helpers) are deleted too; _check_rebind/_rebind_rules call RULES (check_run, check_settings, recheck).
# Pass C: the verdict family (_Verdict, _MATCH/_MISMATCH, _require, _RUN_UNKNOWN) had no product user and was removed
CHECKS = ("_check_rebind", "_rebind_rules")


def verdict_functions(tree):
    return {f.name for f in tree.body if isinstance(f, ast.FunctionDef) and
            (f.name.endswith("_verdict") or f.name == "_same_scheme")}


def names_in(node):
    out = set()
    for n in ast.walk(node):
        if isinstance(n, ast.Name):
            out.add(n.id)
        elif isinstance(n, ast.Constant) and n.value is None:
            out.add("None")
    return out


def returns_verdict(node, verdicts):
    if isinstance(node, ast.Name):
        return node.id in VERDICTS
    if isinstance(node, ast.IfExp):
        return returns_verdict(node.body, verdicts) and returns_verdict(node.orelse, verdicts)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        return node.func.id in verdicts
    return False


def is_exit(stmt):
    return isinstance(stmt, ast.Continue) or (isinstance(stmt, ast.Return) and (
        stmt.value is None or (isinstance(stmt.value, ast.Constant) and stmt.value.value is None)))


def opens_up(node):
    """True for MATCH, True, None or a bare exit."""
    if isinstance(node, ast.Name) and node.id == "_MATCH":
        return True
    if isinstance(node, ast.Constant) and node.value in (True, None):
        return True
    return False


def findings(source, allow=()):
    tree = ast.parse(source)
    verdicts = verdict_functions(tree)
    funcs = {f.name: f for f in tree.body if isinstance(f, ast.FunctionDef)}
    out = []
    for name in sorted(verdicts):
        for n in ast.walk(funcs[name]):
            if isinstance(n, ast.Return) and not returns_verdict(n.value, verdicts):
                out.append(("A", name, ast.unparse(n)))
    for name in [c for c in CHECKS if c in funcs] + sorted(verdicts - set(CHECKS)):
        f = funcs[name]
        for n in ast.walk(f):
            if isinstance(n, ast.If) and names_in(n.test) & UNSURE:
                for stmt in n.body:
                    if is_exit(stmt) or isinstance(stmt, ast.Pass) or (
                            isinstance(stmt, ast.Return) and opens_up(stmt.value)):
                        out.append(("B", name, ast.unparse(n.test)))
            if isinstance(n, ast.IfExp) and names_in(n.test) & UNSURE and opens_up(n.body):
                out.append(("B", name, ast.unparse(n)))
            if isinstance(n, ast.ExceptHandler):
                for stmt in ast.walk(n):
                    if isinstance(stmt, ast.Return) and (stmt.value is None or opens_up(stmt.value)):
                        out.append(("C", name, "except returns " + ast.unparse(stmt)))
            if isinstance(n, ast.Pass):
                out.append(("C", name, "pass"))
            if isinstance(n, ast.If) and name != "_require" and len(n.body) == 1 and is_exit(n.body[0]):
                test = ast.unparse(n.test)
                if "_ABSENT" not in names_in(n.test) or (name, test) not in allow:
                    out.append(("D", name, test))
    # (E): every call of a verdict function is _require's first argument or a verdict function's returned value
    parents = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[child] = node
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in verdicts:
            up = parents.get(node)
            ok = (isinstance(up, ast.Call) and isinstance(up.func, ast.Name) and up.func.id == "_require"
                  and up.args and up.args[0] is node)
            if not ok:
                walk = node
                while walk in parents and not isinstance(walk, ast.FunctionDef):
                    walk = parents[walk]
                inside = walk.name if isinstance(walk, ast.FunctionDef) else None
                ok = inside in verdicts and isinstance(parents.get(node), (ast.Return, ast.IfExp))
            if not ok:
                out.append(("E", node.func.id, ast.unparse(parents.get(node, node))))
    return out


def allowed():
    with open(ALLOW, encoding="utf-8", newline="") as fh:
        rows = [r for r in csv.reader(fh, delimiter="\t") if r and not r[0].startswith("#")]
    for r in rows:
        assert len(r) == 3 and r[2].strip(), "every early exit needs a reason: %r" % (r,)
    return {(r[0], r[1]) for r in rows}


class RecheckRules(unittest.TestCase):
    def test_the_package_follows_the_rules(self):
        with open(SRC, encoding="utf-8") as fh:
            source = fh.read()
        tree = ast.parse(source)
        funcs = {f.name for f in tree.body if isinstance(f, ast.FunctionDef)}
        self.assertEqual([c for c in CHECKS if c not in funcs], [], "a listed check function is missing")
        self.assertEqual(findings(source, allowed()), [])

    def test_every_listed_early_exit_exists(self):
        with open(SRC, encoding="utf-8") as fh:
            found = {(f[1], f[2]) for f in findings(fh.read(), ()) if f[0] == "D"}
        self.assertEqual(sorted(allowed() - found), [], "the allow file lists an early exit that is not in the source")

    def test_every_reviewed_input_check_exit_exists_and_has_a_reason(self):
        """tests/recheck_input_check_allow.tsv: each row names an `if` in the named function whose body is only an early
        exit or a skip, with a written reason; none is in a recheck function."""
        here = os.path.dirname(SRC)
        with open(os.path.join(HERE, "recheck_input_check_allow.tsv"), encoding="utf-8", newline="") as fh:
            rows = [r for r in csv.reader(fh, delimiter="\t") if r and not r[0].startswith("#")]
        self.assertTrue(rows)
        for file, function, test, rule, reason in rows:
            with self.subTest(function=function, test=test):
                self.assertTrue(reason.strip() and rule in ("A", "B", "D"))
                with open(os.path.join(here, file), encoding="utf-8") as fh:
                    tree = ast.parse(fh.read())
                funcs = {f.name: f for f in tree.body if isinstance(f, ast.FunctionDef)}
                if rule == "A":                       # a reviewed return statement (its exact source)
                    want = ast.unparse(ast.parse(test).body[0])
                    found = [n for n in ast.walk(funcs[function]) if isinstance(n, ast.Return) and ast.unparse(n) == want]
                    self.assertEqual(len(found), 1, "the reviewed return is not in the source")
                    self.assertNotIn("_MATCH", {x.id for x in ast.walk(found[0]) if isinstance(x, ast.Name)})
                    continue
                self.assertNotIn(function, CHECKS)
                want = ast.unparse(ast.parse(test, mode="eval").body)
                found = [n for n in ast.walk(funcs[function]) if isinstance(n, ast.If) and ast.unparse(n.test) == want
                         and len(n.body) == 1 and is_exit(n.body[0])]
                self.assertEqual(len(found), 1, "the reviewed exit is not in the source")

    def test_the_rules_flag_the_fail_open_pattern(self):
        control = (
            "_MATCH, _MISMATCH, _UNKNOWN = 1, 2, 3\n"
            "def _require(outcome, fail, mismatch, unknown=None):\n"
            "    if outcome is _MATCH:\n"
            "        return\n"
            "    raise fail(mismatch)\n"
            "def _recheck_request(given, run, fail):\n"
            "    _require(_MATCH if given is None or run is None or given == run else _MISMATCH, fail, 'x')\n"
            "def _check_rebind(config, record):\n"
            "    if record is None:\n"
            "        return\n"
            "    try:\n"
            "        x = 1\n"
            "    except Exception:\n"
            "        return True\n"
            "def _bad_verdict(a):\n"
            "    return a is None\n"
            "def _rebind_rules(a):\n"
            "    v = _bad_verdict(a)\n")
        kinds = {f[0] for f in findings(control, ())}
        self.assertEqual(kinds, {"A", "B", "C", "D", "E"})


if __name__ == "__main__":
    unittest.main()
