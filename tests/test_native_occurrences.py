# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""REAL engine: the engine the package would use is loaded (the bundled build, or SGP_MINER_ENGINE_DIR). Small fixed
inputs only. Every test checks, at its start and end, that the engine in this process was loaded from that engine folder.

The occurrence setting given to a save is recorded, on and off, by the engine's result writer and by the memory-saving
writer, which write the same bytes (.json and .json.gz); the FCA concept-set save records it too; a loaded file shows it."""
import hashlib, json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_native_controls as N  # noqa: E402
sgpminer = N.sgpminer
SMALL, CFG, RAW = N.SMALL, N.CFG, N.RAW
NOT_RECORDED = "the engine writer did not record the occurrence setting"


class Base(N.Base):
    def text(self, path):
        with open(path, "rb") as f:
            data = f.read()
        if path.endswith(".gz"):
            import gzip
            data = gzip.decompress(data)
        return json.loads(data.decode("utf-8"))


class OccurrenceSetting(Base):
    def test_both_writers_record_the_setting_and_agree(self):
        from streaming_interchange import save_result_streaming
        for flag in (True, False):
            r = sgpminer.mine(SMALL, occurrences=flag, **CFG)
            self.assertEqual(any(g["occurrences"] for g in r["graph_patterns"]), flag)
            for name in ("o.json", "o.json.gz"):
                with self.subTest(occurrences=flag, name=name):
                    a = os.path.join(self.dir, "engine_%s_%s" % (flag, name))
                    b = os.path.join(self.dir, "stream_%s_%s" % (flag, name))
                    sgpminer.save_result(r, SMALL, a, label_scheme=RAW, occurrences=flag, **CFG)
                    save_result_streaming(r, SMALL, b, label_scheme=RAW, occurrences=flag, **CFG)
                    doc = self.text(a)
                    self.assertEqual((doc["mining_parameters"]["collect_occurrences"],
                                      doc["scientific"]["occurrences_collected"]), (flag, flag), NOT_RECORDED)
                    with open(a, "rb") as fa, open(b, "rb") as fb:
                        self.assertEqual(hashlib.sha256(fb.read()).hexdigest(), hashlib.sha256(fa.read()).hexdigest(),
                                         "the streaming bytes differ from the engine's")
                    loaded = sgpminer.load_result(a, SMALL)
                    self.assertIs(loaded["record"]["effective_config"]["collect_occurrences"], flag)
                    self.assertEqual(loaded["graph_patterns"], r["graph_patterns"])

    def test_the_setting_left_out_is_recorded_as_off(self):
        r = sgpminer.mine(SMALL, occurrences=True, **CFG)
        a = os.path.join(self.dir, "engine.json")
        sgpminer.save_result(r, SMALL, a, label_scheme=RAW, **CFG)
        doc = self.text(a)
        self.assertEqual((doc["mining_parameters"]["collect_occurrences"], doc["scientific"]["occurrences_collected"]),
                         (False, False))

    def test_the_concept_set_save_records_the_setting(self):
        for flag in (True, False):
            r = sgpminer.mine(SMALL, occurrences=flag, **CFG)
            for intents in (True, False):
                with self.subTest(occurrences=flag, intents=intents):
                    p = os.path.join(self.dir, "c_%s_%s.json" % (flag, intents))
                    sgpminer.fca.save(SMALL, r, p, intents=intents, occurrences=flag, **CFG)
                    self.assertIs(self.text(p)["mining_parameters"]["collect_occurrences"], flag, NOT_RECORDED)
                    built = sgpminer.fca.build(SMALL, r, intents=intents, occurrences=flag, **CFG)
                    loaded = sgpminer.fca.load(p)
                    self.assertEqual([c["extent"] for c in loaded.concepts], [c["extent"] for c in built.concepts])


if __name__ == "__main__":
    unittest.main()
