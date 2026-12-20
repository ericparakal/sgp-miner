// Copyright 2026 Dr. Eric George Parakal
// SPDX-License-Identifier: Apache-2.0
// Canonical JSON for the SGP-Miner interchange format. Internal header.
//
// Rules: UTF-8, no BOM, no insignificant whitespace, exactly one trailing newline; object keys sorted byte-wise at every
// level; only non-negative integers as numbers (signed or real values are carried as strings); booleans true/false; no null;
// strings escape only '"', '\' and U+0000..U+001F (short forms for \n, \t, \r; others as \u00xx lowercase).
// Loading parses strictly and then re-serializes: a file whose bytes differ from the canonical form is rejected.
#ifndef SGPMINER_CANONICAL_JSON_HPP_
#define SGPMINER_CANONICAL_JSON_HPP_

#include <cstdint>
#include <map>
#include <stdexcept>
#include <string>
#include <vector>

namespace sgpminer::detail {

struct JsonError : public std::runtime_error { using std::runtime_error::runtime_error; };

class Json {
public:
    enum class Kind { kObject, kArray, kString, kUInt, kBool };
    Kind kind = Kind::kObject;
    std::map<std::string, Json> object;   // std::map keeps keys in byte-wise order
    std::vector<Json> array;
    std::string string_value;
    std::uint64_t uint_value = 0;
    bool bool_value = false;

    static Json Object() { Json j; j.kind = Kind::kObject; return j; }
    static Json Array() { Json j; j.kind = Kind::kArray; return j; }
    static Json Str(std::string v) { Json j; j.kind = Kind::kString; j.string_value = std::move(v); return j; }
    static Json UInt(std::uint64_t v) { Json j; j.kind = Kind::kUInt; j.uint_value = v; return j; }
    static Json Bool(bool v) { Json j; j.kind = Kind::kBool; j.bool_value = v; return j; }
    static Json UIntArray(const std::vector<std::uint64_t>& v) {
        Json j = Array();
        for (auto x : v) j.array.push_back(UInt(x));
        return j;
    }
    static Json StrArray(const std::vector<std::string>& v) {
        Json j = Array();
        for (const auto& x : v) j.array.push_back(Str(x));
        return j;
    }
    Json& operator[](const std::string& key) { return object[key]; }
    const Json& At(const std::string& key) const {
        auto it = object.find(key);
        if (it == object.end()) throw JsonError("missing field: " + key);
        return it->second;
    }
    bool Has(const std::string& key) const { return object.count(key) != 0; }
    const std::string& AsString(const std::string& key) const {
        const Json& v = At(key);
        if (v.kind != Kind::kString) throw JsonError("field is not a string: " + key);
        return v.string_value;
    }
    std::uint64_t AsUInt(const std::string& key) const {
        const Json& v = At(key);
        if (v.kind != Kind::kUInt) throw JsonError("field is not a non-negative integer: " + key);
        return v.uint_value;
    }
    bool AsBool(const std::string& key) const {
        const Json& v = At(key);
        if (v.kind != Kind::kBool) throw JsonError("field is not a boolean: " + key);
        return v.bool_value;
    }
    std::vector<std::uint64_t> AsUIntArray(const std::string& key) const {
        const Json& v = At(key);
        if (v.kind != Kind::kArray) throw JsonError("field is not an array: " + key);
        std::vector<std::uint64_t> out;
        for (const auto& e : v.array) {
            if (e.kind != Kind::kUInt) throw JsonError("array element is not a non-negative integer in: " + key);
            out.push_back(e.uint_value);
        }
        return out;
    }
    std::vector<std::string> AsStrArray(const std::string& key) const {
        const Json& v = At(key);
        if (v.kind != Kind::kArray) throw JsonError("field is not an array: " + key);
        std::vector<std::string> out;
        for (const auto& e : v.array) {
            if (e.kind != Kind::kString) throw JsonError("array element is not a string in: " + key);
            out.push_back(e.string_value);
        }
        return out;
    }
};

// ---- writing -------------------------------------------------------------------------------------------------
inline void CheckUtf8(const std::string& s) {
    std::size_t i = 0;
    while (i < s.size()) {
        const unsigned char c = static_cast<unsigned char>(s[i]);
        std::size_t extra = 0;
        if (c < 0x80) extra = 0;
        else if ((c & 0xE0) == 0xC0) extra = 1;
        else if ((c & 0xF0) == 0xE0) extra = 2;
        else if ((c & 0xF8) == 0xF0) extra = 3;
        else throw JsonError("invalid UTF-8 in a string");
        if (i + extra >= s.size() + 0 && extra > 0 && i + extra > s.size() - 1) throw JsonError("truncated UTF-8 sequence");
        for (std::size_t k = 1; k <= extra; ++k)
            if ((static_cast<unsigned char>(s[i + k]) & 0xC0) != 0x80) throw JsonError("invalid UTF-8 continuation byte");
        i += extra + 1;
    }
}

inline void WriteString(const std::string& s, std::string& out) {
    CheckUtf8(s);
    static const char* hex = "0123456789abcdef";
    out.push_back('"');
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out.push_back('\\'); out.push_back(static_cast<char>(c)); }
        else if (c == '\n') out += "\\n";
        else if (c == '\t') out += "\\t";
        else if (c == '\r') out += "\\r";
        else if (c < 0x20) { out += "\\u00"; out.push_back(hex[(c >> 4) & 0xf]); out.push_back(hex[c & 0xf]); }
        else out.push_back(static_cast<char>(c));
    }
    out.push_back('"');
}

inline void WriteJson(const Json& j, std::string& out) {
    switch (j.kind) {
        case Json::Kind::kObject: {
            out.push_back('{');
            bool first = true;
            for (const auto& [k, v] : j.object) {
                if (!first) out.push_back(',');
                first = false;
                WriteString(k, out);
                out.push_back(':');
                WriteJson(v, out);
            }
            out.push_back('}');
            break;
        }
        case Json::Kind::kArray: {
            out.push_back('[');
            for (std::size_t i = 0; i < j.array.size(); ++i) {
                if (i) out.push_back(',');
                WriteJson(j.array[i], out);
            }
            out.push_back(']');
            break;
        }
        case Json::Kind::kString: WriteString(j.string_value, out); break;
        case Json::Kind::kUInt: out += std::to_string(j.uint_value); break;
        case Json::Kind::kBool: out += j.bool_value ? "true" : "false"; break;
    }
}

inline std::string ToCanonicalText(const Json& j) {
    std::string out;
    WriteJson(j, out);
    out.push_back('\n');
    return out;
}

// ---- parsing (strict) ----------------------------------------------------------------------------------------
class Parser {
public:
    explicit Parser(const std::string& text) : t_(text) {}
    Json Parse() {
        Json v = Value();
        if (p_ != t_.size() && !(p_ + 1 == t_.size() && t_[p_] == '\n')) throw JsonError("trailing content after the JSON value");
        return v;
    }

private:
    const std::string& t_;
    std::size_t p_ = 0;
    char Peek() const { if (p_ >= t_.size()) throw JsonError("unexpected end of file"); return t_[p_]; }
    char Take() { if (p_ >= t_.size()) throw JsonError("unexpected end of file"); return t_[p_++]; }
    void Expect(char c) { if (Take() != c) throw JsonError(std::string("expected '") + c + "'"); }

    Json Value() {
        const char c = Peek();
        if (c == '{') return ObjectValue();
        if (c == '[') return ArrayValue();
        if (c == '"') return Json::Str(StringValue());
        if (c == 't' || c == 'f') return BoolValue();
        if (c >= '0' && c <= '9') return NumberValue();
        if (c == 'n') throw JsonError("null is not allowed in this format");
        throw JsonError("unexpected character in JSON");
    }
    Json ObjectValue() {
        Expect('{');
        Json j = Json::Object();
        if (Peek() == '}') { Take(); return j; }
        while (true) {
            const std::string key = StringValue();
            Expect(':');
            if (j.object.count(key)) throw JsonError("duplicate key: " + key);
            j.object.emplace(key, Value());
            const char c = Take();
            if (c == '}') break;
            if (c != ',') throw JsonError("expected ',' or '}'");
        }
        return j;
    }
    Json ArrayValue() {
        Expect('[');
        Json j = Json::Array();
        if (Peek() == ']') { Take(); return j; }
        while (true) {
            j.array.push_back(Value());
            const char c = Take();
            if (c == ']') break;
            if (c != ',') throw JsonError("expected ',' or ']'");
        }
        return j;
    }
    Json BoolValue() {
        if (t_.compare(p_, 4, "true") == 0) { p_ += 4; return Json::Bool(true); }
        if (t_.compare(p_, 5, "false") == 0) { p_ += 5; return Json::Bool(false); }
        throw JsonError("invalid literal");
    }
    Json NumberValue() {
        const std::size_t start = p_;
        while (p_ < t_.size() && t_[p_] >= '0' && t_[p_] <= '9') ++p_;
        const std::string digits = t_.substr(start, p_ - start);
        if (p_ < t_.size() && (t_[p_] == '.' || t_[p_] == 'e' || t_[p_] == 'E'))
            throw JsonError("only non-negative integers are allowed as JSON numbers here");
        if (digits.size() > 1 && digits[0] == '0') throw JsonError("leading zero in a number");
        if (digits.size() > 20) throw JsonError("number out of range");
        return Json::UInt(std::stoull(digits));
    }
    std::string StringValue() {
        Expect('"');
        std::string out;
        while (true) {
            const char c = Take();
            if (c == '"') break;
            if (c == '\\') {
                const char e = Take();
                switch (e) {
                    case '"': out.push_back('"'); break;
                    case '\\': out.push_back('\\'); break;
                    case 'n': out.push_back('\n'); break;
                    case 't': out.push_back('\t'); break;
                    case 'r': out.push_back('\r'); break;
                    case 'u': {
                        if (p_ + 4 > t_.size()) throw JsonError("truncated \\u escape");
                        const std::string hex = t_.substr(p_, 4);
                        p_ += 4;
                        const unsigned long v = std::stoul(hex, nullptr, 16);
                        if (v > 0x1f) throw JsonError("only control characters may use \\u escapes in this format");
                        out.push_back(static_cast<char>(v));
                        break;
                    }
                    default: throw JsonError("unsupported escape sequence");
                }
            } else {
                if (static_cast<unsigned char>(c) < 0x20) throw JsonError("raw control character in a string");
                out.push_back(c);
            }
        }
        return out;
    }
};

// Parses `text` and requires it to be exactly the canonical serialization of what it parses.
inline Json ParseCanonical(const std::string& text) {
    Json j = Parser(text).Parse();
    if (ToCanonicalText(j) != text) throw JsonError("the file is not in canonical form");
    return j;
}

}  // namespace sgpminer::detail

#endif  // SGPMINER_CANONICAL_JSON_HPP_
