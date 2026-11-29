"""Shared helpers for extract_text.py / inject_text.py (standard library only).
Adapters: ini (.ini .int .properties .lng), json, csv (.csv .tsv), txt,
po (.po .pot), xml, yaml (.yaml .yml).
Entry IDs are deterministic and collision-resistant within each source file.
"""
import csv
import io
import json
import re
import collections
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape as _sax_escape

ALPHA = re.compile(r"[^\W\d_]", re.UNICODE)
SECT = re.compile(r"^\s*\[(.+?)\]\s*$")
KV = re.compile(r"^\s*[^=;#!\[\s][^=]*?\s*=\s*")
SKIP_VALUE = re.compile(r"^[\w./\\:-]+\.(png|jpg|jpeg|ogg|wav|mp3|json|js|ogv|webm|ttf|otf|dds|tga)$", re.I)
ADAPTERS = {".ini": "ini", ".int": "ini", ".properties": "ini", ".lng": "ini",
            ".json": "json", ".csv": "csv", ".tsv": "csv", ".txt": "txt", ".po": "po",
            ".pot": "po", ".xml": "xml", ".yaml": "yaml", ".yml": "yaml"}
HEADER_GUESS = ("text", "string", "english", "en", "original", "source", "content", "message", "dialogue")


def has_text(s):
    return bool(ALPHA.search(s))


def decode(data: bytes):
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8"), "utf-8", "efbbbf"
    if data.startswith(b"\xff\xfe"):
        return data[2:].decode("utf-16-le"), "utf-16-le", "fffe"
    if data.startswith(b"\xfe\xff"):
        return data[2:].decode("utf-16-be"), "utf-16-be", "feff"
    try:
        return data.decode("utf-8"), "utf-8", ""
    except UnicodeDecodeError:
        # Latin-1 is a reversible byte mapping, not an encoding-detection claim.
        return data.decode("latin-1"), "latin-1", ""


def encode(text, codec, bom_hex):
    """Return (bytes, codec_used); fall back to UTF-8 if the original codec cannot store text."""
    try:
        return bytes.fromhex(bom_hex) + text.encode(codec), codec
    except UnicodeEncodeError:
        return text.encode("utf-8"), "utf-8"


# ---------- INI-like ----------
def ini_parse(text, opts):
    lines = text.splitlines(keepends=True)
    items, section, seen, used = [], "", collections.Counter(), set()
    for i, raw in enumerate(lines):
        body = raw.rstrip("\r\n")
        m = SECT.match(body)
        if m:
            section = m.group(1)
            continue
        m = KV.match(body)
        if not m:
            continue
        key = body[:m.end()].split("=", 1)[0].strip()
        value = body[m.end():]
        quoted = len(value) >= 2 and value[0] == '"' and value[-1] == '"'
        val = value[1:-1] if quoted else value
        if not has_text(val) or SKIP_VALUE.match(val):
            continue
        key_id = f"{section}::{key}"
        seen[key_id] += 1
        sid = key_id if seen[key_id] == 1 else f"{key_id}#{seen[key_id]}"
        if sid in used:
            sid = f"{sid}~line{i + 1}"
        while sid in used:
            sid += "~"
        used.add(sid)
        items.append({"sid": sid, "original": val, "line": i,
                      "prefix": body[:m.end()], "quoted": quoted, "eol": raw[len(body):]})
    return lines, items


def ini_apply(text, opts, trans):
    lines, items = ini_parse(text, opts)
    applied, skipped = 0, []
    for it in items:
        t = trans.get(it["sid"])
        if t is None:
            continue
        if "\n" in t or "\r" in t:
            skipped.append((it["sid"], "real line break in translation (keep the literal \\\\n token)"))
            continue
        q = '"' if it["quoted"] else ""
        lines[it["line"]] = it["prefix"] + q + t + q + it["eol"]
        applied += 1
    return "".join(lines), applied, skipped


# ---------- JSON ----------
def _walk(node, path, out, key_re):
    if isinstance(node, str):
        if has_text(node) and not SKIP_VALUE.match(node):
            keys = [p for p in path if isinstance(p, str)]
            if key_re is None or (keys and key_re.search(keys[-1])):
                out.append((path, node))
    elif isinstance(node, list):
        for i, value in enumerate(node):
            _walk(value, path + [i], out, key_re)
    elif isinstance(node, dict):
        for key, value in node.items():
            _walk(value, path + [key], out, key_re)


def _pstr(path):
    """Collision-safe JSON Pointer ID with a namespace prefix."""
    if not path:
        return "json:@root"
    escaped = [str(part).replace("~", "~0").replace("/", "~1") for part in path]
    return "json:/" + "/".join(escaped)


def json_parse(text, opts):
    data = json.loads(text)
    found = []
    _walk(data, [], found, re.compile(opts["json_keys"]) if opts.get("json_keys") else None)
    items = [{"sid": _pstr(path), "original": value, "path": path} for path, value in found]
    ids = [item["sid"] for item in items]
    if len(ids) != len(set(ids)):
        raise ValueError("JSON path ID collision detected; extraction stopped.")
    return data, items


def json_apply(text, opts, trans):
    data, items = json_parse(text, opts)
    applied = 0
    for it in items:
        t = trans.get(it["sid"])
        if t is None:
            continue
        if not isinstance(t, str):
            raise TypeError(f"Translation for {it['sid']} must be a string.")
        if not it["path"]:
            data = t
        else:
            node = data
            for part in it["path"][:-1]:
                node = node[part]
            node[it["path"][-1]] = t
        applied += 1
    indent = 2 if "\n" in text.strip() else None
    out = json.dumps(data, ensure_ascii=False, indent=indent, separators=None if indent else (",", ":"))
    eol = "\r\n" if "\r\n" in text else "\n"
    if eol != "\n":
        out = out.replace("\n", eol)
    return out + (eol if text.endswith("\n") else ""), applied, []


# ---------- CSV / TSV ----------
def _csv_rows(text, delim):
    return list(csv.reader(io.StringIO(text, newline=""), delimiter=delim))


def _csv_cols(rows, opts):
    header = None if opts.get("no_header") else (rows[0] if rows else [])
    col = opts.get("csv_col")
    if col is None:
        if header:
            names = [h.strip().lower() for h in header]
            col = next((names.index(g) for g in HEADER_GUESS if g in names), 1 if len(names) > 1 else 0)
        else:
            col = 0
    elif isinstance(col, str):
        col = header.index(col) if header and col in header else int(col)
    idc = opts.get("csv_id_col")
    if isinstance(idc, str):
        idc = header.index(idc) if header and idc in header else int(idc)
    return int(col), idc


def csv_parse(text, opts):
    delim = "\t" if opts.get("delim") == "tab" else ","
    rows = _csv_rows(text, delim)
    col, idc = _csv_cols(rows, opts)
    start = 0 if opts.get("no_header") else 1
    items, used = [], set()
    for n, row in enumerate(rows[start:], start):
        if len(row) <= col or not has_text(row[col]):
            continue
        base = str(row[idc]) if idc is not None and len(row) > idc and row[idc] else f"row{n}"
        sid = base
        suffix = 2
        while sid in used:
            sid = f"{base}~row{n}" if suffix == 2 else f"{base}~row{n}-{suffix}"
            suffix += 1
        used.add(sid)
        items.append({"sid": sid, "original": row[col], "row": n})
    return rows, items, col


def csv_apply(text, opts, trans):
    delim = "\t" if opts.get("delim") == "tab" else ","
    rows, items, col = csv_parse(text, opts)
    applied = 0
    for it in items:
        t = trans.get(it["sid"])
        if t is not None:
            if not isinstance(t, str):
                raise TypeError(f"Translation for {it['sid']} must be a string.")
            rows[it["row"]][col] = t
            applied += 1
    buf = io.StringIO()
    csv.writer(buf, delimiter=delim, lineterminator="\r\n" if "\r\n" in text else "\n").writerows(rows)
    return buf.getvalue(), applied, []


# ---------- Plain text lines ----------
def txt_parse(text, opts):
    lines = text.splitlines(keepends=True)
    items = []
    for i, raw in enumerate(lines):
        body = raw.rstrip("\r\n")
        if has_text(body):
            items.append({"sid": f"line{i + 1}", "original": body, "line": i, "eol": raw[len(body):]})
    return lines, items


def txt_apply(text, opts, trans):
    lines, items = txt_parse(text, opts)
    applied, skipped = 0, []
    for it in items:
        t = trans.get(it["sid"])
        if t is None:
            continue
        if not isinstance(t, str):
            raise TypeError(f"Translation for {it['sid']} must be a string.")
        if "\n" in t or "\r" in t:
            skipped.append((it["sid"], "real line break in translation"))
            continue
        lines[it["line"]] = t + it["eol"]
        applied += 1
    return "".join(lines), applied, skipped


# ---------- PO / gettext ----------
# Round-trip strategy: each entry keeps its raw source lines and, for every
# msgstr form, the exact line span and quote column of its string literal(s).
# po_apply only rewrites a msgstr span when its translation differs from the
# original; unchanged entries are therefore left byte-for-byte untouched, so
# re-serializing with identical translations reproduces the original file
# bytes (quoting, escaping, line breaks, comment placement and header
# included). A changed msgstr is rewritten as one quoted, escaped line.
_PO_KEYWORD = re.compile(r"^(msgctxt|msgid_plural|msgid|msgstr(?:\[(\d+)\])?)\s+(.*)$")
_PO_ESCAPES = {'"': '"', "\\": "\\", "n": "\n", "t": "\t", "r": "\r"}


def _po_escape(s):
    return (s.replace("\\", "\\\\").replace('"', '\\"')
             .replace("\n", "\\n").replace("\t", "\\t").replace("\r", "\\r"))


def _po_parse_literal(raw, line_no):
    """Parse one PO quoted string (raw is the text after the keyword, or a
    continuation line); return the unescaped value. Fail closed on
    unbalanced quotes or trailing junk after the closing quote."""
    s = raw.lstrip()
    if not s.startswith('"'):
        raise ValueError(f"PO line {line_no}: expected a quoted string")
    out = []
    i = 1
    while i < len(s):
        ch = s[i]
        if ch == '"':
            if s[i + 1:].strip():
                raise ValueError(f"PO line {line_no}: unexpected text after closing quote")
            return "".join(out)
        if ch == "\\":
            if i + 1 >= len(s):
                raise ValueError(f"PO line {line_no}: unbalanced quotes in PO string")
            out.append(_PO_ESCAPES.get(s[i + 1], s[i + 1]))
            i += 2
            continue
        out.append(ch)
        i += 1
    raise ValueError(f"PO line {line_no}: unbalanced quotes in PO string")


def _po_new_entry(start):
    return {"is_header": False, "msgctxt": None, "msgid": None,
            "msgid_plural": None, "msgstr": [], "msgstr_spans": [],
            "msgstr_indexed": None, "raw_lines": [], "start": start,
            "has_content": False, "index": None}


def po_parse(text, opts):
    lines = text.splitlines(keepends=True)
    # Split into blocks separated by blank lines; each block is one entry
    # (comments-only blocks, e.g. obsolete "#~" entries, are preserved as
    # entries with no msgid and produce no item).
    blocks, cur_block = [], []
    for i, raw in enumerate(lines):
        if raw.strip() == "":
            if cur_block:
                blocks.append(cur_block)
                cur_block = []
        else:
            cur_block.append((i, raw))
    if cur_block:
        blocks.append(cur_block)

    entries, items, seen = [], [], set()
    next_index = 0
    for block in blocks:
        entry = _po_new_entry(block[0][0])
        current = None  # (kind, msgstr form index or None)
        for line_no, raw in block:
            body = raw.rstrip("\r\n")
            eol = raw[len(body):]
            entry["raw_lines"].append(raw)
            stripped = body.strip()
            if stripped.startswith("#"):
                # Translator / extracted / reference / flag / previous
                # comments (#, #., #:, #|) and obsolete (#~) lines: kept
                # verbatim via raw_lines; they end any string continuation.
                current = None
                continue
            if stripped.startswith('"'):
                if current is None:
                    raise ValueError(f"PO line {line_no + 1}: continued string without a preceding msgid/msgstr")
                value = _po_parse_literal(stripped, line_no + 1)
                kind, form = current
                if kind == "msgstr":
                    entry["msgstr"][form] += value
                    entry["msgstr_spans"][form]["lines"].append(line_no)
                    entry["msgstr_spans"][form]["eol"] = eol
                else:
                    entry[kind] = (entry[kind] or "") + value
                continue
            m = _PO_KEYWORD.match(stripped)
            if not m:
                raise ValueError(f"PO line {line_no + 1}: malformed PO line: {stripped!r}")
            keyword, idx_s, rest = m.group(1), m.group(2), m.group(3)
            value = _po_parse_literal(rest, line_no + 1)
            entry["has_content"] = True
            if keyword == "msgctxt":
                if entry["msgid"] is not None:
                    raise ValueError(f"PO line {line_no + 1}: msgctxt must come before msgid")
                if entry["msgctxt"] is not None:
                    raise ValueError(f"PO line {line_no + 1}: duplicate msgctxt")
                entry["msgctxt"] = value
                current = ("msgctxt", None)
            elif keyword == "msgid":
                if entry["msgid"] is not None:
                    raise ValueError(f"PO line {line_no + 1}: duplicate msgid in one entry")
                entry["msgid"] = value
                current = ("msgid", None)
            elif keyword == "msgid_plural":
                if entry["msgid"] is None:
                    raise ValueError(f"PO line {line_no + 1}: msgid_plural without msgid")
                if entry["msgid_plural"] is not None:
                    raise ValueError(f"PO line {line_no + 1}: duplicate msgid_plural")
                entry["msgid_plural"] = value
                current = ("msgid_plural", None)
            else:  # msgstr / msgstr[n]
                if entry["msgid"] is None:
                    raise ValueError(f"PO line {line_no + 1}: msgstr without msgid")
                indexed = idx_s is not None
                if entry["msgstr_indexed"] is None:
                    entry["msgstr_indexed"] = indexed
                elif entry["msgstr_indexed"] != indexed:
                    raise ValueError(f"PO line {line_no + 1}: mixed msgstr and msgstr[n] in one entry")
                if indexed:
                    form = int(idx_s)
                    if form != len(entry["msgstr"]):
                        raise ValueError(f"PO line {line_no + 1}: msgstr indices must be contiguous from 0")
                else:
                    if entry["msgstr"]:
                        raise ValueError(f"PO line {line_no + 1}: duplicate msgstr")
                    form = 0
                entry["msgstr"].append(value)
                entry["msgstr_spans"].append(
                    {"lines": [line_no], "quote_col": body.index('"'), "eol": eol})
                current = ("msgstr", form)
        entries.append(entry)
        if not entry["has_content"]:
            continue
        if entry["msgid"] is None:
            raise ValueError("PO entry has msgstr/msgctxt without msgid")
        if not entry["msgstr"]:
            raise ValueError(f"PO entry for msgid {entry['msgid']!r} has no msgstr")
        if entry["msgid_plural"] is not None and not entry["msgstr_indexed"]:
            raise ValueError(f"PO entry for msgid {entry['msgid']!r}: plural entry needs msgstr[n] forms")
        if entry["msgid_plural"] is None and entry["msgstr_indexed"]:
            raise ValueError(f"PO entry for msgid {entry['msgid']!r}: singular entry must use plain msgstr")
        key = (entry["msgctxt"], entry["msgid"])
        if key in seen:
            raise ValueError(f"PO duplicate msgid {entry['msgid']!r} with context {entry['msgctxt']!r}")
        seen.add(key)
        if entry["msgid"] == "":
            entry["is_header"] = True
            continue
        entry["index"] = next_index
        next_index += 1
        items.append({"sid": f"po:{entry['index']}", "original": entry["msgid"],
                      "plural": entry["msgid_plural"], "context": entry["msgctxt"],
                      "msgstr": list(entry["msgstr"]), "index": entry["index"]})
    return entries, items


def po_apply(text, opts, trans):
    lines = text.splitlines(keepends=True)
    entries, items = po_parse(text, opts)
    by_index = {e["index"]: e for e in entries if e["index"] is not None}
    applied, skipped = 0, []
    for it in items:
        t = trans.get(it["sid"])
        if t is None:
            continue
        if isinstance(t, str):
            # A plain string replaces msgstr[0] only; other plural forms
            # are left unchanged. Pass a list/tuple to translate all forms.
            forms = [t]
        elif isinstance(t, (list, tuple)):
            forms = list(t)
            if len(forms) != len(it["msgstr"]):
                skipped.append((it["sid"], f"expected {len(it['msgstr'])} plural form(s), got {len(forms)}"))
                continue
        else:
            raise TypeError(f"Translation for {it['sid']} must be a string or a list of strings.")
        entry = by_index[it["index"]]
        changed = False
        for form, new in enumerate(forms):
            if not isinstance(new, str):
                raise TypeError(f"Translation for {it['sid']} must be a string or a list of strings.")
            if new == entry["msgstr"][form]:
                continue  # Unchanged: leave the raw lines untouched (byte-stable).
            span = entry["msgstr_spans"][form]
            first = span["lines"][0]
            prefix = lines[first][:span["quote_col"]]
            lines[first] = prefix + '"' + _po_escape(new) + '"' + span["eol"]
            for extra in span["lines"][1:]:
                lines[extra] = ""
            changed = True
        if changed:
            applied += 1
    return "".join(lines), applied, skipped


# ---------- XML ----------
# Round-trip strategy: the XML tree is parsed (stdlib ElementTree only) to
# find translatable strings, but the file is NEVER re-serialized from the
# tree -- re-serializing would drop the XML declaration, comments,
# processing instructions, entity/quote spellings and the original
# indentation and line breaks. Instead xml_apply works line by line on the
# original text: for each extracted string it finds the escaped form of
# that string in the source (scanning forward from the previous match, so
# repeated identical strings map in document order) and replaces only
# that span on that line. A translation identical to the original is left
# untouched, so an identical-translation round-trip is byte-stable.
# Scope: element text (.text only; tail / mixed-content text after a child
# element is not extracted) and a small documented set of attributes that
# commonly hold user-visible strings in game data: text, title, label,
# alt, content. Attribute names outside that list are ignored on purpose.
_XML_ATTRS = ("text", "title", "label", "alt", "content")


def _xml_local(tag):
    return tag.split("}", 1)[-1] if isinstance(tag, str) else ""


def _xml_escape(s, attr=False):
    if attr:
        return _sax_escape(s, {'"': "&quot;"})
    return _sax_escape(s)


def _xml_walk(elem, path, out):
    # Attributes first: in the source they appear in the start tag, before
    # the element text, so document order (which xml_apply relies on) is
    # attributes, then text, then children.
    for name in _XML_ATTRS:
        if name in elem.attrib:
            value = elem.attrib[name]
            if has_text(value) and not SKIP_VALUE.match(value):
                out.append({"sid": f"xml:{path}/@{name}", "original": value,
                            "kind": "attr", "attr": name})
    if elem.text:
        value = elem.text.strip()
        if has_text(value) and not SKIP_VALUE.match(value):
            out.append({"sid": f"xml:{path}", "original": value, "kind": "text"})
    counts = collections.Counter()
    for child in list(elem):
        if not isinstance(child.tag, str):
            continue  # comment / processing-instruction node
        counts[_xml_local(child.tag)] += 1
    seen = collections.Counter()
    for child in list(elem):
        if not isinstance(child.tag, str):
            continue
        local = _xml_local(child.tag)
        seen[local] += 1
        suffix = f"[{seen[local]}]" if counts[local] > 1 else ""
        _xml_walk(child, f"{path}/{local}{suffix}", out)


def xml_parse(text, opts):
    try:
        root = ET.fromstring(text.encode("utf-8"))
    except ET.ParseError as ex:
        raise ValueError(f"Invalid XML: {ex}") from ex
    lines = text.splitlines(keepends=True)
    items = []
    _xml_walk(root, "/" + _xml_local(root.tag), items)
    ids = [it["sid"] for it in items]
    if len(ids) != len(set(ids)):
        raise ValueError("XML path ID collision detected; extraction stopped.")
    return lines, items


def xml_apply(text, opts, trans):
    lines, items = xml_parse(text, opts)
    applied, skipped = 0, []
    cursor_line, cursor_col = 0, 0
    for it in items:
        t = trans.get(it["sid"])
        if t is None:
            continue
        if not isinstance(t, str):
            raise TypeError(f"Translation for {it['sid']} must be a string.")
        needle = _xml_escape(it["original"], attr=it["kind"] == "attr")
        if "\n" in needle or "\r" in needle:
            # A multi-line string cannot be located on a single source line.
            skipped.append((it["sid"], "multi-line XML string; left unchanged"))
            continue
        found = None
        for ln in range(cursor_line, len(lines)):
            start = cursor_col if ln == cursor_line else 0
            pos = lines[ln].find(needle, start)
            if pos != -1:
                found = (ln, pos)
                break
        if found is None:
            skipped.append((it["sid"], "original string not found in source; left unchanged"))
            continue
        ln, pos = found
        if t == it["original"]:
            cursor_line, cursor_col = ln, pos + len(needle)
            continue
        if it["kind"] == "attr" and ("\n" in t or "\r" in t):
            skipped.append((it["sid"], "line break in attribute translation"))
            cursor_line, cursor_col = ln, pos + len(needle)
            continue
        replacement = _xml_escape(t, attr=it["kind"] == "attr")
        lines[ln] = lines[ln][:pos] + replacement + lines[ln][pos + len(needle):]
        applied += 1
        cursor_line, cursor_col = ln, pos + len(replacement)
    return "".join(lines), applied, skipped


# ---------- YAML ----------
# Minimal safe YAML reader/writer, standard library only (no PyYAML).
# Supported: flat/nested mappings of string values (key: value, nested by
# indentation), lists of strings, plain / single-quoted / double-quoted
# scalars, full-line and trailing comments. Anything more complex fails
# closed with ValueError instead of being silently misread: anchors (&x),
# aliases (*x), tags (!tag), block scalars (| and >), flow collections
# ({...} / [...]), lists of mappings, tabs for indentation, duplicate keys
# and inconsistent indentation. yaml_apply replaces only the value span on
# its own line (preserving indentation, key, trailing comment, order and
# line endings); an identical translation leaves the line untouched, so an
# identical-translation round-trip is byte-stable.
_YAML_PLAIN_FORBIDDEN_START = ("-", "?", ",", "[", "]", "{", "}", "#", "&",
                               "*", "!", "|", ">", "'", '"', "%", "@", "`")
_YAML_NONSTRING = {"true", "false", "null", "~", "yes", "no", "on", "off"}


def _yaml_parse_double_quoted(s, line_no):
    """Parse a double-quoted YAML scalar starting at s[0] == '"'.
    Return (value, end_index_exclusive)."""
    out = []
    i = 1
    while i < len(s):
        ch = s[i]
        if ch == '"':
            return "".join(out), i + 1
        if ch == "\\":
            if i + 1 >= len(s):
                raise ValueError(f"YAML line {line_no}: dangling backslash in double-quoted string")
            esc = s[i + 1]
            mapping = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\", "0": "\0"}
            if esc in mapping:
                out.append(mapping[esc])
                i += 2
                continue
            if esc in ("x", "u", "U"):
                digits = {"x": 2, "u": 4, "U": 8}[esc]
                hexpart = s[i + 2:i + 2 + digits]
                if len(hexpart) != digits or any(c not in "0123456789abcdefABCDEF" for c in hexpart):
                    raise ValueError(f"YAML line {line_no}: bad \\{esc} escape in double-quoted string")
                out.append(chr(int(hexpart, 16)))
                i += 2 + digits
                continue
            # Unknown escape: fail closed rather than guessing.
            raise ValueError(f"YAML line {line_no}: unsupported escape \\{esc} in double-quoted string")
        out.append(ch)
        i += 1
    raise ValueError(f"YAML line {line_no}: unterminated double-quoted string")


def _yaml_parse_single_quoted(s, line_no):
    """Parse a single-quoted YAML scalar starting at s[0] == "'".
    Return (value, end_index_exclusive); '' inside is one apostrophe."""
    out = []
    i = 1
    while i < len(s):
        ch = s[i]
        if ch == "'":
            if i + 1 < len(s) and s[i + 1] == "'":
                out.append("'")
                i += 2
                continue
            return "".join(out), i + 1
        out.append(ch)
        i += 1
    raise ValueError(f"YAML line {line_no}: unterminated single-quoted string")


def _yaml_parse_key(content, line_no):
    """Split a mapping line into (key, rest_after_colon)."""
    if content[0] in ("\"", "'"):
        if content[0] == '"':
            key, end = _yaml_parse_double_quoted(content, line_no)
        else:
            key, end = _yaml_parse_single_quoted(content, line_no)
        rest = content[end:]
        if not rest.startswith(":"):
            raise ValueError(f"YAML line {line_no}: expected ':' after quoted key")
        rest = rest[1:]
        if rest and rest[0] not in (" ", "\t"):
            raise ValueError(f"YAML line {line_no}: expected a space after ':'")
        return key, rest
    for i, ch in enumerate(content):
        if ch == ":":
            if i + 1 == len(content) or content[i + 1] in (" ", "\t"):
                key = content[:i].strip()
                if not key:
                    raise ValueError(f"YAML line {line_no}: empty key")
                if any(c in key for c in "[]{}#&*!|>'\"%@`?,"):
                    raise ValueError(f"YAML line {line_no}: unsupported character in key {key!r}")
                return key, content[i + 1:]
            # A ':' not followed by a space is part of the key text; keep
            # scanning for a later ':' that does end the key.
    raise ValueError(f"YAML line {line_no}: expected 'key: value'")


def _yaml_parse_scalar(content, start, line_no):
    """Parse a scalar starting at content[start]. Return (value, end, quote)
    where quote is '"' / "'" / None (plain)."""
    ch = content[start]
    if ch == '"':
        value, rel_end = _yaml_parse_double_quoted(content[start:], line_no)
        end = start + rel_end
        rest = content[end:]
        if rest.strip() and not rest.strip().startswith("#"):
            raise ValueError(f"YAML line {line_no}: unexpected text after quoted string")
        return value, end, '"'
    if ch == "'":
        value, rel_end = _yaml_parse_single_quoted(content[start:], line_no)
        end = start + rel_end
        rest = content[end:]
        if rest.strip() and not rest.strip().startswith("#"):
            raise ValueError(f"YAML line {line_no}: unexpected text after quoted string")
        return value, end, "'"
    raw = content[start:]
    hash_idx = raw.find(" #")
    if hash_idx != -1:
        raw = raw[:hash_idx]
    value = raw.rstrip(" \t")
    if not value:
        raise ValueError(f"YAML line {line_no}: expected a value")
    if value[0] in ("&", "*", "!"):
        raise ValueError(f"YAML line {line_no}: anchors, aliases and tags are not supported")
    if value[0] in ("|", ">"):
        raise ValueError(f"YAML line {line_no}: block scalars are not supported")
    if value[0] in ("{", "["):
        raise ValueError(f"YAML line {line_no}: flow collections are not supported")
    if value[0] in _YAML_PLAIN_FORBIDDEN_START:
        raise ValueError(f"YAML line {line_no}: unsupported plain scalar {value!r}")
    return value, start + len(value), None


def _yaml_sid(path, index=None):
    parts = [p.replace("~", "~0").replace("/", "~1") for p in path]
    base = "yaml:/" + "/".join(parts)
    if index is not None:
        base += f"[{index}]"
    return base


def _yaml_is_mapping(content):
    """True if content looks like 'key: value' / 'key:' (a mapping entry)."""
    try:
        _yaml_parse_key(content, 0)
        return True
    except ValueError:
        return False


def yaml_parse(text, opts):
    lines = text.splitlines(keepends=True)
    items = []
    # Each stack entry: indent of the key line that introduced the container
    # (-1 for the root), its path, kind ("map"/"list"/None = not yet known),
    # the indent its children use, keys seen, and the next list index.
    stack = [{"indent": -1, "path": (), "kind": None, "child_indent": None,
              "seen": set(), "next_index": 0}]
    for i, raw in enumerate(lines):
        line_no = i + 1
        body = raw.rstrip("\r\n")
        if not body.strip():
            continue
        if body.strip() in ("---", "..."):
            continue  # document start/end markers
        leading = body[:len(body) - len(body.lstrip())]
        if "\t" in leading:
            raise ValueError(f"YAML line {line_no}: tabs are not allowed for indentation")
        indent = len(leading)
        content = body[indent:]
        if content.startswith("#"):
            continue  # full-line comment
        while len(stack) > 1 and indent <= stack[-1]["indent"]:
            stack.pop()
        top = stack[-1]
        if top["child_indent"] is None:
            top["child_indent"] = indent
        elif indent != top["child_indent"]:
            raise ValueError(f"YAML line {line_no}: inconsistent indentation")
        is_list = content == "-" or content.startswith("- ")
        if top["kind"] is None:
            top["kind"] = "list" if is_list else "map"
        elif top["kind"] == "map" and is_list:
            raise ValueError(f"YAML line {line_no}: list item inside a mapping without a key")
        elif top["kind"] == "list" and not is_list:
            raise ValueError(f"YAML line {line_no}: mapping entry inside a list is not supported")
        if is_list:
            index = top["next_index"]
            top["next_index"] += 1
            rest = content[1:].lstrip(" ")
            if not rest:
                continue  # "-" alone: a null list item, no string to extract
            if _yaml_is_mapping(rest):
                raise ValueError(f"YAML line {line_no}: lists of mappings are not supported (lists of strings only)")
            start = len(content) - len(rest)
            value, end, quote = _yaml_parse_scalar(content, start, line_no)
            if has_text(value) and not SKIP_VALUE.match(value):
                items.append({"sid": _yaml_sid(top["path"], index), "original": value,
                              "line": i, "start": indent + start, "end": indent + end,
                              "quote": quote})
            continue
        key, rest = _yaml_parse_key(content, line_no)
        if key in top["seen"]:
            raise ValueError(f"YAML line {line_no}: duplicate key {key!r}")
        top["seen"].add(key)
        path = top["path"] + (key,)
        value_start = len(content) - len(rest.lstrip(" "))
        if not rest.strip() or rest.strip().startswith("#"):
            if not rest.strip():
                # No value on this line: a nested mapping/list follows.
                stack.append({"indent": indent, "path": path, "kind": None,
                              "child_indent": None, "seen": set(), "next_index": 0})
            continue  # "key: # comment" is a null value, not a container
        value, end, quote = _yaml_parse_scalar(content, value_start, line_no)
        if has_text(value) and not SKIP_VALUE.match(value):
            items.append({"sid": _yaml_sid(path), "original": value,
                          "line": i, "start": indent + value_start,
                          "end": indent + end, "quote": quote})
    ids = [it["sid"] for it in items]
    if len(ids) != len(set(ids)):
        raise ValueError("YAML path ID collision detected; extraction stopped.")
    return lines, items


def _yaml_double_escape(s):
    return (s.replace("\\", "\\\\").replace('"', '\\"')
             .replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t"))


def _yaml_plain_safe(s):
    """True if s can be written back as a plain YAML scalar and still be
    read as the same string (not a number/bool/null, no special syntax)."""
    if not s or s != s.strip():
        return False
    if s[0] in _YAML_PLAIN_FORBIDDEN_START:
        return False
    if s.lower() in _YAML_NONSTRING:
        return False
    if re.match(r"^-?(0|[0-9]+)(\.[0-9]+)?([eE][+-]?[0-9]+)?$", s):
        return False
    if ": " in s or s.endswith(":") or " #" in s:
        return False
    if "\n" in s or "\r" in s or "\t" in s:
        return False
    return True


def yaml_apply(text, opts, trans):
    lines, items = yaml_parse(text, opts)
    applied, skipped = 0, []
    for it in items:
        t = trans.get(it["sid"])
        if t is None:
            continue
        if not isinstance(t, str):
            raise TypeError(f"Translation for {it['sid']} must be a string.")
        if t == it["original"]:
            continue  # Unchanged: leave the line untouched (byte-stable).
        if it["quote"] == '"':
            new = '"' + _yaml_double_escape(t) + '"'
        elif it["quote"] == "'":
            if "\n" in t or "\r" in t or "\t" in t:
                new = '"' + _yaml_double_escape(t) + '"'
            else:
                new = "'" + t.replace("'", "''") + "'"
        else:  # plain scalar: keep it plain only when it stays a string
            new = t if _yaml_plain_safe(t) else '"' + _yaml_double_escape(t) + '"'
        line = lines[it["line"]]
        lines[it["line"]] = line[:it["start"]] + new + line[it["end"]:]
        applied += 1
    return "".join(lines), applied, skipped


def parse(adapter, text, opts):
    if adapter == "ini":
        return ini_parse(text, opts)[1]
    if adapter == "json":
        return json_parse(text, opts)[1]
    if adapter == "csv":
        return csv_parse(text, opts)[1]
    if adapter == "po":
        return po_parse(text, opts)[1]
    if adapter == "xml":
        return xml_parse(text, opts)[1]
    if adapter == "yaml":
        return yaml_parse(text, opts)[1]
    return txt_parse(text, opts)[1]


def apply(adapter, text, opts, trans):
    adapters = {"ini": ini_apply, "json": json_apply, "csv": csv_apply, "txt": txt_apply, "po": po_apply, "xml": xml_apply, "yaml": yaml_apply}
    if adapter not in adapters:
        raise ValueError(f"Unsupported adapter: {adapter}")
    return adapters[adapter](text, opts, trans)
