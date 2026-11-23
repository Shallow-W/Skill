#!/usr/bin/env python3
"""Build a weekly report .docx by cloning OOXML styles from a historical template."""

import argparse
import copy
import json
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Dict, Optional

from docx import Document
from lxml import etree

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
XML_NS = "http://www.w3.org/XML/1998/namespace"
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def qn(tag: str) -> str:
    return f"{{{W_NS}}}{tag}"


def find_latest_template(report_dir: Path) -> Path:
    candidates = [
        p for p in report_dir.glob("*.docx")
        if not p.name.startswith("~$")
    ]
    if not candidates:
        raise FileNotFoundError(f"No .docx templates found in {report_dir}")
    candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return candidates[0]


def extract_ppr_prototypes(body) -> Dict[str, etree._Element]:
    protos: Dict[str, etree._Element] = {}
    for p in body.findall(qn("p")):
        pPr = p.find(qn("pPr"))
        if pPr is None:
            continue
        pStyle = pPr.find(qn("pStyle"))
        jc = pPr.find(qn("jc"))
        if pStyle is not None:
            val = pStyle.get(qn("val"))
            if val == "2" and jc is not None and jc.get(qn("val")) == "center":
                protos.setdefault("title", copy.deepcopy(pPr))
            elif val == "2":
                protos.setdefault("h1", copy.deepcopy(pPr))
            elif val == "3":
                protos.setdefault("h2", copy.deepcopy(pPr))
            elif val == "4":
                has_keep_next_on = any(kn.get(qn("val")) is None for kn in pPr.findall(qn("keepNext")))
                if has_keep_next_on:
                    protos.setdefault("h3", copy.deepcopy(pPr))
                else:
                    protos.setdefault("plan_item", copy.deepcopy(pPr))
        else:
            protos.setdefault("body", copy.deepcopy(pPr))

    # Graceful fallbacks when an older template only had one variant of style 4 or lacked keepNext/keepLines
    if "h3" not in protos and "plan_item" in protos:
        h3 = copy.deepcopy(protos["plan_item"])
        etree.SubElement(h3, qn("keepNext"))
        protos["h3"] = h3
    if "plan_item" not in protos and "h3" in protos:
        pi = copy.deepcopy(protos["h3"])
        for kn in list(pi.findall(qn("keepNext"))):
            if kn.get(qn("val")) is None:
                pi.remove(kn)
        protos["plan_item"] = pi
    if "body" in protos:
        if not any(kl.get(qn("val")) is None for kl in protos["body"].findall(qn("keepLines"))):
            etree.SubElement(protos["body"], qn("keepLines"))

    missing = {"title", "h1", "h2", "h3", "body", "plan_item"} - set(protos.keys())
    if missing:
        raise RuntimeError(f"Template is missing required paragraph style prototypes: {sorted(missing)}")
    return protos


def strip_unreferenced_media(docx_path: Path) -> int:
    """Rewrite zip cleanly to drop word/media/* files unreferenced by document.xml."""
    with zipfile.ZipFile(docx_path, "r") as zin:
        names = zin.namelist()
        media_files = [n for n in names if n.startswith("word/media/")]
        if not media_files:
            return 0
        doc_xml = zin.read("word/document.xml")
        rels_path = "word/_rels/document.xml.rels"
        rels_xml = zin.read(rels_path) if rels_path in names else None

    doc_root = etree.fromstring(doc_xml)
    referenced_rids = set()
    for elem in doc_root.iter():
        for attr in (f"{{{R_NS}}}embed", f"{{{R_NS}}}link", f"{{{R_NS}}}id"):
            val = elem.get(attr)
            if val:
                referenced_rids.add(val)

    kept_media = set()
    updated_rels_bytes: Optional[bytes] = None
    if rels_xml is not None:
        rels_root = etree.fromstring(rels_xml)
        for rel in list(rels_root):
            target = rel.get("Target", "")
            rid = rel.get("Id", "")
            if target.startswith("media/"):
                full_target = f"word/{target}"
                if rid in referenced_rids:
                    kept_media.add(full_target)
                else:
                    rels_root.remove(rel)
        updated_rels_bytes = etree.tostring(rels_root, xml_declaration=True, encoding="UTF-8", standalone=True)

    removed = [m for m in media_files if m not in kept_media]
    if not removed:
        return 0

    tmp_fd, tmp_name = tempfile.mkstemp(suffix=".docx", dir=str(docx_path.parent))
    tmp_path = Path(tmp_name)
    try:
        with zipfile.ZipFile(docx_path, "r") as zin, zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                if item.filename in removed:
                    continue
                if item.filename == "word/_rels/document.xml.rels" and updated_rels_bytes is not None:
                    zout.writestr(item, updated_rels_bytes)
                else:
                    zout.writestr(item, zin.read(item.filename))
        tmp_path.replace(docx_path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
    return len(removed)


def build_report(template_path: Path, spec: dict, output_path: Path) -> None:
    doc = Document(str(template_path))
    body = doc.element.body
    protos = extract_ppr_prototypes(body)

    for child in list(body):
        if child.tag != qn("sectPr"):
            body.remove(child)

    sectPr = body.find(qn("sectPr"))

    def add_para(kind: str, text: str) -> None:
        p = etree.Element(qn("p"))
        p.append(copy.deepcopy(protos[kind]))
        r = etree.SubElement(p, qn("r"))
        t = etree.SubElement(r, qn("t"))
        t.set(f"{{{XML_NS}}}space", "preserve")
        t.text = text
        if sectPr is not None:
            sectPr.addprevious(p)
        else:
            body.append(p)

    add_para("title", spec["title"])
    add_para("h1", spec.get("work_heading", "一、本周工作"))

    for section in spec.get("sections", []):
        add_para("h2", section["project"])
        for item in section.get("items", []):
            add_para("h3", item["heading"])
            bodies = item["body"] if isinstance(item["body"], list) else [item["body"]]
            for para_text in bodies:
                add_para("body", para_text)

    plan_items = spec.get("next_week_plan", [])
    if plan_items:
        add_para("h1", spec.get("plan_heading", "二、下周计划"))
        for plan_text in plan_items:
            add_para("plan_item", plan_text)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(output_path))
    removed_media = strip_unreferenced_media(output_path)

    # Reopen and verify
    verify_doc = Document(str(output_path))
    total_chars = sum(len(p.text) for p in verify_doc.paragraphs)
    print(f"Saved: {output_path}")
    print(f"Template: {template_path}")
    print(f"Paragraphs: {len(verify_doc.paragraphs)}, Total chars: {total_chars}, Stripped stale media: {removed_media}")
    for idx, p in enumerate(verify_doc.paragraphs):
        pStyle = p._p.find(f"{qn('pPr')}/{qn('pStyle')}")
        sv = pStyle.get(qn("val")) if pStyle is not None else "body"
        print(f"  [{idx:02d}][style={sv}] {p.text}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--template", help="Path to a historical weekly report .docx template")
    parser.add_argument("--report-dir", help="Directory to auto-select the latest .docx template if --template is omitted")
    parser.add_argument("--spec", required=True, help="Path to JSON spec file, or '-' for stdin")
    parser.add_argument("--output", required=True, help="Output .docx path")
    args = parser.parse_args()

    if args.template:
        template_path = Path(args.template).expanduser()
    elif args.report_dir:
        template_path = find_latest_template(Path(args.report_dir).expanduser())
    else:
        parser.error("Provide either --template or --report-dir")

    if args.spec == "-":
        spec = json.load(sys.stdin)
    else:
        spec = json.loads(Path(args.spec).expanduser().read_text(encoding="utf-8"))

    build_report(template_path, spec, Path(args.output).expanduser())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
