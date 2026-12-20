// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// _sgpminer — thin CPython binding over the public SGP-Miner C++ API (sgpminer/sgpminer.hpp).
// Written directly against the Python C API (no third-party binding tool available offline); it only converts
// Python data to the public API types and back. All mining runs in C++ with the GIL released.
#define PY_SSIZE_T_CLEAN
#include <Python.h>

#include <algorithm>
#include <string>
#include <string_view>
#include <vector>

#include "sgpminer/fca.hpp"
#include "sgpminer/sgpminer.hpp"

namespace {

PyObject* g_error = nullptr;
PyObject* g_tie_error = nullptr;
PyObject* g_resource_error = nullptr;

// Owning reference helper.
struct Ref {
    PyObject* p = nullptr;
    explicit Ref(PyObject* o = nullptr) : p(o) {}
    ~Ref() { Py_XDECREF(p); }
    Ref(const Ref&) = delete;
    Ref& operator=(const Ref&) = delete;
    Ref(Ref&& o) noexcept : p(o.p) { o.p = nullptr; }
    PyObject* release() { PyObject* o = p; p = nullptr; return o; }
    explicit operator bool() const { return p != nullptr; }
};

struct ConversionError {};  // a Python exception is already set

// Lifetime: a strong reference to a borrowed object, so that caller code run by a later lookup
// or conversion cannot free it while the binding still uses it.
Ref Hold(PyObject* o) { Py_XINCREF(o); return Ref(o); }

std::string ToString(PyObject* o, const char* what) {
    if (!PyUnicode_Check(o)) { PyErr_Format(PyExc_TypeError, "%s must be str", what); throw ConversionError{}; }
    Py_ssize_t n = 0;
    const char* s = PyUnicode_AsUTF8AndSize(o, &n);
    if (!s) throw ConversionError{};
    return std::string(s, static_cast<std::size_t>(n));
}

unsigned long long ToUInt(PyObject* o, const char* what) {
    if (!PyLong_Check(o)) { PyErr_Format(PyExc_TypeError, "%s must be int", what); throw ConversionError{}; }
    unsigned long long v = PyLong_AsUnsignedLongLong(o);
    if (PyErr_Occurred()) throw ConversionError{};
    return v;
}

long long ToInt(PyObject* o, const char* what) {
    if (!PyLong_Check(o)) { PyErr_Format(PyExc_TypeError, "%s must be int", what); throw ConversionError{}; }
    long long v = PyLong_AsLongLong(o);
    if (PyErr_Occurred()) throw ConversionError{};
    return v;
}

Ref Seq(PyObject* o, const char* what) {
    Ref held = Hold(o);  // kept alive while it is iterated
    Ref s(PySequence_Fast(o, what));
    if (!s) throw ConversionError{};
    return s;
}

Ref Item(PyObject* mapping, const char* key, bool required) {  // the value is returned as a strong reference
    Ref held = Hold(mapping);  // the lookup can run caller code
    if (!PyDict_Check(mapping)) { PyErr_SetString(PyExc_TypeError, "graph must be a dict"); throw ConversionError{}; }
    Ref v = Hold(PyDict_GetItemString(mapping, key));
    if (!v && required) { PyErr_Format(PyExc_KeyError, "graph dict needs key '%s'", key); throw ConversionError{}; }
    return v;
}

std::map<std::string, std::string> ToAttributes(PyObject* d, const char* what) {
    if (!PyDict_Check(d)) { PyErr_Format(PyExc_TypeError, "%s must be a dict of str -> str", what); throw ConversionError{}; }
    std::map<std::string, std::string> out;
    PyObject *k, *v; Py_ssize_t pos = 0;
    while (PyDict_Next(d, &pos, &k, &v)) out[ToString(k, "attribute name")] = ToString(v, "attribute value");
    return out;
}

void EdgeTriple(PyObject* e, PyObject** a, PyObject** b, PyObject** third) {
    Ref s = Seq(e, "edge must be a sequence (a, b, label)");
    if (PySequence_Fast_GET_SIZE(s.p) != 3) { PyErr_SetString(PyExc_ValueError, "edge must have 3 items (a, b, label)"); throw ConversionError{}; }
    PyObject** it = PySequence_Fast_ITEMS(s.p);
    *a = it[0]; *b = it[1]; *third = it[2];
    Py_INCREF(*a); Py_INCREF(*b); Py_INCREF(*third);
}

std::vector<std::string> ToStringList(PyObject* o, const char* what) {
    std::vector<std::string> out;
    Ref s = Seq(o, what);
    for (Py_ssize_t i = 0; i < PySequence_Fast_GET_SIZE(s.p); ++i) out.push_back(ToString(PySequence_Fast_GET_ITEM(s.p, i), what));
    return out;
}

sgpminer::LabeledGraph ToLabeledGraph(PyObject* g) {
    sgpminer::LabeledGraph out;
    Ref held = Hold(g);  // g may be a borrowed list item
    Ref vl = Seq(Item(g, "vertex_labels", true).p, "vertex_labels must be a sequence");
    for (Py_ssize_t i = 0; i < PySequence_Fast_GET_SIZE(vl.p); ++i)
        out.vertex_labels.push_back(ToString(PySequence_Fast_GET_ITEM(vl.p, i), "vertex label"));
    if (Ref vs = Item(g, "vertex_sources", false); vs) out.vertex_sources = ToStringList(vs.p, "vertex_sources");
    if (Ref oid = Item(g, "object_id", false); oid) out.object_id = ToString(oid.p, "object_id");
    Ref edges = Item(g, "edges", false);
    if (edges) {
        Ref es = Seq(edges.p, "edges must be a sequence");
        for (Py_ssize_t i = 0; i < PySequence_Fast_GET_SIZE(es.p); ++i) {
            PyObject *a, *b, *l;
            EdgeTriple(PySequence_Fast_GET_ITEM(es.p, i), &a, &b, &l);
            Ref ra(a), rb(b), rl(l);
            out.edges.push_back({static_cast<std::uint32_t>(ToUInt(a, "edge endpoint")), static_cast<std::uint32_t>(ToUInt(b, "edge endpoint")),
                                 ToString(l, "edge label")});
        }
    }
    return out;
}

sgpminer::AttributedGraph ToAttributedGraph(PyObject* g) {
    sgpminer::AttributedGraph out;
    Ref held = Hold(g);  // g may be a borrowed list item
    Ref va = Seq(Item(g, "vertex_attributes", true).p, "vertex_attributes must be a sequence");
    for (Py_ssize_t i = 0; i < PySequence_Fast_GET_SIZE(va.p); ++i)
        out.vertex_attributes.push_back(ToAttributes(PySequence_Fast_GET_ITEM(va.p, i), "vertex attributes"));
    if (Ref vs = Item(g, "vertex_sources", false); vs) out.vertex_sources = ToStringList(vs.p, "vertex_sources");
    if (Ref oid = Item(g, "object_id", false); oid) out.object_id = ToString(oid.p, "object_id");
    Ref edges = Item(g, "edges", false);
    if (edges) {
        Ref es = Seq(edges.p, "edges must be a sequence");
        for (Py_ssize_t i = 0; i < PySequence_Fast_GET_SIZE(es.p); ++i) {
            PyObject *a, *b, *attrs;
            EdgeTriple(PySequence_Fast_GET_ITEM(es.p, i), &a, &b, &attrs);
            Ref ra(a), rb(b), rt(attrs);
            out.edges.push_back({static_cast<std::uint32_t>(ToUInt(a, "edge endpoint")), static_cast<std::uint32_t>(ToUInt(b, "edge endpoint")),
                                 ToAttributes(attrs, "edge attributes")});
        }
    }
    return out;
}

sgpminer::LabelScheme ToScheme(PyObject* d) {
    if (!PyDict_Check(d)) { PyErr_SetString(PyExc_TypeError, "label_scheme must be a dict"); throw ConversionError{}; }
    sgpminer::LabelScheme s;
    Ref name = Hold(PyDict_GetItemString(d, "name"));  // each held at once; a later lookup or
    Ref va = Hold(PyDict_GetItemString(d, "vertex_attributes"));  // list conversion can run caller code
    Ref ea = Hold(PyDict_GetItemString(d, "edge_attributes"));
    if (!name || !va) { PyErr_SetString(PyExc_KeyError, "label_scheme needs 'name' and 'vertex_attributes'"); throw ConversionError{}; }
    s.name = ToString(name.p, "label_scheme name");
    s.vertex_attributes = ToStringList(va.p, "vertex_attributes");
    if (ea) s.edge_attributes = ToStringList(ea.p, "edge_attributes");
    return s;
}

// ---- Python output builders --------------------------------------------------------------
PyObject* UIntList(const std::vector<std::uint64_t>& v) {
    Ref l(PyList_New(static_cast<Py_ssize_t>(v.size())));
    if (!l) return nullptr;
    for (std::size_t i = 0; i < v.size(); ++i) {
        PyObject* x = PyLong_FromUnsignedLongLong(v[i]);
        if (!x) return nullptr;
        PyList_SET_ITEM(l.p, static_cast<Py_ssize_t>(i), x);
    }
    return l.release();
}

bool SetItem(PyObject* d, const char* k, PyObject* v) {  // steals v
    if (!v) return false;
    const int rc = PyDict_SetItemString(d, k, v);
    Py_DECREF(v);
    return rc == 0;
}

PyObject* GraphToPy(const std::vector<std::string>& labels, const std::vector<sgpminer::LabeledGraph::Edge>& edges, PyObject* d) {
    Ref vl(PyList_New(static_cast<Py_ssize_t>(labels.size())));
    if (!vl) return nullptr;
    for (std::size_t i = 0; i < labels.size(); ++i) {
        PyObject* s = PyUnicode_FromStringAndSize(labels[i].data(), static_cast<Py_ssize_t>(labels[i].size()));
        if (!s) return nullptr;
        PyList_SET_ITEM(vl.p, static_cast<Py_ssize_t>(i), s);
    }
    Ref el(PyList_New(static_cast<Py_ssize_t>(edges.size())));
    if (!el) return nullptr;
    for (std::size_t i = 0; i < edges.size(); ++i) {
        PyObject* t = Py_BuildValue("(IIs#)", edges[i].a, edges[i].b, edges[i].label.data(), static_cast<Py_ssize_t>(edges[i].label.size()));
        if (!t) return nullptr;
        PyList_SET_ITEM(el.p, static_cast<Py_ssize_t>(i), t);
    }
    if (!SetItem(d, "vertex_labels", vl.release()) || !SetItem(d, "edges", el.release())) return nullptr;
    return d;
}

PyObject* StrList(const std::vector<std::string>& v) {
    Ref l(PyList_New(static_cast<Py_ssize_t>(v.size())));
    if (!l) return nullptr;
    for (std::size_t i = 0; i < v.size(); ++i) {
        PyObject* x = PyUnicode_FromStringAndSize(v[i].data(), static_cast<Py_ssize_t>(v[i].size()));
        if (!x) return nullptr;
        PyList_SET_ITEM(l.p, static_cast<Py_ssize_t>(i), x);
    }
    return l.release();
}

PyObject* Text(const std::string& s) { return PyUnicode_FromStringAndSize(s.data(), static_cast<Py_ssize_t>(s.size())); }

// Are the objects the first input graphs (0, 1, 2, ...)?
bool IsPrefix(const std::vector<std::uint64_t>& universe) {
    for (std::uint64_t k = 0; k < universe.size(); ++k) if (universe[k] != k) return false;
    return true;
}

// The run's configuration, with the keys and value forms of a saved file's mining_parameters (ConfigToJson in
// interchange.cpp; tests/test_effective_config.py compares the two). It is only for reading: no other call uses it.
// The object selection is passed separately, so the configuration is not copied.
PyObject* ConfigToPy(const sgpminer::RunRecord& record, std::uint64_t objects, const std::vector<std::uint64_t>& universe) {
    const sgpminer::Config& c = record.config;
    Ref scheme(PyDict_New());
    if (!scheme || !SetItem(scheme.p, "name", Text(c.label_scheme.name)) ||
        !SetItem(scheme.p, "vertex_attributes", StrList(c.label_scheme.vertex_attributes)) ||
        !SetItem(scheme.p, "edge_attributes", StrList(c.label_scheme.edge_attributes)) ||
        !SetItem(scheme.p, "token", Text(record.label_scheme_token)) ||
        !SetItem(scheme.p, "definition", Text(record.label_scheme_definition))) return nullptr;
    const bool all = c.support_universe == sgpminer::SupportUniverse::kAllTransactions;
    const bool evict = c.tie_rule == sgpminer::TieRule::kEvictAllTied;
    Ref d(PyDict_New());
    if (!d || !SetItem(d.p, "objects", PyLong_FromUnsignedLongLong(objects)) || !SetItem(d.p, "object_universe", UIntList(universe)) ||
        !SetItem(d.p, "min_support", PyLong_FromUnsignedLongLong(c.min_support)) ||
        !SetItem(d.p, "delta_threshold", PyLong_FromUnsignedLongLong(c.delta_threshold)) ||
        !SetItem(d.p, "max_pattern_number", PyLong_FromUnsignedLongLong(c.max_pattern_number)) ||
        !SetItem(d.p, "adjust_threshold", PyBool_FromLong(c.adjust_threshold)) ||
        !SetItem(d.p, "max_graph_size", PyUnicode_FromFormat("%lld", static_cast<long long>(c.max_graph_size))) ||
        !SetItem(d.p, "include_single_vertex", PyBool_FromLong(c.include_single_vertex)) ||
        !SetItem(d.p, "support_universe", PyUnicode_FromString(all ? "all-transactions" : "scientific")) ||
        !SetItem(d.p, "tie_rule", PyUnicode_FromString(evict ? "evict-all-tied" : "fail-closed")) ||
        !SetItem(d.p, "backend", PyUnicode_FromString(sgpminer::Name(c.backend))) ||
        !SetItem(d.p, "measure", PyUnicode_FromString(sgpminer::Name(c.measure))) ||
        !SetItem(d.p, "collect_occurrences", PyBool_FromLong(c.collect_occurrences)) ||
        !SetItem(d.p, "object_id_scheme", Text(c.object_id_scheme)) || !SetItem(d.p, "label_scheme", scheme.release())) return nullptr;
    return d.release();
}

// `objects` and `universe` are the object selection to show in effective_config.
PyObject* ResultToPy(const sgpminer::Result& r, std::uint64_t objects, const std::vector<std::uint64_t>& universe) {
    Ref out(PyDict_New());
    if (!out) return nullptr;
    Ref pats(PyList_New(static_cast<Py_ssize_t>(r.patterns.size())));
    if (!pats) return nullptr;
    for (std::size_t i = 0; i < r.patterns.size(); ++i) {
        Ref d(PyDict_New());
        if (!d || !SetItem(d.p, "extent", UIntList(r.patterns[i].extent)) ||
            !SetItem(d.p, "support", PyLong_FromUnsignedLongLong(r.patterns[i].support)) ||
            !SetItem(d.p, "delta", PyLong_FromUnsignedLongLong(r.patterns[i].delta))) return nullptr;
        PyList_SET_ITEM(pats.p, static_cast<Py_ssize_t>(i), d.release());
    }
    Ref arcs(PyList_New(static_cast<Py_ssize_t>(r.arcs.size())));
    if (!arcs) return nullptr;
    for (std::size_t i = 0; i < r.arcs.size(); ++i) {
        PyObject* t = Py_BuildValue("(nn)", static_cast<Py_ssize_t>(r.arcs[i].general), static_cast<Py_ssize_t>(r.arcs[i].specific));
        if (!t) return nullptr;
        PyList_SET_ITEM(arcs.p, static_cast<Py_ssize_t>(i), t);
    }
    Ref gps(PyList_New(static_cast<Py_ssize_t>(r.graph_patterns.size())));
    if (!gps) return nullptr;
    for (std::size_t i = 0; i < r.graph_patterns.size(); ++i) {
        const auto& gp = r.graph_patterns[i];
        Ref d(PyDict_New());
        if (!d || !SetItem(d.p, "id", PyUnicode_FromString(gp.id.c_str())) ||
            !SetItem(d.p, "canonical", PyUnicode_FromStringAndSize(gp.canonical.data(), static_cast<Py_ssize_t>(gp.canonical.size()))) ||
            !GraphToPy(gp.vertex_labels, gp.edges, d.p) || !SetItem(d.p, "extent", UIntList(gp.extent))) return nullptr;
        Ref occ(PyList_New(static_cast<Py_ssize_t>(gp.occurrences.size())));
        if (!occ) return nullptr;
        for (std::size_t k = 0; k < gp.occurrences.size(); ++k) {
            const auto& o = gp.occurrences[k];
            Ref m(PyList_New(static_cast<Py_ssize_t>(o.host_vertex.size())));
            if (!m) return nullptr;
            for (std::size_t v = 0; v < o.host_vertex.size(); ++v) {
                PyObject* x = PyLong_FromUnsignedLong(o.host_vertex[v]);
                if (!x) return nullptr;
                PyList_SET_ITEM(m.p, static_cast<Py_ssize_t>(v), x);
            }
            PyObject* t = Py_BuildValue("(KN)", static_cast<unsigned long long>(o.graph), m.release());
            if (!t) return nullptr;
            PyList_SET_ITEM(occ.p, static_cast<Py_ssize_t>(k), t);
        }
        if (!SetItem(d.p, "occurrences", occ.release())) return nullptr;
        bool any_src = false; for (const auto& o : gp.occurrences) any_src = any_src || !o.host_source.empty();
        if (any_src) {
            Ref srcs(PyList_New(static_cast<Py_ssize_t>(gp.occurrences.size())));
            if (!srcs) return nullptr;
            for (std::size_t k = 0; k < gp.occurrences.size(); ++k) {
                Ref l(PyList_New(static_cast<Py_ssize_t>(gp.occurrences[k].host_source.size())));
                if (!l) return nullptr;
                for (std::size_t v = 0; v < gp.occurrences[k].host_source.size(); ++v) {
                    const auto& t = gp.occurrences[k].host_source[v];
                    PyObject* x = PyUnicode_FromStringAndSize(t.data(), static_cast<Py_ssize_t>(t.size()));
                    if (!x) return nullptr;
                    PyList_SET_ITEM(l.p, static_cast<Py_ssize_t>(v), x);
                }
                PyList_SET_ITEM(srcs.p, static_cast<Py_ssize_t>(k), l.release());
            }
            if (!SetItem(d.p, "occurrence_sources", srcs.release())) return nullptr;
        }
        PyList_SET_ITEM(gps.p, static_cast<Py_ssize_t>(i), d.release());
    }
    Ref rec(PyDict_New());
    if (!rec) return nullptr;
    const auto& rr = r.record;
    Ref diag(PyDict_New());
    if (!diag) return nullptr;
    for (const auto& [k, v] : rr.diagnostics) if (!SetItem(diag.p, k.c_str(), PyFloat_FromDouble(v))) return nullptr;
    Ref prov(PyDict_New());
    if (!prov) return nullptr;
    for (const auto& [k, v] : rr.provenance) if (!SetItem(prov.p, k.c_str(), PyUnicode_FromStringAndSize(v.data(), static_cast<Py_ssize_t>(v.size())))) return nullptr;
    if (!SetItem(rec.p, "engine_version", PyUnicode_FromString(rr.engine_version.c_str())) ||
        !SetItem(rec.p, "input_graphs", PyLong_FromUnsignedLongLong(rr.input_graphs)) ||
        !SetItem(rec.p, "objects", PyLong_FromUnsignedLongLong(rr.objects)) ||
        !SetItem(rec.p, "object_universe", UIntList(rr.object_universe)) ||
        !SetItem(rec.p, "final_threshold", PyLong_FromUnsignedLongLong(rr.final_threshold)) ||
        !SetItem(rec.p, "label_scheme_token", PyUnicode_FromString(rr.label_scheme_token.c_str())) ||
        !SetItem(rec.p, "label_scheme_definition", PyUnicode_FromString(rr.label_scheme_definition.c_str())) ||
        !SetItem(rec.p, "wall_seconds", PyFloat_FromDouble(rr.wall_seconds)) ||
        !SetItem(rec.p, "diagnostics", diag.release()) || !SetItem(rec.p, "provenance", prov.release()) ||
        !SetItem(rec.p, "effective_config", ConfigToPy(rr, objects, universe))) return nullptr;
    if (!SetItem(out.p, "patterns", pats.release()) || !SetItem(out.p, "arcs", arcs.release()) ||
        !SetItem(out.p, "graph_patterns", gps.release()) || !SetItem(out.p, "record", rec.release())) return nullptr;
    return out.release();
}

PyObject* RaiseFromCpp(const std::exception& e) {
    if (dynamic_cast<const sgpminer::TieUnresolvedError*>(&e)) PyErr_SetString(g_tie_error, e.what());
    else if (dynamic_cast<const sgpminer::ResourceError*>(&e)) PyErr_SetString(g_resource_error, e.what());
    else if (dynamic_cast<const sgpminer::Error*>(&e)) PyErr_SetString(g_error, e.what());
    else PyErr_SetString(PyExc_RuntimeError, e.what());
    return nullptr;
}

// An exception that would otherwise leave the binding becomes a Python exception with a fixed message.
// A Python error that is already set is kept. Only error handling: no engine call, result or lock handling changes.
PyObject* RaiseEscaped(const std::exception* e) noexcept {
    if (PyErr_Occurred()) return nullptr;
    PyObject* type = g_error;
    if (e && dynamic_cast<const sgpminer::TieUnresolvedError*>(e)) type = g_tie_error;
    else if (e && dynamic_cast<const sgpminer::ResourceError*>(e)) type = g_resource_error;
    PyErr_SetString(type, "internal error in the SGP-Miner binding");
    return nullptr;
}

// Releases the interpreter lock for one block and always takes it back, also while an exception unwinds.
struct ScopedNoGil {
    PyThreadState* save_;
    ScopedNoGil() : save_(PyEval_SaveThread()) {}
    ~ScopedNoGil() { PyEval_RestoreThread(save_); }
    ScopedNoGil(const ScopedNoGil&) = delete;
    ScopedNoGil& operator=(const ScopedNoGil&) = delete;
};
template <PyObject* (*F)(PyObject*, PyObject*)>
PyObject* Guarded(PyObject* self, PyObject* args) noexcept {
    try { return F(self, args); } catch (const std::exception& e) { return RaiseEscaped(&e); } catch (...) { return RaiseEscaped(nullptr); }
}
template <PyObject* (*F)(PyObject*, PyObject*, PyObject*)>
PyObject* GuardedKw(PyObject* self, PyObject* args, PyObject* kwargs) noexcept {
    try { return F(self, args, kwargs); } catch (const std::exception& e) { return RaiseEscaped(&e); } catch (...) { return RaiseEscaped(nullptr); }
}

// ---- module functions --------------------------------------------------------------------
PyObject* py_read_graph_file(PyObject*, PyObject* args) {
    const char* path = nullptr;
    if (!PyArg_ParseTuple(args, "s", &path)) return nullptr;
    std::vector<sgpminer::LabeledGraph> graphs;
    try { graphs = sgpminer::ReadGraphFile(path); } catch (const std::exception& e) { return RaiseFromCpp(e); }
    Ref l(PyList_New(static_cast<Py_ssize_t>(graphs.size())));
    if (!l) return nullptr;
    for (std::size_t i = 0; i < graphs.size(); ++i) {
        Ref d(PyDict_New());
        if (!d || !GraphToPy(graphs[i].vertex_labels, graphs[i].edges, d.p)) return nullptr;
        PyList_SET_ITEM(l.p, static_cast<Py_ssize_t>(i), d.release());
    }
    return l.release();
}

// The one parser of these two configuration values, used by every function that takes them. Each accepts the short API
// form and the form written in result files; any other value is an error. Only the exact text counts: a str subclass
// cannot change it. They are converters for "O&": a value is checked as soon as it is read, before any later argument is
// converted, and only the result is kept. If a setting is left out, its default stays. lib/streaming_interchange.py
// accepts the same set; keep the two in step (tests/test_spelling_parity.py). On failure the Python error is set.
bool RefuseSpelling(const char* setting, PyObject* value, const char* accepted) {
    Py_INCREF(value);
    Ref held(value);      // the value's own display code could otherwise release it
    const bool is_text = PyUnicode_Check(value);
    Ref plain(is_text ? PyUnicode_FromObject(value) : nullptr);      // an exact str: its repr cannot be overridden
    if (is_text && !plain) return false;
    PyObject* text = PyObject_Repr(is_text ? plain.p : value);
    if (!text) {
        if (is_text) return false;      // only a lack of memory stops a plain str: keep Python's own error
        PyErr_Clear();
        // The class's own name, as type.__name__ gives it: stored in a heap type (it may hold a dot); otherwise, what
        // follows the module name.
        PyTypeObject* type = Py_TYPE(value);
        if (PyType_HasFeature(type, Py_TPFLAGS_HEAPTYPE)) {
            Ref name(PyUnicode_FromObject(reinterpret_cast<PyHeapTypeObject*>(type)->ht_name));
            if (!name) return false;
            text = PyUnicode_FromFormat("<%U object>", name.p);
        } else {
            const std::string_view full = type->tp_name;
            text = PyUnicode_FromFormat("<%s object>", full.data() + (full.rfind('.') + 1));
        }
    }
    Ref shown(text);
    if (!shown) return false;
    PyErr_Format(is_text ? PyExc_ValueError : PyExc_TypeError, "%s: unknown value %U; accepted values: %s", setting, shown.p, accepted);
    return false;
}

// The text of a str, without copying it (Python owns it for as long as `value` lives). A lone surrogate has no UTF-8
// form and cannot be a spelling. false: not a spelling candidate, or a Python error is set.
bool SpellingText(PyObject* value, std::string_view& out) {
    if (!PyUnicode_Check(value)) return false;
    Py_ssize_t n = 0;
    const char* s = PyUnicode_AsUTF8AndSize(value, &n);
    if (s) { out = std::string_view(s, static_cast<std::size_t>(n)); return true; }
    if (PyErr_ExceptionMatches(PyExc_UnicodeError)) PyErr_Clear();
    return false;
}

int ParseSupportUniverse(PyObject* value, void* target) {
    auto& out = *static_cast<sgpminer::SupportUniverse*>(target);
    std::string_view s;
    if (SpellingText(value, s)) {
        if (s == "scientific") {
            out = sgpminer::SupportUniverse::kScientific;
            return 1;
        }
        if (s == "all" || s == "all-transactions" || s == "all_transactions") {
            out = sgpminer::SupportUniverse::kAllTransactions;
            return 1;
        }
    }
    if (PyErr_Occurred()) return 0;
    return RefuseSpelling("support_universe", value, "'scientific', 'all', 'all-transactions', 'all_transactions'");
}

int ParseTieRule(PyObject* value, void* target) {
    auto& out = *static_cast<sgpminer::TieRule*>(target);
    std::string_view s;
    if (SpellingText(value, s)) {
        if (s == "fail" || s == "fail-closed") {
            out = sgpminer::TieRule::kFailClosed;
            return 1;
        }
        if (s == "evict" || s == "evict-all" || s == "evict-all-tied") {
            out = sgpminer::TieRule::kEvictAllTied;
            return 1;
        }
    }
    if (PyErr_Occurred()) return 0;
    return RefuseSpelling("tie_rule", value, "'fail', 'fail-closed', 'evict', 'evict-all', 'evict-all-tied'");
}

PyObject* py_mine(PyObject*, PyObject* args, PyObject* kwargs) {
    static const char* kw[] = {"graphs", "objects", "min_support", "delta_threshold", "max_pattern_number", "adjust_threshold",
                               "max_graph_size", "include_single_vertex", "support_universe", "tie_rule", "label_scheme",
                               "occurrences", "provenance", "object_id_scheme", "object_universe", nullptr};
    PyObject* graphs = nullptr; PyObject* scheme = nullptr; PyObject* provenance = nullptr; int occurrences = 0;
    PyObject* obj_universe = nullptr;
    const char* id_scheme = "";
    unsigned long long objects = 0, min_support = 20, thld = 5, maxpat = 10000;
    int adjust = 1, single = 1;
    long long max_graph_size = -1;
    sgpminer::SupportUniverse universe = sgpminer::SupportUniverse::kScientific; sgpminer::TieRule tie = sgpminer::TieRule::kFailClosed;
    if (!PyArg_ParseTupleAndKeywords(args, kwargs, "O|$KKKKpLpO&O&OpOsO", const_cast<char**>(kw), &graphs, &objects, &min_support, &thld,
                                     &maxpat, &adjust, &max_graph_size, &single, ParseSupportUniverse, &universe, ParseTieRule, &tie, &scheme,
                                     &occurrences, &provenance, &id_scheme, &obj_universe)) return nullptr;
    sgpminer::Config cfg;
    cfg.objects = objects; cfg.min_support = min_support; cfg.delta_threshold = thld; cfg.max_pattern_number = maxpat;
    cfg.adjust_threshold = adjust != 0; cfg.max_graph_size = max_graph_size; cfg.include_single_vertex = single != 0;
    cfg.support_universe = universe; cfg.tie_rule = tie;
    std::vector<sgpminer::LabeledGraph> labelled;
    std::vector<sgpminer::AttributedGraph> attributed;
    try {
        if (scheme && scheme != Py_None) cfg.label_scheme = ToScheme(scheme);
        if (provenance && provenance != Py_None) cfg.provenance = ToAttributes(provenance, "provenance");
        cfg.collect_occurrences = occurrences != 0;
        cfg.object_id_scheme = id_scheme;
        if (obj_universe && obj_universe != Py_None) {   // explicit object universe (input-graph indices)
            Ref us = Seq(obj_universe, "object_universe must be a sequence of input-graph indices");
            for (Py_ssize_t k = 0; k < PySequence_Fast_GET_SIZE(us.p); ++k)
                cfg.object_universe.push_back(ToUInt(PySequence_Fast_GET_ITEM(us.p, k), "object_universe member"));
        }
        Ref gs = Seq(graphs, "graphs must be a sequence of dicts");
        for (Py_ssize_t i = 0; i < PySequence_Fast_GET_SIZE(gs.p); ++i) {
            Ref g = Hold(PySequence_Fast_GET_ITEM(gs.p, i));  // held while it is read
            if (PyDict_Check(g.p) && PyDict_GetItemString(g.p, "vertex_attributes")) attributed.push_back(ToAttributedGraph(g.p));
            else labelled.push_back(ToLabeledGraph(g.p));
        }
    } catch (const ConversionError&) { return nullptr; }
    if (!labelled.empty() && !attributed.empty()) { PyErr_SetString(PyExc_ValueError, "do not mix labelled and attributed graphs"); return nullptr; }
    sgpminer::Result result;
    bool failed = false; std::string what; bool tie_error = false; bool api_error = false;
    bool escaped = false;  // exception guard
    { ScopedNoGil nogil_;  // lock released for this block
    try {
        result = attributed.empty() ? sgpminer::Mine(labelled, cfg) : sgpminer::Mine(attributed, cfg);
    } catch (const sgpminer::TieUnresolvedError& e) { failed = true; tie_error = true; what = e.what(); }
    catch (const sgpminer::Error& e) { failed = true; api_error = true; what = e.what(); }
    catch (const std::exception& e) { failed = true; what = e.what(); }
    catch (...) { escaped = true; }  // exception guard
    }  // lock taken back
    if (escaped) return RaiseEscaped(nullptr);  // exception guard
    if (failed) {
        PyErr_SetString(tie_error ? g_tie_error : (api_error ? g_error : PyExc_RuntimeError), what.c_str());
        return nullptr;
    }
    // Show the selection as the engine's result writer saves it: a count if the objects are the first input graphs,
    // otherwise 0 and the list (the engine has sorted it).
    const sgpminer::RunRecord& record = result.record;
    static const std::vector<std::uint64_t> kNone;
    return IsPrefix(record.object_universe) ? ResultToPy(result, record.objects, kNone) : ResultToPy(result, 0, record.object_universe);
}

PyObject* py_pattern_id(PyObject*, PyObject* args, PyObject* kwargs) {
    static const char* kw[] = {"graph", "label_scheme_token", nullptr};
    PyObject* g = nullptr; const char* scheme = "raw";
    if (!PyArg_ParseTupleAndKeywords(args, kwargs, "O|s", const_cast<char**>(kw), &g, &scheme)) return nullptr;
    try { return PyUnicode_FromString(sgpminer::PatternId(ToLabeledGraph(g), scheme).c_str()); }
    catch (const ConversionError&) { return nullptr; }
    catch (const std::exception& e) { return RaiseFromCpp(e); }
}

PyObject* py_canonical_serialization(PyObject*, PyObject* args) {
    PyObject* g = nullptr;
    if (!PyArg_ParseTuple(args, "O", &g)) return nullptr;
    try { const std::string s = sgpminer::CanonicalSerialization(ToLabeledGraph(g)); return PyUnicode_FromStringAndSize(s.data(), static_cast<Py_ssize_t>(s.size())); }
    catch (const ConversionError&) { return nullptr; }
    catch (const std::exception& e) { return RaiseFromCpp(e); }
}

PyObject* py_label_scheme_token(PyObject*, PyObject* args) {
    PyObject* d = nullptr;
    if (!PyArg_ParseTuple(args, "O", &d)) return nullptr;
    try { const auto s = ToScheme(d); return Py_BuildValue("(ss)", s.token().c_str(), s.definition().c_str()); }
    catch (const ConversionError&) { return nullptr; }
    catch (const std::exception& e) { return RaiseFromCpp(e); }
}

PyObject* py_contains_pattern(PyObject*, PyObject* args) {
    PyObject *p = nullptr, *h = nullptr;
    if (!PyArg_ParseTuple(args, "OO", &p, &h)) return nullptr;
    try { return PyBool_FromLong(sgpminer::ContainsPattern(ToLabeledGraph(p), ToLabeledGraph(h))); }
    catch (const ConversionError&) { return nullptr; }
    catch (const std::exception& e) { return RaiseFromCpp(e); }
}

// a Result reconstructed from Python carries its configuration and object universe (single source of truth).
void FinishReconstructedRecord(sgpminer::Result& mined, const sgpminer::Config& cfg, PyObject* rec) {
    mined.record.config = cfg;
    mined.record.object_universe.clear();
    PyObject* ou = PyDict_GetItemString(rec, "object_universe");
    if (ou && PySequence_Check(ou)) {
        Ref s = Seq(ou, "object_universe must be a sequence");
        for (Py_ssize_t i = 0; i < PySequence_Fast_GET_SIZE(s.p); ++i) mined.record.object_universe.push_back(ToUInt(PySequence_Fast_GET_ITEM(s.p, i), "object universe index"));
    }
    if (mined.record.object_universe.empty()) {
        if (!cfg.object_universe.empty()) { mined.record.object_universe = cfg.object_universe; std::sort(mined.record.object_universe.begin(), mined.record.object_universe.end()); }
        else for (std::uint64_t i = 0; i < mined.record.objects; ++i) mined.record.object_universe.push_back(i);
    }
}

// compute_intents(graphs, result, **config): result is a dict returned by mine() with the same configuration.
PyObject* py_compute_intents(PyObject* self, PyObject* args, PyObject* kwargs) {
    PyObject* graphs = nullptr; PyObject* result = nullptr;
    if (!PyTuple_Check(args) || PyTuple_GET_SIZE(args) != 2) { PyErr_SetString(PyExc_TypeError, "compute_intents(graphs, result, **config)"); return nullptr; }
    graphs = PyTuple_GET_ITEM(args, 0); result = PyTuple_GET_ITEM(args, 1);
    sgpminer::Result mined;
    std::vector<sgpminer::LabeledGraph> labelled;
    sgpminer::Config cfg;
    try {
        if (!PyDict_Check(result)) { PyErr_SetString(PyExc_TypeError, "result must be the dict returned by mine()"); return nullptr; }
        Ref pats = Hold(PyDict_GetItemString(result, "patterns"));  // held while caller code may run
        Ref rec = Hold(PyDict_GetItemString(result, "record"));
        if (!pats || !rec) { PyErr_SetString(PyExc_KeyError, "result needs 'patterns' and 'record'"); return nullptr; }
        Ref ps = Seq(pats.p, "patterns must be a sequence");
        for (Py_ssize_t i = 0; i < PySequence_Fast_GET_SIZE(ps.p); ++i) {
            PyObject* pd = PySequence_Fast_GET_ITEM(ps.p, i);
            sgpminer::Pattern pt;
            Ref ex = Seq(Item(pd, "extent", true).p, "extent must be a sequence");
            for (Py_ssize_t k = 0; k < PySequence_Fast_GET_SIZE(ex.p); ++k) pt.extent.push_back(ToUInt(PySequence_Fast_GET_ITEM(ex.p, k), "extent member"));
            pt.support = pt.extent.size();
            mined.patterns.push_back(std::move(pt));
        }
        mined.record.objects = ToUInt(Item(rec.p, "objects", true).p, "record objects");
        // parse the configuration with the same keywords as mine(): reuse py_mine's parser by building a Config here
        static const char* kw[] = {"objects", "min_support", "delta_threshold", "max_pattern_number", "adjust_threshold", "max_graph_size",
                                   "include_single_vertex", "support_universe", "tie_rule", "label_scheme", "occurrences", "provenance",
                                   "object_id_scheme", nullptr};
        unsigned long long objects = 0, min_support = 20, thld = 5, maxpat = 10000; int adjust = 1, single = 1, occ = 0;
        long long mgs = -1; sgpminer::SupportUniverse universe = sgpminer::SupportUniverse::kScientific; sgpminer::TieRule tie = sgpminer::TieRule::kFailClosed; PyObject* scheme = nullptr; PyObject* prov = nullptr;
        const char* id_scheme_unused = "";
        Ref empty(PyTuple_New(0));
        if (!PyArg_ParseTupleAndKeywords(empty.p, kwargs, "|$KKKKpLpO&O&OpOs", const_cast<char**>(kw), &objects, &min_support, &thld, &maxpat,
                                         &adjust, &mgs, &single, ParseSupportUniverse, &universe, ParseTieRule, &tie, &scheme, &occ, &prov, &id_scheme_unused)) return nullptr;
        cfg.objects = objects; cfg.min_support = min_support; cfg.delta_threshold = thld; cfg.max_pattern_number = maxpat;
        cfg.adjust_threshold = adjust != 0; cfg.max_graph_size = mgs; cfg.include_single_vertex = single != 0;
        cfg.support_universe = universe; cfg.tie_rule = tie;
        if (scheme && scheme != Py_None) cfg.label_scheme = ToScheme(scheme);
        Ref gs = Seq(graphs, "graphs must be a sequence of dicts");
        for (Py_ssize_t i = 0; i < PySequence_Fast_GET_SIZE(gs.p); ++i) labelled.push_back(ToLabeledGraph(PySequence_Fast_GET_ITEM(gs.p, i)));
        FinishReconstructedRecord(mined, cfg, rec.p);  // the record read above, still held
    } catch (const ConversionError&) { return nullptr; }
    (void)self;
    sgpminer::IntentResult ir;
    bool failed = false; std::string what;
    bool escaped = false;  // exception guard
    { ScopedNoGil nogil_;  // lock released for this block
    try { ir = sgpminer::ComputeIntents(labelled, mined); } catch (const std::exception& e) { failed = true; what = e.what(); }
    catch (...) { escaped = true; }  // exception guard
    }  // lock taken back
    if (escaped) return RaiseEscaped(nullptr);  // exception guard
    if (failed) { PyErr_SetString(g_error, what.c_str()); return nullptr; }
    Ref out(PyDict_New()); Ref gps(PyList_New(static_cast<Py_ssize_t>(ir.graph_patterns.size())));
    if (!out || !gps) return nullptr;
    for (std::size_t i = 0; i < ir.graph_patterns.size(); ++i) {
        const auto& gp = ir.graph_patterns[i];
        Ref d(PyDict_New());
        if (!d || !SetItem(d.p, "id", PyUnicode_FromString(gp.id.c_str())) || !GraphToPy(gp.vertex_labels, gp.edges, d.p) ||
            !SetItem(d.p, "extent", UIntList(gp.extent))) return nullptr;
        PyList_SET_ITEM(gps.p, static_cast<Py_ssize_t>(i), d.release());
    }
    Ref ints(PyList_New(static_cast<Py_ssize_t>(ir.intents.size())));
    if (!ints) return nullptr;
    for (std::size_t i = 0; i < ir.intents.size(); ++i) {
        std::vector<std::uint64_t> v(ir.intents[i].begin(), ir.intents[i].end());
        PyObject* l = UIntList(v); if (!l) return nullptr;
        PyList_SET_ITEM(ints.p, static_cast<Py_ssize_t>(i), l);
    }
    if (!SetItem(out.p, "graph_patterns", gps.release()) || !SetItem(out.p, "intents", ints.release())) return nullptr;
    return out.release();
}

PyObject* py_find_occurrences(PyObject*, PyObject* args, PyObject* kwargs) {
    static const char* kw[] = {"pattern", "host", "limit", nullptr};
    PyObject *p = nullptr, *h = nullptr; Py_ssize_t limit = 0;
    if (!PyArg_ParseTupleAndKeywords(args, kwargs, "OO|n", const_cast<char**>(kw), &p, &h, &limit)) return nullptr;
    std::vector<sgpminer::Occurrence> occ;
    try { occ = sgpminer::FindOccurrences(ToLabeledGraph(p), ToLabeledGraph(h), static_cast<std::size_t>(limit < 0 ? 0 : limit)); }
    catch (const ConversionError&) { return nullptr; }
    catch (const std::exception& e) { return RaiseFromCpp(e); }
    Ref out(PyList_New(static_cast<Py_ssize_t>(occ.size())));
    if (!out) return nullptr;
    for (std::size_t i = 0; i < occ.size(); ++i) {
        std::vector<std::uint64_t> m(occ[i].host_vertex.begin(), occ[i].host_vertex.end());
        PyObject* ml = UIntList(m); if (!ml) return nullptr;
        PyObject* sl = occ[i].host_source.empty() ? (Py_INCREF(Py_None), Py_None) : StrList(occ[i].host_source);
        if (!sl) { Py_DECREF(ml); return nullptr; }
        PyObject* t = PyTuple_Pack(2, ml, sl); Py_DECREF(ml); Py_DECREF(sl);
        if (!t) return nullptr;
        PyList_SET_ITEM(out.p, static_cast<Py_ssize_t>(i), t);
    }
    return out.release();
}

PyObject* py_maximal_elements(PyObject*, PyObject* args) {
    PyObject* gs = nullptr;
    if (!PyArg_ParseTuple(args, "O", &gs)) return nullptr;
    std::vector<sgpminer::LabeledGraph> v;
    try { Ref s = Seq(gs, "patterns must be a sequence"); for (Py_ssize_t i = 0; i < PySequence_Fast_GET_SIZE(s.p); ++i) v.push_back(ToLabeledGraph(PySequence_Fast_GET_ITEM(s.p, i))); }
    catch (const ConversionError&) { return nullptr; }
    std::vector<std::size_t> idx;
    try { idx = sgpminer::MaximalElements(v); } catch (const std::exception& e) { return RaiseFromCpp(e); }
    std::vector<std::uint64_t> u(idx.begin(), idx.end());
    return UIntList(u);
}

// enumerate_frequent(graphs, expand: dict, output: dict, **config). Built-in expansion predicates only.
PyObject* py_enumerate_frequent(PyObject*, PyObject* args, PyObject* kwargs) {
    PyObject *graphs = nullptr, *ex = nullptr, *of = nullptr;
    if (!PyArg_ParseTuple(args, "OOO", &graphs, &ex, &of)) return nullptr;
    sgpminer::Config cfg; sgpminer::ExpansionPredicate expand; sgpminer::OutputFilter filter;
    std::vector<sgpminer::LabeledGraph> labelled;
    try {
        static const char* kw[] = {"objects", "min_support", "delta_threshold", "max_pattern_number", "adjust_threshold", "max_graph_size",
                                   "include_single_vertex", "support_universe", "tie_rule", "label_scheme", "occurrences", "provenance",
                                   "object_id_scheme", nullptr};
        unsigned long long objects = 0, min_support = 20, thld = 5, maxpat = 10000; int adjust = 1, single = 1, occ = 0;
        long long mgs = -1; sgpminer::SupportUniverse universe = sgpminer::SupportUniverse::kScientific; sgpminer::TieRule tie = sgpminer::TieRule::kFailClosed; PyObject* scheme = nullptr; PyObject* prov = nullptr;
        const char* id_scheme_unused = "";
        Ref empty(PyTuple_New(0));
        if (!PyArg_ParseTupleAndKeywords(empty.p, kwargs, "|$KKKKpLpO&O&OpOs", const_cast<char**>(kw), &objects, &min_support, &thld, &maxpat,
                                         &adjust, &mgs, &single, ParseSupportUniverse, &universe, ParseTieRule, &tie, &scheme, &occ, &prov, &id_scheme_unused)) return nullptr;
        cfg.objects = objects; cfg.min_support = min_support; cfg.delta_threshold = thld; cfg.max_pattern_number = maxpat;
        cfg.adjust_threshold = adjust != 0; cfg.max_graph_size = mgs; cfg.include_single_vertex = single != 0;
        cfg.support_universe = universe;   // the tie rule was checked too, but enumeration applies none
        if (scheme && scheme != Py_None) cfg.label_scheme = ToScheme(scheme);
        if (prov && prov != Py_None) cfg.provenance = ToAttributes(prov, "provenance");
        auto u64 = [](PyObject* d, const char* k) -> unsigned long long { PyObject* v = PyDict_GetItemString(d, k); return v ? ToUInt(v, k) : 0ULL; };
        if (!PyDict_Check(ex) || !PyDict_Check(of)) { PyErr_SetString(PyExc_TypeError, "expand and output must be dicts"); return nullptr; }
        expand.support_at_least = u64(ex, "support_at_least");
        expand.max_vertices = static_cast<std::uint32_t>(u64(ex, "max_vertices"));
        if (PyObject* t = PyDict_GetItemString(ex, "extent_contains_any")) {
            Ref ts = Seq(t, "extent_contains_any must be a sequence of extents");
            for (Py_ssize_t i = 0; i < PySequence_Fast_GET_SIZE(ts.p); ++i) {
                Ref e = Seq(PySequence_Fast_GET_ITEM(ts.p, i), "extent must be a sequence");
                std::vector<std::uint64_t> v;
                for (Py_ssize_t k = 0; k < PySequence_Fast_GET_SIZE(e.p); ++k) v.push_back(ToUInt(PySequence_Fast_GET_ITEM(e.p, k), "extent member"));
                std::sort(v.begin(), v.end());
                expand.extent_contains_any.push_back(v);
            }
        }
        filter.min_support = u64(of, "min_support"); filter.max_support = u64(of, "max_support");
        filter.min_vertices = static_cast<std::uint32_t>(u64(of, "min_vertices")); filter.max_vertices = static_cast<std::uint32_t>(u64(of, "max_vertices"));
        Ref gs = Seq(graphs, "graphs must be a sequence of dicts");
        for (Py_ssize_t i = 0; i < PySequence_Fast_GET_SIZE(gs.p); ++i) labelled.push_back(ToLabeledGraph(PySequence_Fast_GET_ITEM(gs.p, i)));
    } catch (const ConversionError&) { return nullptr; }
    sgpminer::EnumerationResult er; bool failed = false; std::string what;
    bool escaped = false;  // exception guard
    { ScopedNoGil nogil_;  // lock released for this block
    try { er = sgpminer::EnumerateFrequent(labelled, cfg, expand, filter); } catch (const std::exception& e) { failed = true; what = e.what(); }
    catch (...) { escaped = true; }  // exception guard
    }  // lock taken back
    if (escaped) return RaiseEscaped(nullptr);  // exception guard
    if (failed) { PyErr_SetString(g_error, what.c_str()); return nullptr; }
    Ref pats(PyList_New(static_cast<Py_ssize_t>(er.patterns.size())));
    if (!pats) return nullptr;
    for (std::size_t i = 0; i < er.patterns.size(); ++i) {
        const auto& gp = er.patterns[i];
        Ref d(PyDict_New());
        if (!d || !SetItem(d.p, "id", PyUnicode_FromString(gp.id.c_str())) || !GraphToPy(gp.vertex_labels, gp.edges, d.p) ||
            !SetItem(d.p, "extent", UIntList(gp.extent))) return nullptr;
        PyList_SET_ITEM(pats.p, static_cast<Py_ssize_t>(i), d.release());
    }
    Ref out(PyDict_New());
    if (!out || !SetItem(out.p, "patterns", pats.release()) || !SetItem(out.p, "enumerated", PyLong_FromUnsignedLongLong(er.enumerated)) ||
        !SetItem(out.p, "output", PyLong_FromUnsignedLongLong(er.output)) || !SetItem(out.p, "pruned", PyLong_FromUnsignedLongLong(er.pruned))) return nullptr;
    return out.release();
}

// The two settings, as the caller gave them.
struct Settings {
    sgpminer::SupportUniverse universe = sgpminer::SupportUniverse::kScientific;
    sgpminer::TieRule tie = sgpminer::TieRule::kFailClosed;
};
// Converter for "O&" in a second reading: the setting was already accepted, so this value is not used.
int AlreadyAccepted(PyObject*, void*) { return 1; }

// Shared keyword parser for FCA functions: the mining configuration keywords of mine(). With `accepted`, `settings` holds
// what an earlier reading of the same call accepted, and is used instead of the two values in kwargs.
bool ParseConfig(PyObject* kwargs, sgpminer::Config& cfg, Settings& settings, bool accepted = false) {
    static const char* kw[] = {"objects", "min_support", "delta_threshold", "max_pattern_number", "adjust_threshold", "max_graph_size",
                               "include_single_vertex", "support_universe", "tie_rule", "label_scheme", "occurrences",
                               "provenance", "object_id_scheme", "object_universe", nullptr};
    unsigned long long objects = 0, min_support = 20, thld = 5, maxpat = 10000; int adjust = 1, single = 1, occ = 0;
    long long mgs = -1; PyObject* scheme = nullptr; PyObject* prov = nullptr;
    const char* id_scheme = ""; PyObject* obj_universe = nullptr;
    Ref empty(PyTuple_New(0));
    if (!PyArg_ParseTupleAndKeywords(empty.p, kwargs, "|$KKKKpLpO&O&OpOsO", const_cast<char**>(kw), &objects, &min_support, &thld, &maxpat,
                                     &adjust, &mgs, &single, accepted ? AlreadyAccepted : ParseSupportUniverse, &settings.universe,
                                     accepted ? AlreadyAccepted : ParseTieRule, &settings.tie, &scheme, &occ, &prov, &id_scheme,
                                     &obj_universe)) return false;
    cfg.objects = objects; cfg.min_support = min_support; cfg.delta_threshold = thld; cfg.max_pattern_number = maxpat;
    cfg.adjust_threshold = adjust != 0; cfg.max_graph_size = mgs; cfg.include_single_vertex = single != 0;
    cfg.support_universe = settings.universe; cfg.tie_rule = settings.tie;
    cfg.collect_occurrences = occ != 0;
    if (scheme && scheme != Py_None) cfg.label_scheme = ToScheme(scheme);
    if (prov && prov != Py_None) cfg.provenance = ToAttributes(prov, "provenance");
    cfg.object_id_scheme = id_scheme;
    if (obj_universe && obj_universe != Py_None) {   // explicit object universe (input-graph indices)
        try {
            Ref us = Seq(obj_universe, "object_universe must be a sequence of input indices");
            for (Py_ssize_t k = 0; k < PySequence_Fast_GET_SIZE(us.p); ++k)
                cfg.object_universe.push_back(ToUInt(PySequence_Fast_GET_ITEM(us.p, k), "object_universe member"));
        } catch (const ConversionError&) { return false; }
        cfg.objects = 0;
    }
    return true;
}

std::vector<sgpminer::LabeledGraph> ToGraphs(PyObject* graphs) {
    std::vector<sgpminer::LabeledGraph> v;
    Ref gs = Seq(graphs, "graphs must be a sequence of dicts");
    for (Py_ssize_t i = 0; i < PySequence_Fast_GET_SIZE(gs.p); ++i) v.push_back(ToLabeledGraph(PySequence_Fast_GET_ITEM(gs.p, i)));
    return v;
}
std::vector<sgpminer::GraphPattern> ToPatterns(PyObject* pats) {
    std::vector<sgpminer::GraphPattern> v;
    Ref ps = Seq(pats, "patterns must be a sequence of pattern dicts");
    for (Py_ssize_t i = 0; i < PySequence_Fast_GET_SIZE(ps.p); ++i) {
        Ref d = Hold(PySequence_Fast_GET_ITEM(ps.p, i));  // held while it is read
        const sgpminer::LabeledGraph g = ToLabeledGraph(d.p);
        sgpminer::GraphPattern gp; gp.vertex_labels = g.vertex_labels; gp.edges = g.edges;
        gp.id = ToString(Item(d.p, "id", true).p, "id");
        Ref ex = Seq(Item(d.p, "extent", true).p, "extent must be a sequence");
        for (Py_ssize_t k = 0; k < PySequence_Fast_GET_SIZE(ex.p); ++k) gp.extent.push_back(ToUInt(PySequence_Fast_GET_ITEM(ex.p, k), "extent member"));
        v.push_back(std::move(gp));
    }
    return v;
}
PyObject* PairList(const std::vector<std::pair<std::size_t, std::size_t>>& v) {
    Ref l(PyList_New(static_cast<Py_ssize_t>(v.size())));
    if (!l) return nullptr;
    for (std::size_t i = 0; i < v.size(); ++i) {
        PyObject* t = Py_BuildValue("(nn)", static_cast<Py_ssize_t>(v[i].first), static_cast<Py_ssize_t>(v[i].second));
        if (!t) return nullptr;
        PyList_SET_ITEM(l.p, static_cast<Py_ssize_t>(i), t);
    }
    return l.release();
}
PyObject* IndexList(const std::vector<std::size_t>& v) { std::vector<std::uint64_t> u(v.begin(), v.end()); return UIntList(u); }

// fca_build(graphs, result, intents, **config) -> dict with concepts, identities, sgp_arcs, stable_poset_covers, patterns, json
PyObject* ConceptSetToPy(const sgpminer::fca::ConceptSet& s, const std::vector<std::pair<std::size_t, std::size_t>>& covers,
                         const std::string& json) {
    Ref pats(PyList_New(static_cast<Py_ssize_t>(s.patterns.size())));
    if (!pats) return nullptr;
    for (std::size_t i = 0; i < s.patterns.size(); ++i) {
        Ref d(PyDict_New());
        if (!d || !SetItem(d.p, "id", PyUnicode_FromString(s.patterns[i].id.c_str())) || !GraphToPy(s.patterns[i].vertex_labels, s.patterns[i].edges, d.p) ||
            !SetItem(d.p, "extent", UIntList(s.patterns[i].extent))) return nullptr;
        PyList_SET_ITEM(pats.p, static_cast<Py_ssize_t>(i), d.release());
    }
    Ref cons(PyList_New(static_cast<Py_ssize_t>(s.concepts.size())));
    if (!cons) return nullptr;
    for (std::size_t i = 0; i < s.concepts.size(); ++i) {
        const auto& c = s.concepts[i]; Ref d(PyDict_New());
        if (!d || !SetItem(d.p, "extent", UIntList(c.extent)) || !SetItem(d.p, "support", PyLong_FromUnsignedLongLong(c.support)) ||
            !SetItem(d.p, "delta", PyLong_FromUnsignedLongLong(c.delta)) || !SetItem(d.p, "extent_id", PyUnicode_FromString(c.extent_id.c_str())) ||
            !SetItem(d.p, "description_id", PyUnicode_FromString(c.description_id.c_str())) ||
            !SetItem(d.p, "instance_id", PyUnicode_FromString(c.instance_id.c_str())) ||
            !SetItem(d.p, "intent", IndexList(c.intent)) || !SetItem(d.p, "description", IndexList(c.description))) return nullptr;
        PyList_SET_ITEM(cons.p, static_cast<Py_ssize_t>(i), d.release());
    }
    Ref out(PyDict_New());
    if (!out || !SetItem(out.p, "concepts", cons.release()) || !SetItem(out.p, "patterns", pats.release()) ||
        !SetItem(out.p, "sgp_arcs", PairList(s.sgp_arcs)) || !SetItem(out.p, "stable_poset_covers", PairList(covers)) ||
        !SetItem(out.p, "object_ids", StrList(s.object_ids)) || !SetItem(out.p, "object_id_method", PyUnicode_FromString(s.object_id_method.c_str())) ||
        !SetItem(out.p, "object_universe_id", PyUnicode_FromString(s.object_universe_id.c_str())) ||
        !SetItem(out.p, "universe_declaration", PyUnicode_FromString(s.universe.Text().c_str())) ||
        !SetItem(out.p, "has_intents", PyBool_FromLong(s.has_intents)) ||
        !SetItem(out.p, "json", PyUnicode_FromStringAndSize(json.data(), static_cast<Py_ssize_t>(json.size())))) return nullptr;
    return out.release();
}

// Rebuilds a complete C++ Result (patterns, arcs, graph patterns, record and configuration) from the dict mine() returned.
bool ToRunFromPy(PyObject* result, const std::vector<sgpminer::LabeledGraph>& g, const sgpminer::Config& cfg,
                 sgpminer::Result& run) {
    try {
        sgpminer::Config local = cfg;
        (void)local;
        if (!PyDict_Check(result)) { PyErr_SetString(PyExc_TypeError, "result must be the dict returned by mine()"); return false; }
        Ref ps = Seq(Item(result, "patterns", true).p, "patterns");
        for (Py_ssize_t i = 0; i < PySequence_Fast_GET_SIZE(ps.p); ++i) {
            Ref d = Hold(PySequence_Fast_GET_ITEM(ps.p, i)); sgpminer::Pattern p;  // held while it is read
            Ref ex = Seq(Item(d.p, "extent", true).p, "extent");
            for (Py_ssize_t k = 0; k < PySequence_Fast_GET_SIZE(ex.p); ++k) p.extent.push_back(ToUInt(PySequence_Fast_GET_ITEM(ex.p, k), "extent member"));
            p.support = p.extent.size(); p.delta = ToUInt(Item(d.p, "delta", true).p, "delta");
            run.patterns.push_back(std::move(p));
        }
        Ref as = Seq(Item(result, "arcs", true).p, "arcs");
        for (Py_ssize_t i = 0; i < PySequence_Fast_GET_SIZE(as.p); ++i) {
            Ref t = Seq(PySequence_Fast_GET_ITEM(as.p, i), "arc");
            if (PySequence_Fast_GET_SIZE(t.p) < 2) { PyErr_SetString(PyExc_ValueError, "arc must have 2 items (general, specific)"); throw ConversionError{}; }  // fewer than 2 items is refused
            run.arcs.push_back({static_cast<std::size_t>(ToUInt(PySequence_Fast_GET_ITEM(t.p, 0), "arc")), static_cast<std::size_t>(ToUInt(PySequence_Fast_GET_ITEM(t.p, 1), "arc"))});
        }
        Ref rec = Item(result, "record", true);  // held while it is read
        run.record.objects = ToUInt(Item(rec.p, "objects", true).p, "objects");
        run.record.final_threshold = ToUInt(Item(rec.p, "final_threshold", true).p, "final_threshold");
        run.record.engine_version = ToString(Item(rec.p, "engine_version", true).p, "engine_version");
        if (Ref pv = Item(rec.p, "provenance", false); pv) run.record.provenance = ToAttributes(pv.p, "provenance");
        FinishReconstructedRecord(run, cfg, rec.p);
    } catch (const ConversionError&) { return false; }
    return true;
}

// fca.build for a configuration that has already been read and checked.
PyObject* BuildConcepts(PyObject* graphs, PyObject* result, int intents, const sgpminer::Config& cfg) {
    sgpminer::Result run; std::vector<sgpminer::LabeledGraph> g;
    try {
        g = ToGraphs(graphs);
        if (!ToRunFromPy(result, g, cfg, run)) return nullptr;
    } catch (const ConversionError&) { return nullptr; }
    sgpminer::fca::ConceptSet s; std::vector<std::pair<std::size_t, std::size_t>> covers; std::string json; bool failed = false; std::string what;
    const sgpminer::ResourceError* dummy = nullptr; (void)dummy; bool resource = false;
    bool escaped = false;  // exception guard
    { ScopedNoGil nogil_;  // lock released for this block
    try {
        s = sgpminer::fca::FromRun(g, run);
        if (intents) sgpminer::fca::AddCompleteIntents(s, g);
        covers = sgpminer::fca::StablePosetCovers(s);
        json = sgpminer::fca::ToJson(s);
    } catch (const sgpminer::ResourceError& e) { failed = true; resource = true; what = e.what(); }
    catch (const std::exception& e) { failed = true; what = e.what(); }
    catch (...) { escaped = true; }  // exception guard
    }  // lock taken back
    if (escaped) return RaiseEscaped(nullptr);  // exception guard
    if (failed) { PyErr_SetString(resource ? g_resource_error : g_error, what.c_str()); return nullptr; }
    return ConceptSetToPy(s, covers, json);
}

PyObject* py_fca_build(PyObject*, PyObject* args, PyObject* kwargs) {
    PyObject *graphs = nullptr, *result = nullptr; int intents = 1;
    if (!PyArg_ParseTuple(args, "OOp", &graphs, &result, &intents)) return nullptr;
    sgpminer::Config cfg;
    try {
        Settings settings;
        if (!ParseConfig(kwargs, cfg, settings)) return nullptr;
    } catch (const ConversionError&) { return nullptr; }
    return BuildConcepts(graphs, result, intents, cfg);
}

// fca_concept_incidence(descriptions, graphs): descriptions = list (per concept) of lists of pattern graph dicts.
PyObject* py_fca_concept_incidence(PyObject*, PyObject* args) {
    PyObject *descs = nullptr, *graphs = nullptr;
    if (!PyArg_ParseTuple(args, "OO", &descs, &graphs)) return nullptr;
    std::vector<std::vector<sgpminer::LabeledGraph>> D; std::vector<sgpminer::LabeledGraph> g;
    try {
        Ref ds = Seq(descs, "descriptions must be a sequence");
        for (Py_ssize_t i = 0; i < PySequence_Fast_GET_SIZE(ds.p); ++i) D.push_back(ToGraphs(PySequence_Fast_GET_ITEM(ds.p, i)));
        g = ToGraphs(graphs);
    } catch (const ConversionError&) { return nullptr; }
    std::vector<std::vector<std::uint64_t>> X(g.size(), std::vector<std::uint64_t>(D.size(), 0));
    bool escaped = false;  // exception guard
    { ScopedNoGil nogil_;  // lock released for this block
    try {  // exception guard
    for (std::size_t h = 0; h < g.size(); ++h)
        for (std::size_t c = 0; c < D.size(); ++c) {
            bool all = true; for (const auto& m : D[c]) if (!sgpminer::ContainsPattern(m, g[h])) { all = false; break; }
            X[h][c] = all ? 1 : 0;
        }
    } catch (...) { escaped = true; }  // exception guard
    }  // lock taken back
    if (escaped) return RaiseEscaped(nullptr);  // exception guard
    Ref out(PyList_New(static_cast<Py_ssize_t>(X.size())));
    if (!out) return nullptr;
    for (std::size_t h = 0; h < X.size(); ++h) { PyObject* row = UIntList(X[h]); if (!row) return nullptr; PyList_SET_ITEM(out.p, static_cast<Py_ssize_t>(h), row); }
    return out.release();
}

PyObject* py_fca_equivalence_classes(PyObject*, PyObject* args) {
    PyObject* pats = nullptr;
    if (!PyArg_ParseTuple(args, "O", &pats)) return nullptr;
    std::vector<sgpminer::GraphPattern> pop;
    try { pop = ToPatterns(pats); } catch (const ConversionError&) { return nullptr; }
    std::vector<sgpminer::fca::EquivalenceClass> cls;
    try { cls = sgpminer::fca::EquivalenceClasses(pop); } catch (const std::exception& e) { return RaiseFromCpp(e); }
    Ref out(PyList_New(static_cast<Py_ssize_t>(cls.size())));
    if (!out) return nullptr;
    for (std::size_t i = 0; i < cls.size(); ++i) {
        Ref d(PyDict_New());
        if (!d || !SetItem(d.p, "extent", UIntList(cls[i].extent)) || !SetItem(d.p, "members", IndexList(cls[i].members)) ||
            !SetItem(d.p, "support_closed", IndexList(cls[i].support_closed))) return nullptr;
        PyList_SET_ITEM(out.p, static_cast<Py_ssize_t>(i), d.release());
    }
    return out.release();
}

PyObject* py_fca_full_lattice(PyObject*, PyObject* args) {
    PyObject* pats = nullptr; unsigned long long objects = 0; Py_ssize_t limit = 0;
    if (!PyArg_ParseTuple(args, "OKn", &pats, &objects, &limit)) return nullptr;
    std::vector<sgpminer::GraphPattern> pop;
    try { pop = ToPatterns(pats); } catch (const ConversionError&) { return nullptr; }
    const sgpminer::fca::Lattice L = sgpminer::fca::FullLattice(pop, objects, static_cast<std::size_t>(limit < 0 ? 0 : limit));
    Ref ex(PyList_New(static_cast<Py_ssize_t>(L.extents.size())));
    if (!ex) return nullptr;
    for (std::size_t i = 0; i < L.extents.size(); ++i) { PyObject* e = UIntList(L.extents[i]); if (!e) return nullptr; PyList_SET_ITEM(ex.p, static_cast<Py_ssize_t>(i), e); }
    Ref out(PyDict_New());
    if (!out || !SetItem(out.p, "extents", ex.release()) || !SetItem(out.p, "lattice_covers", PairList(L.lattice_covers)) ||
        !SetItem(out.p, "complete", PyBool_FromLong(L.complete))) return nullptr;
    return out.release();
}

// ---- interchange -------------------------------------------------------------------------------
// save_result(result, graphs, path, **config): rebuilds the C++ result (with its configuration) and saves it.
PyObject* py_save_result(PyObject*, PyObject* args, PyObject* kwargs) {
    PyObject *result = nullptr, *graphs = nullptr; const char* path = nullptr;
    if (!PyArg_ParseTuple(args, "OOs", &result, &graphs, &path)) return nullptr;
    sgpminer::Config cfg; sgpminer::Result run; std::vector<sgpminer::LabeledGraph> g;
    try {
        Settings settings;
        if (!ParseConfig(kwargs, cfg, settings)) return nullptr;
        g = ToGraphs(graphs);
        if (!PyDict_Check(result)) { PyErr_SetString(PyExc_TypeError, "result must be the dict returned by mine()"); return nullptr; }
        Ref ps = Seq(Item(result, "patterns", true).p, "patterns");
        for (Py_ssize_t i = 0; i < PySequence_Fast_GET_SIZE(ps.p); ++i) {
            Ref d = Hold(PySequence_Fast_GET_ITEM(ps.p, i)); sgpminer::Pattern p;  // held while it is read
            Ref ex = Seq(Item(d.p, "extent", true).p, "extent");
            for (Py_ssize_t k = 0; k < PySequence_Fast_GET_SIZE(ex.p); ++k) p.extent.push_back(ToUInt(PySequence_Fast_GET_ITEM(ex.p, k), "extent member"));
            p.support = p.extent.size(); p.delta = ToUInt(Item(d.p, "delta", true).p, "delta");
            run.patterns.push_back(std::move(p));
        }
        Ref as = Seq(Item(result, "arcs", true).p, "arcs");
        for (Py_ssize_t i = 0; i < PySequence_Fast_GET_SIZE(as.p); ++i) {
            Ref t = Seq(PySequence_Fast_GET_ITEM(as.p, i), "arc");
            if (PySequence_Fast_GET_SIZE(t.p) < 2) { PyErr_SetString(PyExc_ValueError, "arc must have 2 items (general, specific)"); throw ConversionError{}; }  // fewer than 2 items is refused
            run.arcs.push_back({static_cast<std::size_t>(ToUInt(PySequence_Fast_GET_ITEM(t.p, 0), "arc")),
                                static_cast<std::size_t>(ToUInt(PySequence_Fast_GET_ITEM(t.p, 1), "arc"))});
        }
        Ref gps = Seq(Item(result, "graph_patterns", true).p, "graph_patterns");
        for (Py_ssize_t i = 0; i < PySequence_Fast_GET_SIZE(gps.p); ++i) {
            Ref d = Hold(PySequence_Fast_GET_ITEM(gps.p, i));  // held while it is read
            sgpminer::GraphPattern gp;
            gp.id = ToString(Item(d.p, "id", true).p, "id");
            sgpminer::LabeledGraph lg = ToLabeledGraph(d.p);
            gp.vertex_labels = lg.vertex_labels; gp.edges = lg.edges;
            gp.canonical = sgpminer::CanonicalSerialization(lg);
            Ref ex = Seq(Item(d.p, "extent", true).p, "extent");
            for (Py_ssize_t k = 0; k < PySequence_Fast_GET_SIZE(ex.p); ++k) gp.extent.push_back(ToUInt(PySequence_Fast_GET_ITEM(ex.p, k), "extent member"));
            if (Ref occ = Item(d.p, "occurrences", false); occ) {
                Ref os = Seq(occ.p, "occurrences");
                for (Py_ssize_t k = 0; k < PySequence_Fast_GET_SIZE(os.p); ++k) {
                    Ref one = Seq(PySequence_Fast_GET_ITEM(os.p, k), "occurrence");
                    if (PySequence_Fast_GET_SIZE(one.p) < 2) { PyErr_SetString(PyExc_ValueError, "occurrence must have 2 items (graph, mapping)"); throw ConversionError{}; }  // fewer than 2 items is refused
                    sgpminer::Occurrence o;
                    o.graph = ToUInt(PySequence_Fast_GET_ITEM(one.p, 0), "occurrence graph");
                    Ref mp = Seq(PySequence_Fast_GET_ITEM(one.p, 1), "occurrence mapping");
                    for (Py_ssize_t v = 0; v < PySequence_Fast_GET_SIZE(mp.p); ++v)
                        o.host_vertex.push_back(static_cast<std::uint32_t>(ToUInt(PySequence_Fast_GET_ITEM(mp.p, v), "host vertex")));
                    if (o.graph >= g.size()) { PyErr_SetString(PyExc_ValueError, "an occurrence names a graph that was not given"); throw ConversionError{}; }  // an index outside the given graphs is refused
                    for (std::uint32_t hv : o.host_vertex)   // every host vertex must be a vertex of its graph
                        if (hv >= g[o.graph].vertex_labels.size()) { PyErr_SetString(PyExc_ValueError, "an occurrence maps to a vertex that is not in its graph"); throw ConversionError{}; }
                    if (!g[o.graph].vertex_sources.empty())
                        for (std::uint32_t hv : o.host_vertex) {
                            if (hv >= g[o.graph].vertex_sources.size()) { PyErr_SetString(PyExc_ValueError, "an occurrence maps to a vertex that is not in its graph"); throw ConversionError{}; }  // an index outside the given graphs is refused
                            o.host_source.push_back(g[o.graph].vertex_sources[hv]);
                        }
                    gp.occurrences.push_back(std::move(o));
                }
            }
            run.graph_patterns.push_back(std::move(gp));
        }
        Ref rec = Item(result, "record", true);  // held while it is read
        run.record.objects = ToUInt(Item(rec.p, "objects", true).p, "objects");
        run.record.final_threshold = ToUInt(Item(rec.p, "final_threshold", true).p, "final_threshold");
        run.record.engine_version = ToString(Item(rec.p, "engine_version", true).p, "engine_version");
        run.record.input_graphs = g.size();
        if (Ref pv = Item(rec.p, "provenance", false); pv) run.record.provenance = ToAttributes(pv.p, "provenance");
        if (Ref ws = Item(rec.p, "wall_seconds", false); ws) {
            run.record.wall_seconds = PyFloat_AsDouble(ws.p);
            if (run.record.wall_seconds == -1.0 && PyErr_Occurred()) throw ConversionError{};   // refused before any file is written
        }
        if (Ref dg = Item(rec.p, "diagnostics", false); dg) {       // measurement only; carried so a re-save writes the same bytes
            if (!PyDict_Check(dg.p)) { PyErr_SetString(PyExc_TypeError, "diagnostics must be a dict"); throw ConversionError{}; }
            PyObject *k, *v; Py_ssize_t pos = 0;
            while (PyDict_Next(dg.p, &pos, &k, &v)) {
                Ref hk = Hold(k), hv = Hold(v);  // both held: the value's conversion can run caller code
                const double x = PyFloat_AsDouble(v);  // the value first, then the name, as before
                if (x == -1.0 && PyErr_Occurred()) throw ConversionError{};   // refused before any file is written
                run.record.diagnostics[ToString(k, "diagnostic name")] = x;
            }
        }
        if (Ref ou = Item(rec.p, "object_universe", false); ou) {
            Ref us = Seq(ou.p, "object_universe");
            for (Py_ssize_t k = 0; k < PySequence_Fast_GET_SIZE(us.p); ++k)
                run.record.object_universe.push_back(ToUInt(PySequence_Fast_GET_ITEM(us.p, k), "object_universe member"));
        } else {
            for (std::uint64_t k = 0; k < run.record.objects; ++k) run.record.object_universe.push_back(k);
        }
        run.record.config = cfg;
        run.record.config.object_universe.clear(); run.record.config.objects = 0;
        if (IsPrefix(run.record.object_universe)) run.record.config.objects = run.record.objects;
        else run.record.config.object_universe = run.record.object_universe;
        run.record.label_scheme_token = run.record.config.label_scheme.token();
        run.record.label_scheme_definition = run.record.config.label_scheme.definition();
    } catch (const ConversionError&) { return nullptr; }
    try { sgpminer::SaveResult(run, g, path); } catch (const std::exception& e) { return RaiseFromCpp(e); }
    Py_RETURN_NONE;
}

// load_result(path[, graphs]) -> the same dict shape as mine(), plus object_stable_ids and object_id_method.
PyObject* py_load_result(PyObject*, PyObject* args) {
    const char* path = nullptr; PyObject* graphs = nullptr;
    if (!PyArg_ParseTuple(args, "s|O", &path, &graphs)) return nullptr;
    sgpminer::LoadedResult loaded;
    try {
        loaded = sgpminer::LoadResult(path);
        if (graphs && graphs != Py_None) sgpminer::VerifyAgainstGraphs(loaded, ToGraphs(graphs));
    } catch (const ConversionError&) { return nullptr; }
    catch (const std::exception& e) { return RaiseFromCpp(e); }
    // a loaded result shows the selection stored in its file, unchanged
    const sgpminer::Config& stored = loaded.result.record.config;
    Ref out(ResultToPy(loaded.result, stored.objects, stored.object_universe));
    if (!out) return nullptr;
    if (!SetItem(out.p, "object_id_method", PyUnicode_FromString(loaded.object_id_method.c_str()))) return nullptr;
    Ref ids(PyList_New(static_cast<Py_ssize_t>(loaded.object_stable_ids.size())));
    if (!ids) return nullptr;
    for (std::size_t i = 0; i < loaded.object_stable_ids.size(); ++i) {
        PyObject* x = PyUnicode_FromString(loaded.object_stable_ids[i].c_str());
        if (!x) return nullptr;
        PyList_SET_ITEM(ids.p, static_cast<Py_ssize_t>(i), x);
    }
    if (!SetItem(out.p, "object_stable_ids", ids.release())) return nullptr;
    return out.release();
}


// The first reading of fca_save_concept_set. Its configuration is released on return; only `settings` is kept.
PyObject* ReadAndBuildConcepts(PyObject* graphs, PyObject* result, int intents, PyObject* kwargs, Settings& settings) {
    sgpminer::Config cfg;
    try {
        if (!ParseConfig(kwargs, cfg, settings)) return nullptr;
    } catch (const ConversionError&) { return nullptr; }
    return BuildConcepts(graphs, result, intents, cfg);
}

// fca_save_concept_set(graphs, result, intents, path, **config): builds the concept set and saves it (no re-mining).
PyObject* py_fca_save_concept_set(PyObject*, PyObject* args, PyObject* kwargs) {
    PyObject *graphs = nullptr, *result = nullptr; int intents = 1; const char* path = nullptr;
    if (!PyArg_ParseTuple(args, "OOps", &graphs, &result, &intents, &path)) return nullptr;
    Settings settings;
    Ref built(ReadAndBuildConcepts(graphs, result, intents, kwargs, settings));   // validates and constructs exactly as fca.build does
    if (!built) return nullptr;
    // rebuild the C++ concept set for saving (the Python dict is a view of it). The arguments are read again, except the two
    // settings: those accepted above are kept, so a later argument cannot change them.
    sgpminer::Config cfg; sgpminer::Result run; std::vector<sgpminer::LabeledGraph> g;
    try {
        if (!ParseConfig(kwargs, cfg, settings, true)) return nullptr;
        g = ToGraphs(graphs);
        if (!ToRunFromPy(result, g, cfg, run)) return nullptr;
    } catch (const ConversionError&) { return nullptr; }
    bool failed = false; std::string what;
    bool escaped = false;  // exception guard
    { ScopedNoGil nogil_;  // lock released for this block
    try {
        sgpminer::fca::ConceptSet s = sgpminer::fca::FromRun(g, run);
        if (intents) sgpminer::fca::AddCompleteIntents(s, g);
        sgpminer::fca::SaveConceptSet(s, path);
    } catch (const std::exception& e) { failed = true; what = e.what(); }
    catch (...) { escaped = true; }  // exception guard
    }  // lock taken back
    if (escaped) return RaiseEscaped(nullptr);  // exception guard
    if (failed) { PyErr_SetString(g_error, what.c_str()); return nullptr; }
    Py_RETURN_NONE;
}

// fca_load_concept_set(path) -> the same dict shape as fca_build
PyObject* py_fca_load_concept_set(PyObject*, PyObject* args) {
    const char* path = nullptr;
    if (!PyArg_ParseTuple(args, "s", &path)) return nullptr;
    sgpminer::fca::ConceptSet s; std::vector<std::pair<std::size_t, std::size_t>> covers; std::string json;
    bool failed = false; std::string what;
    bool escaped = false;  // exception guard
    { ScopedNoGil nogil_;  // lock released for this block
    try {
        s = sgpminer::fca::LoadConceptSet(path);
        covers = sgpminer::fca::StablePosetCovers(s);
        json = sgpminer::fca::ToJson(s);
    } catch (const std::exception& e) { failed = true; what = e.what(); }
    catch (...) { escaped = true; }  // exception guard
    }  // lock taken back
    if (escaped) return RaiseEscaped(nullptr);  // exception guard
    if (failed) { PyErr_SetString(g_error, what.c_str()); return nullptr; }
    return ConceptSetToPy(s, covers, json);
}

PyMethodDef kMethods[] = {
    {"read_graph_file", Guarded<py_read_graph_file>, METH_VARARGS, "read_graph_file(path) -> list of {'vertex_labels', 'edges'}"},
    {"mine", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)(void)>(GuardedKw<py_mine>)), METH_VARARGS | METH_KEYWORDS,
     "mine(graphs, *, objects=0, min_support=20, delta_threshold=5, max_pattern_number=10000, adjust_threshold=True, "
     "max_graph_size=-1, include_single_vertex=True, support_universe='scientific', tie_rule='fail', label_scheme=None, "
     "occurrences=False, provenance=None) -> dict"},
    {"pattern_id", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)(void)>(GuardedKw<py_pattern_id>)), METH_VARARGS | METH_KEYWORDS,
     "pattern_id(graph, label_scheme_token='raw') -> str"},
    {"canonical_serialization", Guarded<py_canonical_serialization>, METH_VARARGS, "canonical_serialization(graph) -> str"},
    {"label_scheme_token", Guarded<py_label_scheme_token>, METH_VARARGS, "label_scheme_token(scheme_dict) -> (token, definition)"},
    {"save_result", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)(void)>(GuardedKw<py_save_result>)), METH_VARARGS | METH_KEYWORDS,
     "save_result(result, graphs, path, **config): versioned interchange file"},
    {"load_result", Guarded<py_load_result>, METH_VARARGS, "load_result(path[, graphs]) -> result dict carrying its own run record; record['effective_config'] shows the settings stored in the "
     "file, as the loader reads them (a stored object_id_scheme that is not valid UTF-8 is refused with UnicodeDecodeError)"},
    {"find_occurrences", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)(void)>(GuardedKw<py_find_occurrences>)), METH_VARARGS | METH_KEYWORDS,
     "find_occurrences(pattern, host, limit=0) -> [(host_vertex_list, host_sources_or_None), ...]"},
    {"maximal_elements", Guarded<py_maximal_elements>, METH_VARARGS, "maximal_elements(patterns) -> indices of the containment-maximal members"},
    {"enumerate_frequent", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)(void)>(GuardedKw<py_enumerate_frequent>)), METH_VARARGS | METH_KEYWORDS,
     "enumerate_frequent(graphs, expand, output, **config) -> {'patterns', 'enumerated', 'output', 'pruned'} (built-in expansion predicates)"},
    {"fca_save_concept_set", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)(void)>(GuardedKw<py_fca_save_concept_set>)), METH_VARARGS | METH_KEYWORDS,
     "fca_save_concept_set(graphs, result, intents, path, **config) -> None"},
    {"fca_load_concept_set", Guarded<py_fca_load_concept_set>, METH_VARARGS, "fca_load_concept_set(path) -> concept set dict"},
    {"fca_build", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)(void)>(GuardedKw<py_fca_build>)), METH_VARARGS | METH_KEYWORDS,
     "fca_build(graphs, result, intents, **config) -> FCA concept set as a dict"},
    {"fca_concept_incidence", Guarded<py_fca_concept_incidence>, METH_VARARGS, "fca_concept_incidence(descriptions, graphs) -> objects x concepts (0/1)"},
    {"fca_equivalence_classes", Guarded<py_fca_equivalence_classes>, METH_VARARGS, "fca_equivalence_classes(population) -> classes with support-closed members"},
    {"fca_full_lattice", Guarded<py_fca_full_lattice>, METH_VARARGS, "fca_full_lattice(population, objects, limit) -> extents, lattice_covers, complete"},
    {"contains_pattern", Guarded<py_contains_pattern>, METH_VARARGS, "contains_pattern(pattern, host) -> bool (Graph Contract v1 subgraph containment)"},
    {"compute_intents", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)(void)>(GuardedKw<py_compute_intents>)), METH_VARARGS | METH_KEYWORDS,
     "compute_intents(graphs, result, **config) -> {'graph_patterns', 'intents'}: exact intents of the retained patterns"},
    {nullptr, nullptr, 0, nullptr}};

PyModuleDef kModule = {PyModuleDef_HEAD_INIT, "_sgpminer", "Thin binding over the SGP-Miner C++ engine.", -1, kMethods,
                       nullptr, nullptr, nullptr, nullptr};

}  // namespace

PyMODINIT_FUNC PyInit__sgpminer(void) {
    PyObject* m = PyModule_Create(&kModule);
    if (!m) return nullptr;
    g_error = PyErr_NewException("sgpminer.Error", nullptr, nullptr);
    g_tie_error = PyErr_NewException("sgpminer.TieUnresolvedError", g_error, nullptr);
    g_resource_error = PyErr_NewException("sgpminer.ResourceError", g_error, nullptr);
    if (!g_error || !g_tie_error || !g_resource_error || PyModule_AddObjectRef(m, "ResourceError", g_resource_error) < 0 ||
        PyModule_AddObjectRef(m, "Error", g_error) < 0 ||
        PyModule_AddObjectRef(m, "TieUnresolvedError", g_tie_error) < 0 ||
        PyModule_AddStringConstant(m, "ENGINE_VERSION", sgpminer::kEngineVersion) < 0) {
        Py_DECREF(m);
        return nullptr;
    }
    return m;
}
