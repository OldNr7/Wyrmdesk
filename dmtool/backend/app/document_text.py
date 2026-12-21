"""Documents as Markdown lines and back: what an import reads (.docx, .odt) and the .docx of the examples.

Headings, bold, italics, lists and tables are kept, because the readers go by them (monster_import.py,
document_import.py) and the library shows its texts as Markdown. Only the standard library: a document
is a ZIP with XML in it.
"""
import re
import zipfile
from io import BytesIO
from xml.etree import ElementTree
from xml.sax.saxutils import escape

MAX_XML = 40 * 1024 * 1024  # unpacked; a book's text is a few MB

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"  # the same text box again
_OFFICE = "urn:oasis:names:tc:opendocument:xmlns:"
_TEXT, _TABLE, _STYLE, _FO, _DRAW, _OFF = (
    f"{{{_OFFICE}{name}}}" for name in ("text:1.0", "table:1.0", "style:1.0", "xsl-fo-compatible:1.0", "drawing:1.0", "office:1.0"))


def read(data: bytes, filename: str) -> str:
    """The document as Markdown. Raises ValueError (or a ZIP/XML error) if it is none."""
    with zipfile.ZipFile(BytesIO(data)) as z:
        return _odt(z) if filename.lower().endswith(".odt") else _docx(z)


def _xml(z: zipfile.ZipFile, name: str, required: bool = True):
    try:
        info = z.getinfo(name)
    except KeyError:
        if required:
            raise ValueError(f"{name} is missing")
        return None
    if info.file_size > MAX_XML:
        raise ValueError(f"{name} is too large")
    return ElementTree.fromstring(z.read(name))


# ---------- the pieces both formats share ----------
# A block is (kind, text): kind "h1".."h6", "p", "li" or "table" (text: rows of cells).

def _inline(runs: list[tuple[str, bool, bool]]) -> str:
    """Runs (text, bold, italic) as Markdown; neighbours of the same look become one."""
    merged: list[list] = []
    for text, bold, italic in runs:
        if not text:
            continue
        if merged and (not text.strip() or merged[-1][1:] == [bold, italic]):
            merged[-1][0] += text
        else:
            merged.append([text, bold, italic])
    out = ""
    for text, bold, italic in merged:
        mark = "*" * (2 * bold + italic)
        for i, line in enumerate(text.split("\n")):
            core = line.strip()
            if mark and core:
                # The marks stand at the words, not at the space around them.
                line = line.replace(core, f"{mark}{core}{mark}", 1)
            out += ("\n" if i else "") + line
    lines = [re.sub(r"[ \t ]+", " ", ln).strip() for ln in out.split("\n")]
    return "\n".join(ln for ln in lines if ln)


def _table(rows: list[list[list[tuple]]]) -> list[tuple]:
    """rows of cells of blocks. A table of short cells stays one; a box or a layout made with a table is
    just its texts."""
    rows = [r for r in rows if any(r)]
    if any(len(cell) > 1 or any(kind == "table" for kind, _ in cell) for r in rows for cell in r) or all(len(r) < 2 for r in rows):
        return [block for r in rows for cell in r for block in cell]
    return [("table", [[cell[0][1].replace("\n", " ").replace("|", "/") if cell else "" for cell in r] for r in rows])]


def _markdown(blocks: list[tuple]) -> str:
    out: list[str] = []
    before = None
    for kind, text in blocks:
        if not text:
            continue
        if out and not (kind == before == "li"):
            out.append("")
        if kind == "table":
            width = max(len(r) for r in text)
            rows = ["| " + " | ".join(r + [""] * (width - len(r))) + " |" for r in text]
            out += [rows[0], "|" + " --- |" * width, *rows[1:]]
        elif kind == "li":
            out.append("- " + text.replace("\n", " "))
        elif kind[0] == "h":
            out.append("#" * int(kind[1]) + " " + re.sub(r"\*+", "", text).replace("\n", " "))
        else:
            out.append(text)
        before = kind
    return "\n".join(out)


# ---------- .docx ----------

def _on(el) -> bool:
    """A switch such as <w:b/>: on unless it says otherwise."""
    return el is not None and el.get(_W + "val", "1") not in ("0", "false", "off")


def _docx_styles(root) -> dict[str, dict]:
    """Style id -> {level (heading), bold, italic, list}, with what it takes from the style it is based on."""
    raw = {}
    for s in root.iter(_W + "style") if root is not None else ():
        name = s.find(_W + "name")
        ppr, rpr = s.find(_W + "pPr"), s.find(_W + "rPr")
        own: dict = {}
        label = (name.get(_W + "val") if name is not None else "").lower()
        m = re.match(r"(?:heading|überschrift) (\d)", label)
        outline = ppr.find(_W + "outlineLvl") if ppr is not None else None
        if m:
            own["level"] = int(m.group(1))
        elif label in ("title", "titel"):
            own["level"] = 1
        elif outline is not None:
            own["level"] = int(outline.get(_W + "val", "9")) + 1
        if ppr is not None and ppr.find(_W + "numPr") is not None:
            own["list"] = True
        for key, tag in (("bold", "b"), ("italic", "i")):
            el = rpr.find(_W + tag) if rpr is not None else None
            if el is not None:
                own[key] = _on(el)
        based = s.find(_W + "basedOn")
        raw[s.get(_W + "styleId")] = (own, based.get(_W + "val") if based is not None else None)

    def full(sid, depth=0) -> dict:
        own, based = raw.get(sid, ({}, None))
        return {**(full(based, depth + 1) if based and depth < 12 else {}), **own}
    return {sid: full(sid) for sid in raw}


def _docx(z: zipfile.ZipFile) -> str:
    styles = _docx_styles(_xml(z, "word/styles.xml", required=False))
    body = _xml(z, "word/document.xml").find(_W + "body")
    if body is None:
        raise ValueError("no body")

    def style_of(props, tag) -> dict:
        el = props.find(_W + tag) if props is not None else None
        return styles.get(el.get(_W + "val"), {}) if el is not None else {}

    def runs(el, out: list, boxes: list) -> None:
        for child in el:
            if child.tag == _W + "r":
                rpr = child.find(_W + "rPr")
                look = style_of(rpr, "rStyle")
                bold, italic = (_on(rpr.find(_W + tag)) if rpr is not None and rpr.find(_W + tag) is not None else look.get(key, False)
                                for tag, key in (("b", "bold"), ("i", "italic")))
                for part in child:
                    if part.tag == _W + "t":
                        out.append((part.text or "", bold, italic))
                    elif part.tag == _W + "tab":
                        out.append((" ", bold, italic))
                    elif part.tag in (_W + "br", _W + "cr"):
                        out.append(("\n", bold, italic))
                    elif part.tag == _W + "noBreakHyphen":
                        out.append(("-", bold, italic))
                    else:
                        find_boxes(part, boxes)
            elif child.tag not in (_W + "pPr", _FALLBACK, _W + "del"):
                runs(child, out, boxes)

    def find_boxes(el, boxes: list) -> None:
        if el.tag == _FALLBACK:
            return
        if el.tag == _W + "txbxContent":
            boxes.append(el)
            return
        for child in el:
            find_boxes(child, boxes)

    def blocks(el) -> list[tuple]:
        out: list[tuple] = []
        for child in el:
            if child.tag == _W + "p":
                ppr = child.find(_W + "pPr")
                style = style_of(ppr, "pStyle")
                found: list = []
                boxes: list = []
                runs(child, found, boxes)
                text = _inline(found)
                level = style.get("level", 0)
                if 1 <= level <= 6:
                    out.append((f"h{level}", text))
                elif style.get("list") or (ppr is not None and ppr.find(_W + "numPr") is not None):
                    out.append(("li", text))
                else:
                    out.append(("p", text))
                for box in boxes:
                    out += blocks(box)
            elif child.tag == _W + "tbl":
                out += _table([[[b for b in blocks(cell) if b[1]] for cell in row.findall(_W + "tc")] for row in child.iter(_W + "tr")])
            elif child.tag not in (_W + "sectPr", _W + "tcPr", _FALLBACK):
                out += blocks(child)  # content controls and the like
        return out
    return _markdown(blocks(body))


# ---------- .odt ----------

def _odt(z: zipfile.ZipFile) -> str:
    content = _xml(z, "content.xml")
    raw = {}
    for root in (_xml(z, "styles.xml", required=False), content):
        for s in root.iter(_STYLE + "style") if root is not None else ():
            props = s.find(_STYLE + "text-properties")
            own = {}
            if props is not None:
                weight, slant = props.get(_FO + "font-weight"), props.get(_FO + "font-style")
                if weight:
                    own["bold"] = weight == "bold" or weight.isdigit() and int(weight) >= 600
                if slant:
                    own["italic"] = slant in ("italic", "oblique")
            raw[s.get(_STYLE + "name")] = (own, s.get(_STYLE + "parent-style-name"))

    def look(name, depth=0) -> dict:
        own, parent = raw.get(name, ({}, None))
        return {**(look(parent, depth + 1) if parent and depth < 12 else {}), **own}

    body = content.find(f"{_OFF}body/{_OFF}text")
    if body is None:
        raise ValueError("no text")

    def runs(el, bold: bool, italic: bool, out: list, boxes: list) -> None:
        out.append((re.sub(r"\s+", " ", el.text or ""), bold, italic))
        for child in el:
            if child.tag == _TEXT + "s":
                out.append((" ", bold, italic))
            elif child.tag == _TEXT + "tab":
                out.append((" ", bold, italic))
            elif child.tag == _TEXT + "line-break":
                out.append(("\n", bold, italic))
            elif child.tag == _DRAW + "text-box":
                boxes.append(child)
            elif child.tag not in (_OFF + "annotation", _TEXT + "note"):
                own = look(child.get(_TEXT + "style-name")) if child.tag == _TEXT + "span" else {}
                runs(child, own.get("bold", bold), own.get("italic", italic), out, boxes)
            out.append((re.sub(r"\s+", " ", child.tail or ""), bold, italic))

    def blocks(el, kind: str = "p") -> list[tuple]:
        out: list[tuple] = []
        for child in el:
            if child.tag in (_TEXT + "p", _TEXT + "h"):
                found: list = []
                boxes: list = []
                own = look(child.get(_TEXT + "style-name"))
                runs(child, own.get("bold", False), own.get("italic", False), found, boxes)
                level = int(child.get(_TEXT + "outline-level", "1")) if child.tag == _TEXT + "h" else 0
                out.append((f"h{min(level, 6)}" if level else kind, _inline(found)))
                for box in boxes:
                    out += blocks(box)
            elif child.tag == _TABLE + "table":
                rows = [r for r in child.iter(_TABLE + "table-row")]
                out += _table([[[b for b in blocks(cell) if b[1]] for cell in r.findall(_TABLE + "table-cell")] for r in rows])
            elif child.tag not in (_TEXT + "tracked-changes", _OFF + "forms", _OFF + "annotation"):
                out += blocks(child, "li" if child.tag == _TEXT + "list" else kind)
        return out
    return _markdown(blocks(body))


# ---------- writing a .docx ----------

_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/><Override PartName="/word/numbering.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"/></Types>"""
_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>"""
_DOC_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/numbering" Target="numbering.xml"/></Relationships>"""
_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
_NUMBERING = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:numbering {_NS}><w:abstractNum w:abstractNumId="0"><w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="•"/><w:lvlJc w:val="left"/><w:pPr><w:ind w:left="420" w:hanging="280"/></w:pPr></w:lvl></w:abstractNum><w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num></w:numbering>"""


def _styles_xml() -> str:
    heading = "".join(
        f'<w:style w:type="paragraph" w:styleId="Heading{n}"><w:name w:val="heading {n}"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/>'
        f'<w:qFormat/><w:pPr><w:keepNext/><w:spacing w:before="{before}" w:after="80"/><w:outlineLvl w:val="{n - 1}"/></w:pPr>'
        f'<w:rPr><w:b/><w:color w:val="7A2A1E"/><w:sz w:val="{size}"/></w:rPr></w:style>'
        for n, size, before in ((1, 36, 240), (2, 28, 320), (3, 24, 200)))
    return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:styles {_NS}><w:docDefaults><w:rPrDefault><w:rPr>'
            '<w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/><w:sz w:val="22"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr>'
            '<w:spacing w:after="80"/></w:pPr></w:pPrDefault></w:docDefaults>'
            '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>'
            f'{heading}</w:styles>')


def _runs_xml(text: str) -> str:
    out = ""
    for part in re.split(r"(\*\*.+?\*\*|\*[^*]+\*)", text):
        if not part:
            continue
        bold, italic = part.startswith("**"), part.startswith("*") and not part.startswith("**")
        look = "<w:b/>" if bold else "<w:i/>" if italic else ""
        words = part.strip("*") if look else part
        out += f'<w:r>{f"<w:rPr>{look}</w:rPr>" if look else ""}<w:t xml:space="preserve">{escape(words)}</w:t></w:r>'
    return out


def write_docx(markdown: str) -> bytes:
    """Headings, bold, italics and lists as a Word document (the examples of an import)."""
    paragraphs = ""
    for line in markdown.splitlines():
        if not line.strip():
            continue
        m = re.match(r"(#{1,3}) (.+)", line)
        props = ""
        if m:
            props, line = f'<w:pStyle w:val="Heading{len(m.group(1))}"/>', m.group(2)
        elif line.startswith("- "):
            props, line = '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr>', line[2:]
        paragraphs += f'<w:p>{f"<w:pPr>{props}</w:pPr>" if props else ""}{_runs_xml(line)}</w:p>'
    document = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:document {_NS}><w:body>{paragraphs}<w:sectPr>'
                '<w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134" '
                'w:header="567" w:footer="567" w:gutter="0"/></w:sectPr></w:body></w:document>')
    out = BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in (("[Content_Types].xml", _TYPES), ("_rels/.rels", _RELS), ("word/document.xml", document),
                           ("word/styles.xml", _styles_xml()), ("word/numbering.xml", _NUMBERING),
                           ("word/_rels/document.xml.rels", _DOC_RELS)):
            z.writestr(name, text)
    return out.getvalue()
