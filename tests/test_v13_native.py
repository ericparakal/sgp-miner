# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""REAL engine: the engine the package would use is loaded (the bundled build, or SGP_MINER_ENGINE_DIR). Small fixed
inputs only. Every test checks, at its start and end, that the engine in this process was loaded from that engine folder.

- fca.equivalence_classes compares extents as sets: a population member whose extent names the same objects in another
  order is in the same class as the engine-made member (the engine itself groups by the exact extent it is given).
- For engine-made populations and results, fca.equivalence_classes, fca.full_lattice and fca.build give exactly what the
  compiled functions give for the same valid input (the checks of this version change no valid result)."""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_native_controls as N  # noqa: E402
sgpminer = N.sgpminer
SMALL, CFG = N.SMALL, N.CFG


def population():
    return sgpminer.enumerate_frequent(SMALL, min_support=2)["patterns"]


class EquivalenceClassesCompareSets(N.Base):
    def test_the_same_objects_in_another_order_are_one_class(self):
        pop = population()
        wide = [p for p in pop if len(p["extent"]) >= 2]
        self.assertTrue(wide, "the fixture has no extent with two or more objects")
        p = wide[0]
        swapped = dict(p, extent=list(reversed(p["extent"])))
        self.assertNotEqual(swapped["extent"], p["extent"])
        got = sgpminer.fca.equivalence_classes([p, swapped])
        self.assertEqual([(c["extent"], c["members"]) for c in got], [(sorted(p["extent"]), [0, 1])])

    def test_a_reordered_population_gives_the_classes_of_the_engine_made_one(self):
        pop = population()
        expected = sgpminer.fca.equivalence_classes(pop)
        reordered = [dict(p, extent=list(reversed(p["extent"]))) if i % 2 else p for i, p in enumerate(pop)]
        self.assertEqual(sgpminer.fca.equivalence_classes(reordered), expected)


def recorded(r):
    """`r` as fca.build passes it to the engine: its record's provenance with the final threshold
    ('sgpminer.final_threshold', canonical decimal text)."""
    import copy
    r = copy.deepcopy(r)
    r["record"]["provenance"] = dict(r["record"].get("provenance") or {},
                                     **{"sgpminer.final_threshold": str(r["record"]["final_threshold"])})
    return r


class ValidInputsGiveTheCompiledResults(N.Base):
    def test_equivalence_classes_and_full_lattice_of_an_engine_made_population(self):
        pop = population()
        self.assertTrue(all(p["extent"] == sorted(set(p["extent"])) for p in pop))
        self.assertEqual(sgpminer.fca.equivalence_classes(pop), sgpminer._sgpminer.fca_equivalence_classes(pop))
        self.assertEqual(sgpminer.fca.full_lattice(pop, len(SMALL)), sgpminer._sgpminer.fca_full_lattice(pop, len(SMALL), 0))

    def test_build_of_an_engine_made_result(self):
        r = sgpminer.mine(SMALL, **CFG)
        for intents in (True, False):
            with self.subTest(intents=intents):
                got = sgpminer.fca.build(SMALL, r, intents=intents, **CFG).to_json()
                want = sgpminer.fca.ConceptSet(sgpminer._sgpminer.fca_build(SMALL, recorded(r), intents,
                                                                      **CFG)).to_json()
                self.assertEqual(got, want)


if __name__ == "__main__":
    unittest.main()
