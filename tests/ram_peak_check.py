# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""HELD (not a test module; no script runs it): the memory of the save routes on a synthetic valid population mined by the
bundled engine (K path graphs of 2 to 6 vertices, five kinds in turn; nested paths give patterns whose extents hold most
graphs). No real data. Run one process per configuration, ideally in its own control group (for example
`systemd-run --user --scope -p MemoryMax=10G -p MemorySwapMax=0 ...`) and read that group's `memory.peak` and
`memory.swap.peak` when the process ends: they are the control-group peak and swap figures.

For each route, in turn: pass 1 without tracing measures the save phase's process peak (VmHWM reset through
/proc/self/clear_refs before the save, minus the resident size just before it); pass 2 measures the peak of Python
allocations during the save (tracemalloc). Also measured once: the private graph copy alone (rc25: the result copy
is measured inside the request), and the whole save request of each writer (sgpminer._read_save, RULES: the one private copy every save route
writes from), each with tracemalloc. Whole-process peak: VmHWM is read BEFORE every reset and at the end, and the largest
reading is kept (process_peak_bytes), beside getrusage's maximum resident size (process_maxrss_bytes).

Routes: R1 sgp_miner_api.save_result (memory-saving writer), R2 its exclusive save, R3 its save inside a held folder,
R4 sgp_miner_api.save_result with SGP_MINER_SERIALIZER=engine, R5 its exclusive save, R6 its save inside a held folder,
R7 sgpminer.save_result, R8 sgpminer.fca.save, L2 sgpminer.load_result(path, graphs) of the file R7 writes. The engine's
writer builds its whole document in memory, so above ENGINE_LIMIT extent elements only the memory-saving writer is run.

Usage: ram_peak_check.py K OCCURRENCES(0|1) OUT.json [ROUTE ...]"""
import gc, json, os, resource, sys, tempfile, time, tracemalloc

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(PKG, "engine", "prebuilt"), os.path.join(PKG, "lib")]
import sgpminer  # noqa: E402
import sgp_miner_api  # noqa: E402
import result_writer  # noqa: E402
from unittest import mock  # noqa: E402

ENGINE_LIMIT = 1000000
LAB = ["C", "N", "O", "S", "P", "F"]


def status(key):
    with open("/proc/self/status") as fh:
        for line in fh:
            if line.startswith(key + ":"):
                return int(line.split()[1]) * 1024
    raise KeyError(key)


def path_graph(i, k):
    return {"vertex_labels": LAB[:i], "edges": [[j, j + 1, "e"] for j in range(i - 1)],
            "vertex_sources": ["s%d_%d" % (k, j) for j in range(i)]}


def main():
    k, occurrences, out_path = int(sys.argv[1]), bool(int(sys.argv[2])), sys.argv[3]
    routes = sys.argv[4:] or ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "L2"]
    raw = sgpminer.RAW_LABEL_SCHEME
    cfg = dict(min_support=1, delta_threshold=1, max_pattern_number=1000, label_scheme=raw, occurrences=occurrences)
    graphs = [path_graph(2 + n % 5, n) for n in range(k)]
    t0 = time.time()
    result = sgpminer.mine(graphs, **cfg)
    out = {"K": k, "occurrences": occurrences, "patterns": len(result["patterns"]),
           "graph_patterns": len(result["graph_patterns"]),
           "extent_elements": sum(len(p["extent"]) for p in result["patterns"]),
           "occurrence_rows": sum(len(d.get("occurrences", ())) for d in result["graph_patterns"]),
           "mine_seconds": round(time.time() - t0, 2), "routes": {}}
    if out["extent_elements"] > ENGINE_LIMIT:
        routes = [r for r in routes if r in ("R1", "R2", "R3")]
    out["routes_measured"] = routes
    tmp = tempfile.mkdtemp(prefix="sgp_ram_")
    hwm = [0]

    def save(route, target):
        if route in ("R1", "R4"):
            with mock.patch.object(result_writer, "SELECTED", "streaming" if route == "R1" else "engine"):
                sgp_miner_api.save_result(result, graphs, target, **cfg)
        elif route in ("R2", "R3", "R5", "R6"):
            with mock.patch.object(result_writer, "SELECTED", "streaming" if route in ("R2", "R3") else "engine"):
                if route in ("R2", "R5"):
                    result_writer._write_result(sgpminer, result, graphs, target, dict(cfg), exclusive=True)
                else:
                    fd = os.open(os.path.dirname(target), os.O_RDONLY | os.O_DIRECTORY)
                    try:
                        result_writer._write_result(sgpminer, result, graphs, target, dict(cfg), exclusive=True, dir_fd=fd)
                    finally:
                        os.close(fd)
        elif route == "R7":
            sgpminer.save_result(result, graphs, target, **cfg)
        elif route == "R8":
            sgpminer.fca.save(graphs, result, target, **cfg)
        elif route == "L2":
            return sgpminer.load_result(loaded, graphs)
        else:
            raise ValueError(route)

    loaded = os.path.join(tmp, "L2_source.json.gz")
    if "L2" in routes:
        save("R7", loaded)
    for route in routes:
        rec = {}
        for n, traced in ((1, False), (2, True)):
            target = os.path.join(tmp, "%s_%d.json.gz" % (route, n))
            gc.collect()
            hwm[0] = max(hwm[0], status("VmHWM"))
            with open("/proc/self/clear_refs", "w") as fh:
                fh.write("5")
            rss0 = status("VmRSS")
            if traced:
                tracemalloc.start()
            t1 = time.time()
            back = save(route, target)
            seconds = round(time.time() - t1, 2)
            if traced:
                rec.update(tracemalloc_peak_bytes=tracemalloc.get_traced_memory()[1], traced_seconds=seconds)
                tracemalloc.stop()
            else:
                rec.update(phase_rss_peak_bytes=status("VmHWM") - rss0, rss_before_bytes=rss0, seconds=seconds)
            if route == "L2":
                rec["file_bytes"] = os.path.getsize(loaded)
                del back
            else:
                rec["file_bytes"] = os.path.getsize(target)
                os.unlink(target)
        out["routes"][route] = rec
    if "L2" in routes:
        os.unlink(loaded)
    import streaming_interchange  # noqa: E402
    for name, make in (("graph_copy_bytes", lambda: sgpminer._r.read_graphs(graphs)),       # rc25: RULES' graph copy
                       ("request_streaming_bytes", lambda: streaming_interchange._streaming_request(result, graphs, cfg)),
                       ("request_engine_bytes", lambda: sgpminer._read_save(sgpminer._R7, result, graphs, cfg))):
        if name.startswith("request_engine") and out["extent_elements"] > ENGINE_LIMIT:
            out[name] = None
            continue
        gc.collect()
        tracemalloc.start()
        copy = make()
        out[name] = tracemalloc.get_traced_memory()[0]
        tracemalloc.stop()
        del copy
    out["process_maxrss_bytes"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
    out["process_peak_bytes"] = max(hwm[0], status("VmHWM"), out["process_maxrss_bytes"])
    os.rmdir(tmp)
    with open(out_path, "w") as fh:
        json.dump(out, fh, indent=1, sort_keys=True)
    print(json.dumps(out, sort_keys=True))


if __name__ == "__main__":
    main()
