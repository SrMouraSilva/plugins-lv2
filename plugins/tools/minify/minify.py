#!/usr/bin/env python3
# Copyright 2021-2026 Paulo Mateus
#
# SPDX-License-Identifier: Apache-2.0

"""
Makes the files of an INSTALLED bundle smaller: the TTLs and the modgui (JavaScript, CSS, HTML templates).

    python3 tools/minify/minify.py DESTDIR/usr/local/lib/lv2/<plugin>.lv2

The install targets of plugins/Makefile and tools/desktop/package.py run it on their copy of a bundle; the sources of
plugins/resources stay as they are written (the script refuses to touch them). The manual (modgui/manual.html) is left
alone: tools/manual/build_manual_html.py builds it already minified, with the functions of this file.

Only Python's standard library and rcssmin, vendored next to this file (Apache-2.0, see LICENSE.rcssmin), and no syntax
newer than Python 3.6: it runs inside the build of the MOD units (the Duo's builder has 3.6). Comments and white space
go, nothing is renamed or rewritten; the copyright lines at the top of a file are kept. JavaScript has a small tokenizer
of its own: the Python minifiers there are do not understand template literals inside template literals, which the
plugins use, and silently take spaces out of their text.
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True      # no __pycache__ in the sources of the package
import rcssmin  # noqa: E402

# The Python variant: the same output on every machine, whether or not a compiled one is installed
_cssmin = rcssmin._make_cssmin(python_only=True)

# The sources of the bundles: never minified in place
SOURCES = HERE.parent.parent / "resources"

# ASCII white space only: a non-breaking space is text
SPACES = re.compile(r"[ \t\r\n\f]+")
MUSTACHE = re.compile(r"\{\{\{.*?\}\}\}|\{\{.*?\}\}", re.S)
RAW_HTML = re.compile(r"(<(pre|textarea|script|style)\b.*?</\2\s*>)", re.S | re.I)
TTL_TOKEN = re.compile(
    r'(?P<keep>"""(?:\\.|"(?!"")|[^"\\])*"""|\'\'\'(?:\\.|\'(?!\'\')|[^\'\\])*\'\'\'|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\''
    r'|<[^<>"{}|^`\\\x00-\x20]*>)|(?P<comment>#[^\n]*)', re.S)


def notice(text: str) -> list:
    """The copyright and license lines of the comment at the top of a file, without the comment marks"""
    head = text.split("\n")[:15]
    lines = [line.strip().lstrip("/*#").rstrip("*/").strip() for line in head
             if re.match(r"\s*(//|/\*|\*|#).*(Copyright|SPDX-License-Identifier)", line)]
    return [line for line in lines if line]


JS_TOKEN = re.compile(
    r"""(?P<space>(?:\s|\ufeff|//[^\n\r\u2028\u2029]*|/\*.*?\*/)+)|(?P<string>"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')"""
    r"""|(?P<word>(?:[$\w]|[^\x00-\x7f\s\ufeff])+)|(?P<punct>\+\+|--|.)""", re.S)
JS_REGEX = re.compile(r"/(?![/*])(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\[\n])+/[a-z]*")
# The part of a template literal up to its end or to the next ${ (from its ` or from the } that closes a ${)
JS_TEMPLATE = re.compile(r"[`}](?:\\.|\$(?!\{)|[^`\\$])*(?:`|\$\{)", re.S)
# After these words a / starts a regular expression, not a division
JS_BEFORE_REGEX = {"return", "typeof", "instanceof", "in", "of", "new", "delete", "void", "throw", "case", "do", "else", "yield", "await"}


def js_tokens(text: str):
    """(kind, text) of every token; kind: space, string, template, regex, word or punct"""
    position, braces, last = 0, [], None
    while position < len(text):
        char = text[position]
        if char == "`" or (char == "}" and braces and braces[-1] == "template"):
            match = JS_TEMPLATE.match(text, position)
            if not match:
                raise ValueError("unterminated template literal at {}".format(position))
            if char == "}":
                braces.pop()
            if match.group(0).endswith("${"):
                braces.append("template")
            kind, token, position = "template", match.group(0), match.end()
        else:
            regex = None
            if char == "/" and (last is None or (last[0] == "punct" and last[1] not in (")", "]", "++", "--"))
                                or (last[0] == "word" and last[1] in JS_BEFORE_REGEX)
                                or (last[0] == "template" and last[1].endswith("${"))):
                regex = JS_REGEX.match(text, position)
            if regex:
                kind, token, position = "regex", regex.group(0), regex.end()
            else:
                match = JS_TOKEN.match(text, position)
                kind, token, position = match.lastgroup, match.group(0), match.end()
                if token == "{":
                    braces.append("block")
                elif token == "}" and braces:
                    braces.pop()
                elif token in ('"', "'"):
                    raise ValueError("unterminated string at {}".format(match.start()))
        if kind != "space":
            last = (kind, token)
        yield kind, token


def js(text: str) -> str:
    """
    Comments go and white space is cut down to what the language needs. A new line stays a new line, so that automatic
    semicolon insertion works as before, except where it cannot matter (after { ( [ , ; and before } ) ])
    """
    out, space, previous = [], None, None
    for kind, token in js_tokens(text):
        if kind == "space":
            space = token
            continue
        if space is not None and previous is not None:
            end, start = previous[1][-1], token[0]
            word = lambda c: c == "$" or c == "_" or c.isalnum() or ord(c) > 127
            if re.search(r"[\n\r\u2028\u2029]", space):
                if not ((previous[0] == "punct" and end in "{([,;") or (kind == "punct" and start in "})]")):
                    out.append("\n")
            elif ((word(end) or end == "\\") and (word(start) or start == "\\")) or end + start in ("++", "--", "//", "/*", "<!") \
                    or (previous[0] == "regex" and word(start)) or (end.isdigit() and start == "."):
                out.append(" ")
        out.append(token)
        space, previous = None, (kind, token)
    kept = notice(text)
    return ("/* {} */\n".format(" | ".join(kept)) if kept else "") + "".join(out)


def css(text: str) -> str:
    """CSS, also when it is a Mustache template ({{{ns}}} and friends are kept where they are)"""
    kept, tags = notice(text), []

    def hide(match):
        tags.append(match.group(0))
        return "__mustache{}__".format(len(tags) - 1)

    out = _cssmin(MUSTACHE.sub(hide, text))
    out = re.sub(r"__mustache(\d+)__", lambda m: tags[int(m.group(1))], out)
    return ("/* {} */\n".format(" | ".join(kept)) if kept else "") + out


def html(text: str) -> str:
    """
    HTML and the HTML templates of a modgui: comments go and every run of white space becomes one character (a new line
    when it had one), which a browser shows the same way. <pre>, <textarea>, <script> and <style> are left as they are
    """
    parts = RAW_HTML.split(text)
    out = []
    # split() gives [text, block, tag name, text, block, tag name, ...]
    for index in range(0, len(parts), 3):
        piece = re.sub(r"<!--(?!\[if).*?-->", "", parts[index], flags=re.S)
        out.append(SPACES.sub(lambda m: "\n" if "\n" in m.group(0) else " ", piece))
        if index + 1 < len(parts):
            out.append(parts[index + 1])
    return "".join(out).strip()


def ttl(text: str) -> str:
    """Turtle: comments, indentation and empty lines go; strings and IRIs are copied byte for byte"""
    kept = notice(text)
    out, plain, position = [], [], 0

    def flush():
        chunk = "".join(plain)
        chunk = re.sub(r"[ \t\r]*\n[ \t\r\n]*", "\n", chunk)
        out.append(re.sub(r"[ \t]+", " ", chunk))
        del plain[:]

    for match in TTL_TOKEN.finditer(text):
        plain.append(text[position:match.start()])
        position = match.end()
        if match.group("keep") is not None:
            flush()
            out.append(match.group("keep"))
    plain.append(text[position:])
    flush()
    body = "".join(out).strip() + "\n"
    return "".join("# {}\n".format(line) for line in kept) + body


MODGUI = {".js": js, ".css": css, ".html": html}


def bundle(directory) -> tuple:
    """Minifies an installed bundle in place; returns (bytes before, bytes after)"""
    directory = Path(directory).resolve()
    if directory == SOURCES or SOURCES in directory.parents:
        raise SystemExit("{}: these are the sources; minify an installed copy of the bundle".format(directory))
    if not (directory / "manifest.ttl").is_file():
        raise SystemExit("{}: not a bundle (no manifest.ttl)".format(directory))

    jobs = [(path, ttl) for path in sorted(directory.glob("*.ttl"))]
    jobs += [(path, MODGUI[path.suffix]) for path in sorted((directory / "modgui").glob("*"))
             if path.suffix in MODGUI and path.name != "manual.html"]

    # Everything is computed before anything is written: a failure leaves the bundle as it was
    results = [(path, path.read_bytes(), function(path.read_text(encoding="utf-8")).encode("utf-8")) for path, function in jobs]
    before = after = 0
    for path, old, new in results:
        before += len(old)
        after += min(len(old), len(new))
        if len(new) < len(old):
            path.write_bytes(new)
    return before, after


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    for argument in sys.argv[1:]:
        old, new = bundle(argument)
        print("minified {}: {} -> {} bytes".format(Path(argument).name, old, new))
