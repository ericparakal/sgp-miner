# SGP-Miner 1.0.0: known limitations

*Version 1.2 of this list (13 Dec 2026).*

These limitations are **accepted** for version 1.0.0. They are documented, not corrected. None of them changes a mining result for valid, plain-valued input in an ordinary single-user save.

Severities come from the independent AI-assisted reviews and are kept unchanged: **P1** = serious in the circumstances described, **P2** = material, **P3** = minor.

## 1. Saving while another program changes the same file

| Severity | Limitation | What it means for you |
|---|---|---|
| P1 | **Drives without an exchange operation** (for example WSL Windows drives `/mnt/c`, `/mnt/e`): the save uses an ordinary rename and then confirms the result by comparing bytes. If another program changes the destination at the same moment, the report can name the wrong earlier file as the one replaced, or say "not determined" for a save that did complete (the final folder sync is then skipped). | Do not let two programs write the same file name at the same time. After a "not determined" report, check the file yourself. |
| P1 | On such drives, while another program swaps the destination, the confirmation can open a special file (for example a pipe) placed there in between. | As above. |
| P1 | On such drives, if the destination is removed and its inode number reused at that instant, a different file could be confirmed as the verified one; an in-place change after the check is not detected. | As above. |
| P1 | On such drives, the ordinary rename can overwrite a file that another program created after SGP-Miner looked at the name. | As above. |
| P1 | **Ordinary Linux drives:** a short window remains between SGP-Miner's last look at the destination and its single exchange. A file that another program puts there in that window is kept and reported, never removed. | The report names where that file is. |
| P1 | Exclusive saves on filesystems without hard links or a no-replace rename (for example FAT/exFAT) make the final name visible while the file is still being filled. | Another program can see a partial file during the save. |
| P2 | On such filesystems, an interrupted copy (for example Ctrl-C) may end without saying what the final name holds. | Check the file after an interrupted save. |

## 2. Reports, warnings and leftovers after unusual failures

| Severity | Limitation | What it means for you |
|---|---|---|
| P2 | If the check of the private staging folder itself fails with an error (for example a disk error), the cleanup can still remove that folder if it is empty. | An empty folder can be removed; no file is lost. |
| P2 | If a folder is moved or renamed during a save, some messages and error fields show the path as you typed it, not where the entry is now. | Look for the entry where the folder now is. |
| P2 | After some unusual failures, a leftover `.sgp-stage-…` folder is not mentioned in a warning, or the warning is generic. | Leftover `.sgp-stage-…` folders can be removed by hand once no save is running. |
| P3 | In one race (another program creates the destination during the save), the report field `restored` is `None` (unknown). | Status information only. |

## 3. Folders and permissions

| Severity | Limitation | What it means for you |
|---|---|---|
| — | SGP-Miner's private staging folder must belong to you. A filesystem that reports another owner for your new folders (for example a network or removable drive mounted for another user) is refused for saving, before anything is written. | Save into folders that you own; mount such drives with your own user ID. WSL Windows drives work. |
| P2 | In a setgid group folder, a saved file can get your own group instead of the folder's group. | Check and correct the group with `chgrp` if colleagues need to read the file. |
| P2 | With a umask that removes your own read permission, saves stop before writing. | Use an ordinary umask. |
| — | On filesystems that report a fixed mode (WSL Windows drives, FAT, exFAT), the private folder's mode 700 is not enforced. | Others with access to the drive may see the staging folder during a save. |

## 4. Settings given as unusual Python objects

| Severity | Limitation | What it means for you |
|---|---|---|
| P1 | In `enumerate_frequent`, a `float` or `str` **subclass that defines `__index__`** given as `max_graph_size` is not checked by SGP-Miner; the engine uses the value it returns, so the range and graph-size rule are bypassed. | Use plain integers (or NumPy integers). Plain `float` and `str` values are refused. |
| P1 | `mine_by_group` reads every setting once and uses those values for all groups. A setting object whose value changes between reads gets its first value everywhere. | Plain values are not affected. |
| — | **The caller is trusted.** Objects written to deceive SGP-Miner (whose own `__eq__`, `__iter__`, `__bool__` or number conversions give inconsistent answers), and deliberate interference by your own account with files or with the private staging folder during a save, are outside protection; their outcome is not defined. | Ordinary subclasses of `list`, `tuple`, `dict`, `str` and `int` and accidental concurrency are handled. |

## 5. The reserved provenance names (`sgpminer.…`)

| Severity | Limitation | What it means for you |
|---|---|---|
| P1 | When a result's `record` or `provenance` key is itself an unusual `str` subclass, two conflicting `sgpminer.final_threshold` entries can escape the duplicate check; one generated value is written. | Plain dict keys are checked. |
| P1 | A file made by other means that used `sgpminer.final_threshold` for something else: a concept set with text there is refused by `fca.load`; a number there that fits the deltas is shown as the final threshold although it was never one. `fca.build` / `fca.save` can refuse a mining result carrying that name. | Do not use names beginning with `sgpminer.` for your own metadata. Files written by SGP-Miner never contain such an entry. |
| P2 | The provenance check runs before the destination path and the other settings are checked, so with several errors in one call a different error may be reported first. | Rely on the exception classes. |
| — | A concept set saved by an earlier build has no `sgpminer.final_threshold` entry; its JSON view shows `"FinalThreshold": null`. | Use the mining result's `final_threshold` for such files. |

## 6. Files not written by SGP-Miner

| Severity | Limitation | What it means for you |
|---|---|---|
| P1 | `fca.load` and `load_result` do not check: that a description holds exactly the maximal members of an intent; that an intent lists every stored pattern whose extent contains the concept's extent; a few cross-checks between a file's recorded settings and its stored objects. | Hand-made or edited files that violate these can be accepted. Files written by SGP-Miner always satisfy them. |
| — | Covering minimality of arcs (that no other stable pattern lies between the two patterns of an arc) is not checked; only strict inclusion and the Δ bound. | As above. |
| — | Serialization is checked by the qualification tests, not on every save. The input checks, the stored-file check and safe publication run on every save. | — |
| — | Edge outputs of the compiled pieces are not otherwise checked (`fca.load` occurrences; `.tve` reader counts). | — |

## 6a. The intent definition (FREQ)

| Severity | Limitation | What it means for you |
|---|---|---|
| — | **What the software computes for intents (FREQ):** intents and descriptions range over the frequent patterns enumerated with the run's settings, not over all common subgraphs; so a concept's intent can omit common subgraphs that are infrequent. Retained concepts may have extents smaller than `min_support`, and a result can retain the empty extent. These statements describe what version 1.0.0 does; they are not a recommendation about which scientific definition to use. | If your analysis needs the intents of concepts with fewer than `min_support` graphs, or needs a different definition, take this into account. The exact behaviour and the condition under which FREQ differs from the literature definition are in `docs/MANUAL.md`, "Intents and descriptions: a restricted definition (FREQ)". |

## 6b. Pass the run's settings to the FCA and intent calls

| Severity | Limitation | What it means for you |
|---|---|---|
| — | `fca.build`, `fca.save`, `compute_intents` and `Miner.intents` do **not** take the settings from the mining result; settings that are left out take their **defaults**. When the result records its settings (`record["effective_config"]`, as every result made by `mine()` or `Miner` does), 1.0.0 compares them and **refuses** a difference ("a setting differs from the run's setting: …"). A result **without** recorded settings (for example one built by hand or by other code) is **not** compared, so defaults are used silently. | Always pass the same `min_support`, `max_graph_size`, `include_single_vertex`, `support_universe` and label scheme to the FCA and intent calls as to mining (or pass the run's `effective_config` unchanged). See `docs/MANUAL.md` ("The settings the output depends on"). |

## 7. Memory, speed and size

| Severity | Limitation | What it means for you |
|---|---|---|
| — | **Small compiled saves are slower** than in the earlier build, because every save reads back and checks what it wrote: about +0.1 s (+33–38 %) for small result saves with the engine's writer and +0.3–1 s (+21–38 %) for concept-set saves with intents, on synthetic workloads. Streaming saves are 29–45 % faster. | Use the streaming writer for large results anyway. |
| — | **One memory measurement sits at its limit:** a synthetic compiled save measured 100.6–101.5 MiB (medians in different sessions) against a limit of 101.46 MiB. All other memory measurements pass. | Less than half a megabyte on a 100 MB save. |
| — | The engine's own writer and loader need much memory on large results; its `.gz` writer has a 4 GiB limit. | Use the memory-saving (streaming) writer for large results. |
| — | `fca.full_lattice` stops at its extent limit; covers and intermediate concepts beyond it are not computed or checked. | Set the limit for your problem size. |
| — | Concept-set building (`fca.build`) was not qualified at the two largest sizes tested (about 39 and 126 million extent elements), because of its projected memory (for the smaller one, an estimate: 24.7 GiB at the point estimate, 11.7 GiB at the lower bound). Mining at those sizes was qualified. | Check available memory before building concept sets from very large results. |

## 8. Platform, tools and tests

| Severity | Limitation | What it means for you |
|---|---|---|
| P2 | Reading from a pipe whose writer has connected and then stopped without closing waits; there is no timeout. | Make sure the writer closes the pipe. |
| — | Calls from several threads of one process at once are not tested and not supported. Concurrent command runs must not share a parent output folder. | Use one thread, or separate processes. |
| — | Engine loading needs Linux with `/proc` and sealed in-memory files; otherwise nothing is loaded (exit code 2). | — |
| P2 | `tests/check_engine_runtime.py` refuses an engine file larger than 64 MiB, also for an engine you built yourself. | Strip a custom build, or check its digest by other means. Mining is not affected. |
| P2 | Some shipped tests check that a protection exists but would not notice a weaker version of it. | Test strength only. |
| P3 | Minor inaccuracies in some test descriptions and test output (`ResourceWarning`). | No effect on the product. |
| — | Some engine-loading tests are skipped on Python installations without a standard-library extension file. | They pass where that file exists. |
| — | **No independent human certification.** Qualification is tool-based with AI-assisted review. | Not a guarantee of the absence of defects. |

The documentation corrections are in `RELEASE_NOTES.md`, "Notes on the manuals".
