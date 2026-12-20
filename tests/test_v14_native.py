# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""REAL engine: the engine the package would use is loaded (the bundled build, or SGP_MINER_ENGINE_DIR). Small fixed
valid inputs only. Every test checks, at its start and end, that the engine in this process was loaded from that engine
folder.

- fca.build of an engine-made result gives exactly the compiled function's whole concept-set data (every field, not
  only its JSON view), with and without intents, and its public fields are those data (the request: the result with its
  final threshold recorded in the provenance).
- The JSON view of a concept set built by the engine is the engine's own text, also after the public `concepts` list is
  edited in place (the view's check does not read that list)."""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_native_controls as N  # noqa: E402
sgpminer = N.sgpminer
SMALL, CFG = N.SMALL, N.CFG
FIELDS = ("concepts", "patterns", "sgp_arcs", "stable_poset_covers", "object_ids", "object_id_method",
          "object_universe_id", "universe_declaration", "has_intents")


def recorded(r):
    """`r` as fca.build passes it to the engine: its record's provenance with the final threshold
    ('sgpminer.final_threshold', canonical decimal text)."""
    import copy
    r = copy.deepcopy(r)
    r["record"]["provenance"] = dict(r["record"].get("provenance") or {},
                                     **{"sgpminer.final_threshold": str(r["record"]["final_threshold"])})
    return r


class BuildGivesTheCompiledData(N.Base):
    def test_the_whole_concept_set_data_equal_the_compiled_functions(self):
        r = sgpminer.mine(SMALL, **CFG)
        for intents in (True, False):
            with self.subTest(intents=intents):
                got = sgpminer.fca.build(SMALL, r, intents=intents, **CFG)
                want = sgpminer._sgpminer.fca_build(SMALL, recorded(r), intents, **CFG)
                self.assertEqual(set(got._d), set(want))
                for key in sorted(want):
                    self.assertEqual(got._d[key], want[key], key)
                for name in FIELDS:
                    self.assertEqual(getattr(got, name), want[name], name)
                self.assertEqual(got.to_json(), want["json"])


class JsonViewOfAnEngineConceptSet(N.Base):
    def test_the_view_is_the_engines_text_after_the_list_is_edited(self):
        r = sgpminer.mine(SMALL, **CFG)
        for edit in ("pop", "append"):
            with self.subTest(edit=edit):
                cs = sgpminer.fca.build(SMALL, r, intents=True, **CFG)
                text = cs._d["json"]
                self.assertGreaterEqual(len(cs.concepts), 1)
                if edit == "pop":
                    cs.concepts.pop()
                else:
                    cs.concepts.append(dict(cs.concepts[0]))
                self.assertIs(cs.to_json(), text)


if __name__ == "__main__":
    unittest.main()
