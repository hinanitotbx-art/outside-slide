"""Text/notes/image extraction from PPTX and PDF. Slide = {n, text, notes, images:int}."""
import io
class BadFile(Exception): pass
def extract(name, data):
    low = name.lower()
    if low.endswith(".pptx"): return "pptx", _pptx(data)
    if low.endswith(".pdf"): return "pdf", _pdf(data)
    raise BadFile("סוגי קבצים נתמכים: PPTX או PDF")
def _pptx(data):
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    try: prs = Presentation(io.BytesIO(data))
    except Exception: raise BadFile("לא הצלחתי לקרוא את קובץ ה-PPTX. ייתכן שהוא פגום או מוגן בסיסמה")
    out = []
    for i, s in enumerate(prs.slides, 1):
        texts, imgs = [], 0
        def walk(shapes):
            nonlocal imgs
            for sh in shapes:
                if sh.shape_type == MSO_SHAPE_TYPE.GROUP: walk(sh.shapes)
                elif sh.shape_type == MSO_SHAPE_TYPE.PICTURE: imgs += 1
                if getattr(sh, "has_text_frame", False) and sh.has_text_frame: texts.append(sh.text_frame.text)
                if getattr(sh, "has_table", False) and sh.has_table:
                    for r in sh.table.rows: texts.append(" | ".join(c.text for c in r.cells))
        walk(s.shapes)
        notes = s.notes_slide.notes_text_frame.text if s.has_notes_slide else ""
        out.append({"n": i, "text": "\n".join(t for t in texts if t.strip()), "notes": notes, "images": imgs})
    if not out: raise BadFile("המצגת ריקה")
    return out
def _pdf(data):
    import pymupdf
    try: doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception: raise BadFile("לא הצלחתי לקרוא את קובץ ה-PDF")
    if doc.needs_pass: raise BadFile("ה-PDF מוגן בסיסמה")
    return [{"n": i, "text": p.get_text(), "notes": "", "images": len(p.get_images())} for i, p in enumerate(doc, 1)]

def render_images(kind, data, max_pages=40, width=1100):
    """JPEG bytes per page for vision. PPTX is converted to PDF with LibreOffice when available."""
    import pymupdf, subprocess, tempfile, os
    if kind == "pptx":
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "d.pptx"); open(src, "wb").write(data)
            try: subprocess.run(["soffice", "--headless", "--convert-to", "pdf", "--outdir", d, src], check=True, timeout=90, capture_output=True)
            except Exception: return []
            data = open(os.path.join(d, "d.pdf"), "rb").read()
    doc = pymupdf.open(stream=data, filetype="pdf"); out = []
    for i, p in enumerate(doc, 1):
        if i > max_pages: break
        z = width / p.rect.width
        out.append((i, p.get_pixmap(matrix=pymupdf.Matrix(z, z)).tobytes("jpeg", jpg_quality=70)))
    return out
