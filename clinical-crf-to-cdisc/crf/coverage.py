"""Independent DOCX inventory and Registry coverage checks. No parser imports."""
from collections import Counter
from hashlib import sha256
from io import BytesIO
import re
from zipfile import ZipFile, BadZipFile

from lxml import etree

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
SIGNAL = re.compile(r"[_＿]{2}|[？?□○◯☐☑●◎■]|YYYY|[:：]$", re.I)


def _inventory(blob):
    xml = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)
    with ZipFile(BytesIO(blob)) as archive:
        root = etree.fromstring(archive.read("word/document.xml"), xml)
    body = root.find(W+"body")
    if body is None:
        raise ValueError("Missing body")
    tree = root.getroottree()
    for node in body.iter(W+"tbl", W+"p"):
        path = tree.getpath(node)
        if node.tag == W+"tbl":
            yield path, None, False
            continue
        parts = []
        for el in node.iter(W+"t", W+"tab", W+"br"):
            if next(el.iterancestors(W+"p")) is node:
                parts.append((el.text or "") if el.tag == W+"t" else " ")
        text = "".join(parts).strip()
        cell = node.getparent()
        blank = False
        if cell.tag == W+"tc" and not text and len(cell.findall(W+"p")) == 1:
            row = cell.getparent()
            blank = (row.find(W+"tc") is not cell and
                     row.getparent().find(W+"tr") is not row and
                     cell.find(W+"tcPr/"+W+"vMerge") is None and
                     cell.find(W+"tbl") is None)
        yield path, text, blank


def check_coverage(data, files):
    """Return discrepancies, with the source document ID and original XPath in location."""
    issues = []

    def flag(code, location, severity="ERROR"):
        issues.append(dict(code=code, location=location, severity=severity))

    supplied = {}
    for name, blob in files:
        key = name, sha256(blob).hexdigest()
        if key in supplied:
            flag("DUPLICATE_INPUT", name)
        supplied[key] = blob
    inventory = {}
    documents = {}
    for source in data["sources"]:
        doc = source["document"]
        key = source["source_file"], source["sha256"]
        if doc in documents:
            flag("DUPLICATE_SOURCE_ID", doc)
            continue
        documents[doc] = key
        blob = supplied.pop(key, None)
        if blob is None:
            flag("SOURCE_MISSING_OR_CHANGED", doc)
            continue
        try:
            for path, text, blank in _inventory(blob):
                inventory[doc+"#"+path] = (text, blank)
        except (BadZipFile, ValueError, KeyError, RuntimeError, etree.XMLSyntaxError, OSError):
            flag("UNREADABLE_DOCX", doc)
    for name, _ in supplied:
        flag("UNREGISTERED_INPUT", name)
    if not documents:
        flag("EMPTY_MANIFEST", "sources")

    blocks = {}
    for b in data["blocks"]:
        if b["type"] == "source":
            continue
        loc = b["location"]
        if loc in blocks:
            flag("DUPLICATE_BLOCK", loc)
        blocks[loc] = b
        if loc not in inventory:
            flag("EXTRA_BLOCK", loc)
        elif inventory[loc][0] != b.get("text"):
            flag("BLOCK_TEXT_CHANGED", loc)
    assigned = set()
    referenced = set()
    counts = Counter()
    for row in data["rows"]:
        loc = row["LOCATION"]
        doc = row.get("SOURCE_DOCUMENT")
        if (loc not in inventory or inventory[loc][0] is None or
                documents.get(doc) != (row.get("SOURCE_FILE"), row.get("SOURCE_SHA256")) or
                loc != f"{doc}#{row.get('SOURCE_XPATH')}"):
            flag("INVALID_ORIGIN", loc)
            continue
        if loc in assigned:
            flag("DUPLICATE_OCCURRENCE", loc)
        assigned.add(loc)
        counts[doc] += 1
        if row.get("DP_ID") not in data["points"]:
            flag("UNKNOWN_POINT", loc)
        for ref in [row.get(k) for k in ("HEADER_LOCATION", "LABEL_LOCATION",
                     "INSTRUCTION_LOCATION", "PARENT_LOCATION")] + blocks.get(loc, {}).get("linked", []):
            if not ref:
                continue
            if not ref.startswith(doc+"#") or ref not in inventory:
                flag("INVALID_CONTEXT", loc)
            else:
                referenced.add(ref)
    for doc in documents:
        if not counts[doc]:
            flag("NO_CAPTURE_ROWS", doc)
    for loc, (text, blank) in inventory.items():
        if loc not in blocks:
            flag("MISSING_BLOCK", loc)
        elif loc not in assigned and text is not None:
            if blocks[loc].get("context", {}).get("LAYOUT_TYPE"):
                flag("MISSING_OCCURRENCE", loc)
            elif loc not in referenced and (blank or SIGNAL.search(text)):
                flag("UNACCOUNTED_INPUT", loc, "WARNING")
    return issues
