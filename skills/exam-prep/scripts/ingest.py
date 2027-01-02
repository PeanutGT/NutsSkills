#!/usr/bin/env python3
"""exam-prep ingest: read every source file once, cheaply.

For each input it extracts the text layer page by page and decides which pages actually need to be
*looked at* (scanned pages, garbled formulas, figures, photos). Only those pages are rendered — at low
resolution and packed several to an image — so the model spends image tokens where text extraction fails,
not on every page.

Usage:
    python ingest.py slides.pdf ch3.pptx notes.jpg exam2025.pdf --out ingest/
    python ingest.py "textbook.pdf:120-180,201-230" --out ingest/     only these PDF pages (PDF numbering, not printed)

A PDF longer than --book-pages (a whole textbook) is not extracted when no pages are given: the report points to its
bookmarks with page ranges instead, so the scope can be chosen first and only those chapters read with "file.pdf:a-b".

Writes into --out:
    report.md              what was found, which pages to view, and what to read next   <- read this first
    text/<file>.txt        extracted text with "=== <file> p.N ===" page markers
    text/<file>-outline.md table of contents of a whole book (instead of its text)
    sheets/<file>-K.png    contact sheets of the pages that need viewing (2x2 slides or 2x1 portrait pages)

Supported: .pdf .pptx .docx .ppt .doc .md .txt .png .jpg .jpeg .webp .heic(if Pillow can open it).
Needs: poppler (pdftotext, pdftoppm) for PDFs; python-pptx for .pptx; LibreOffice for .ppt and .doc; Pillow for images and sheets.
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from local_paths import LABEL_FONTS, SOFFICE_PATHS

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # pragma: no cover
    sys.exit("Pillow is required: pip install --break-system-packages pillow")

SHEET_MAX = 1568  # long side of a contact sheet; larger images get downscaled by the model anyway
DOC_KINDS = {"pdf", "pptx", "ppt", "docx", "doc"}
IMG_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".heic", ".heif"}
MATH_ALNUM = re.compile(r"[\U0001D400-\U0001D7FF]")  # 𝐴 𝜆 … : math italic letters from PDF formulas
MATH_SYM = re.compile(r"[∑∏∫√∞≤≥≠≈±∓×÷∂∇λμσθπαβγδεΣΠΔ⁻¹²³ᵀ→⇒⇔∈∉⊂⊆∪∩]")


@dataclass
class Page:
    n: int
    text: str
    reasons: list[str] = field(default_factory=list)


@dataclass
class Source:
    path: Path
    kind: str
    pages: list[Page] = field(default_factory=list)
    note: str = ""
    render_pdf: Path | None = None  # PDF used to render pages that need viewing
    wanted: list[int] | None = None  # pages asked for with "file.pdf:a-b"; None = all
    spec: str = ""                  # those pages as written, for the report
    outline: str = ""               # set instead of pages for a whole book
    pages_total: int = 0            # page count of that book
    image: Path | None = None       # for photos


# ----------------------------------------------------------------------------- heuristics
def visual_reasons(text: str, has_images: bool = False) -> list[str]:
    """Why a page's text layer is not enough on its own."""
    t = text.strip()
    reasons = []
    chars = len(re.sub(r"\s", "", t))
    if chars < 40:
        reasons.append("幾乎沒有文字（掃描頁或純圖）")
    lines = [l for l in t.splitlines() if l.strip()]
    if lines:
        frag = sum(1 for l in lines if len(l.strip()) <= 3) / len(lines)
        if frag > 0.3 and len(lines) >= 6:
            reasons.append("文字破碎（多半是公式或矩陣被拆開）")
    if len(MATH_ALNUM.findall(t)) >= 3:
        reasons.append("含 PDF 公式字元（公式結構可能遺失）")
    elif len(MATH_SYM.findall(t)) >= 8 and chars < 600:
        reasons.append("公式密集")
    if has_images and chars < 300:
        reasons.append("有圖片且文字少（圖表或示意圖）")
    return reasons


def run(cmd: list[str]) -> str:
    # poppler and pandoc write UTF-8; without an explicit encoding Windows would decode with the locale (e.g. cp950)
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=True).stdout


def poppler(tool: str) -> str:
    """Path to a poppler tool. Git for Windows puts xpdf's pdftotext first on PATH; xpdf drops CJK text and
    mangles math symbols, so take the copy next to pdfinfo (which Git does not ship) when there is one."""
    info = shutil.which("pdfinfo")
    path = (shutil.which(tool, path=str(Path(info).parent)) if info else None) or shutil.which(tool)
    if not path:
        raise RuntimeError(f"找不到 {tool}，請安裝 poppler（執行 setup.py --check 看安裝方式）")
    return path


def find_soffice() -> str | None:
    return shutil.which("soffice") or next((p for p in SOFFICE_PATHS if Path(p).exists()), None)


def convert_office(path: Path, target: str, work: Path) -> Path:
    """Convert an Office file with LibreOffice; raises RuntimeError with advice for the report."""
    soffice = find_soffice()
    if not soffice:
        raise RuntimeError(f"需要 LibreOffice 才能讀 {path.suffix}；請安裝，或請使用者用 Office 另存成 PDF 或新格式（.pptx／.docx）")
    subprocess.run([soffice, "--headless", "--convert-to", target, "--outdir", str(work), str(path)], capture_output=True)
    out = work / f"{path.stem}.{target}"
    if not out.exists():
        raise RuntimeError(f"LibreOffice 無法轉換 {path.name}（正開著 LibreOffice 時先關掉再試）；或請使用者另存成 PDF")
    return out


# ----------------------------------------------------------------------------- readers
def pdf_pages_with_images(pdf: Path, first: int, last: int) -> set[int]:
    try:  # only the pages being read: listing a whole textbook takes ~20 s
        out = run([poppler("pdfimages"), "-list", "-f", str(first), "-l", str(last), str(pdf)])
    except (RuntimeError, subprocess.CalledProcessError):
        return set()
    pages = set()
    for line in out.splitlines()[2:]:
        parts = line.split()
        if parts and parts[0].isdigit():
            w, h = (int(parts[3]), int(parts[4])) if len(parts) > 4 and parts[3].isdigit() else (0, 0)
            if w * h >= 150 * 150:  # ignore logos / bullets
                pages.add(int(parts[0]))
    return pages


def page_runs(pages: list[int], size: int) -> list[tuple[int, int]]:
    """Consecutive pages grouped into (first, last) runs of at most `size`, so each poppler call opens the file once."""
    runs, start = [], pages[0]
    for a, b in zip(pages, pages[1:] + [None]):
        if b != a + 1 or a - start >= size - 1:
            runs.append((start, a))
            start = b
    return runs


def pdf_pages_with_drawings(pdf: Path, pages: list[int]) -> set[int]:
    """Pages with vector figures (circuit diagrams, plots, block diagrams). These have a full text layer and no
    images, so the other checks pass them as text-only although the figure is the point of the page.
    Counts the stroked paths each page draws (lines, wires, outlined boxes), leaving out glyphs, clip paths and
    fills: a highlighted word is a filled box, a wire is a stroke. A path drawn at the same spot on more than half
    the pages is the slide template; real templates stroke at most 5 paths, so at most 5 are discounted per page
    (a worksheet repeating one circuit on every page keeps it). Tuned on a circuits textbook, logic-design, Java
    and business slides: pages with figures have 6+ such paths (a small circuit about 7), text pages 0-3."""
    # One page per pdftocairo call: its multi-page SVG drops the content of some pages (e.g. PDFs printed by Chrome)
    if not pages:
        return set()
    try:
        tool = poppler("pdftocairo")
    except RuntimeError:
        return set()
    noise = re.compile(r'<g id="glyph[^"]*">.*?</g>|<symbol[^>]*>.*?</symbol>|<clipPath[^>]*>.*?</clipPath>', re.S)
    shape = re.compile(r'\b(?:d|transform)="([^"]*)"')

    def stroked_paths(pg: int, tmp: str) -> tuple[int, list[str]]:
        out = Path(tmp) / f"p{pg}.svg"
        r = subprocess.run([tool, "-svg", "-f", str(pg), "-l", str(pg), str(pdf), str(out)], capture_output=True)
        if r.returncode or not out.exists():
            return pg, []
        svg = noise.sub("", out.read_text(encoding="utf-8", errors="replace"))
        out.unlink()
        return pg, ["|".join(shape.findall(attrs)) for attrs in re.findall(r"<path\b([^>]*)>", svg)
                    if re.search(r'stroke="(?!none)', attrs)]

    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(8) as pool:
        drawn = dict(pool.map(lambda pg: stroked_paths(pg, tmp), pages))
    on_pages = Counter(p for paths in drawn.values() for p in set(paths))
    template = {p for p, k in on_pages.items() if len(drawn) >= 4 and k > len(drawn) / 2}
    flagged = set()
    for pg, paths in drawn.items():
        on_template = sum(p in template for p in paths)
        if len(paths) - min(on_template, 5) >= 6:
            flagged.add(pg)
    return flagged


def pdf_outline(pdf: Path, n: int) -> str:
    """Bookmarks as a Markdown table with each heading's page range; without bookmarks, the text of the first
    pages, where the printed table of contents usually is."""
    try:
        xml = run([poppler("pdftohtml"), "-xml", "-i", "-q", "-f", "1", "-l", "1", "-stdout", str(pdf)])
        root = ET.fromstring(re.sub(r"<!DOCTYPE[^>]*>", "", xml))
    except (RuntimeError, subprocess.CalledProcessError, ET.ParseError):
        root = None
    items: list[tuple[int, int, str]] = []  # (level, page, title)

    def walk(node, level):
        for child in node:
            if child.tag == "item" and child.get("page", "").isdigit():
                items.append((level, int(child.get("page")), " ".join((child.text or "").split())))
            elif child.tag == "outline":
                walk(child, level + 1)

    outline = root.find("outline") if root is not None else None
    if outline is not None:
        walk(outline, 1)
    if not items:
        first = min(n, 30)
        text = run([poppler("pdftotext"), "-enc", "UTF-8", "-layout", "-f", "1", "-l", str(first), str(pdf), "-"])
        return (f"這份 PDF 沒有書籤，以下是前 {first} 頁的文字，目錄通常在這裡。目錄上印的是書本頁碼，和 PDF 頁碼"
                f"通常差一個固定值：抽一頁（`pdftotext -f 40 -l 40 檔案.pdf -`）對照章名就能算出來。\n\n{text}")
    # many books wrap everything in a single bookmark named after the book; show two levels below it
    top = 1
    while sum(lv == top for lv, _, _ in items) == 1 and any(lv > top for lv, _, _ in items):
        top += 1
    lines = ["| 層級 | 標題 | PDF 頁碼 |", "|---|---|---|"]
    for k, (level, page, title) in enumerate(items):
        if level > top + 1:
            continue
        # a heading runs until the next heading at the same or a higher level
        end = next((pg for lv, pg, _ in items[k + 1:] if lv <= level), n + 1) - 1
        span = f"{page}-{end}" if end > page else str(page)
        lines.append(f"| {level} | {'　' * (level - 1)}{title} | {span} |")
    return "\n".join(lines)


def read_pdf(src: Source, pdf: Path, book_pages: int, name: str):
    """`pdf` is src.path itself, or the PDF an old .doc was converted to."""
    info = run([poppler("pdfinfo"), str(pdf)])
    n = int(re.search(r"Pages:\s+(\d+)", info).group(1))
    if src.wanted is None and n > book_pages:
        src.outline, src.pages_total = pdf_outline(pdf, n), n
        src.note = (f"整本書（{n} 頁），沒有抽全文。先用 `text/{name}-outline.md` 的目錄問使用者範圍，"
                    f"再用 `\"{src.path}:起-迄\"`（PDF 頁碼，可用逗號接多段）只讀選定的頁")
        return
    if src.wanted and src.wanted[-1] > n:
        src.note = f"這份 PDF 只有 {n} 頁，超出的頁碼已略過"
    pages = [pg for pg in (src.wanted if src.wanted is not None else range(1, n + 1)) if 1 <= pg <= n]
    imgs = pdf_pages_with_images(pdf, pages[0], pages[-1]) if pages else set()
    drawn = pdf_pages_with_drawings(pdf, pages)
    pdftotext, texts = poppler("pdftotext"), {}
    for first, last in page_runs(pages, 100) if pages else []:
        # -enc UTF-8 is poppler's default but not xpdf's (Latin-1), in case only xpdf is installed;
        # one call per run because each call parses the whole file (slow on a big textbook); pages end with 
        out = run([pdftotext, "-enc", "UTF-8", "-layout", "-f", str(first), "-l", str(last), str(pdf), "-"])
        texts.update(zip(range(first, last + 1), out.split("")))
    for i in pages:
        text = texts.get(i, "")
        reasons = visual_reasons(text, i in imgs)
        if i in drawn and not reasons:
            reasons.append("有向量圖（電路圖、示意圖、圖表），文字層讀不到圖的內容")
        src.pages.append(Page(i, text, reasons))
    src.render_pdf = pdf


def read_pptx(src: Source, pptx: Path, work: Path):
    """`pptx` is src.path itself, or the file an old .ppt was converted to."""
    try:
        from pptx import Presentation
        from pptx.enum.shapes import MSO_SHAPE_TYPE
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "--break-system-packages", "-q", "python-pptx"])
        from pptx import Presentation
        from pptx.enum.shapes import MSO_SHAPE_TYPE
    prs = Presentation(str(pptx))
    for i, slide in enumerate(prs.slides, 1):
        texts, has_visual = [], False
        for sh in slide.shapes:
            if sh.has_text_frame and sh.text_frame.text.strip():
                texts.append(sh.text_frame.text)
            if sh.shape_type in (MSO_SHAPE_TYPE.PICTURE, MSO_SHAPE_TYPE.EMBEDDED_OLE_OBJECT, MSO_SHAPE_TYPE.CHART):
                has_visual = True
            if getattr(sh, "has_table", False) and sh.has_table:
                texts.append("\n".join(" | ".join(c.text for c in r.cells) for r in sh.table.rows))
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame.text.strip():
            texts.append("[講者備註] " + slide.notes_slide.notes_text_frame.text)
        text = "\n".join(texts)
        reasons = visual_reasons(text, has_visual)
        if has_visual and not any("圖" in r for r in reasons):
            reasons.append("含圖片、圖表或嵌入公式物件")
        src.pages.append(Page(i, text, reasons))
    # render via LibreOffice only if some slide needs viewing
    if any(p.reasons for p in src.pages):
        if find_soffice():
            try:
                src.render_pdf = convert_office(pptx, "pdf", work)
            except RuntimeError:
                src.note = "LibreOffice 轉檔失敗，需要看圖的投影片請另外處理"
        else:
            src.note = "沒有 LibreOffice（soffice），無法把需要看圖的投影片轉成圖片；可請使用者另存成 PDF 上傳"


def read_docx(src: Source):
    if shutil.which("pandoc"):
        text = run(["pandoc", str(src.path), "-t", "gfm", "--wrap=none"])
    else:
        try:
            import docx  # python-docx
        except ImportError:
            subprocess.run([sys.executable, "-m", "pip", "install", "--break-system-packages", "-q", "python-docx"])
            import docx
        text = "\n".join(p.text for p in docx.Document(str(src.path)).paragraphs)
    src.pages.append(Page(1, text, []))
    import zipfile
    try:
        xml = zipfile.ZipFile(src.path).read("word/document.xml").decode("utf-8", "ignore")
    except Exception:  # noqa: BLE001
        xml = ""
    if "<m:oMath" in xml and "$" not in text:
        src.note = "文件含 Word 方程式，轉出的文字可能缺公式；必要時請使用者另存 PDF"


def read_image(src: Source, work: Path):
    im = Image.open(src.path)
    im = im.convert("RGB")
    scale = min(1.0, SHEET_MAX / max(im.size))
    if scale < 1:
        im = im.resize((int(im.width * scale), int(im.height * scale)), Image.LANCZOS)
    out = work / f"{src.path.stem}.jpg"
    im.save(out, quality=85)
    src.image = out
    src.pages.append(Page(1, "", ["照片／圖片，需要直接看"]))


# ----------------------------------------------------------------------------- sheets
def render_pages(pdf: Path, pages: list[int], work: Path, dpi: int) -> list[tuple[int, Image.Image]]:
    out = []
    for n in pages:
        prefix = work / f"r{n}"
        subprocess.run([poppler("pdftoppm"), "-r", str(dpi), "-f", str(n), "-l", str(n), "-png", "-singlefile", str(pdf), str(prefix)],
                       check=True, capture_output=True)
        out.append((n, Image.open(f"{prefix}.png").convert("RGB")))
    return out


def label_font(size=22):
    for p in LABEL_FONTS:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    try:
        return ImageFont.load_default(size)  # Pillow >= 10.1
    except TypeError:
        return ImageFont.load_default()


def make_sheets(name: str, imgs: list[tuple[int, Image.Image]], outdir: Path) -> list[Path]:
    if not imgs:
        return []
    landscape = imgs[0][1].width >= imgs[0][1].height
    cols, rows = (2, 2) if landscape else (2, 1)
    per = cols * rows
    cell_w = (SHEET_MAX - 10 * (cols + 1)) // cols
    font = label_font()
    paths = []
    for k in range(0, len(imgs), per):
        chunk = imgs[k:k + per]
        cells = []
        for n, im in chunk:
            s = cell_w / im.width
            cells.append((n, im.resize((cell_w, int(im.height * s)), Image.LANCZOS)))
        cell_h = max(c.height for _, c in cells)
        used = min(cols, len(cells))  # don't pad a lone page with an empty column
        r = (len(cells) + cols - 1) // cols
        sheet = Image.new("RGB", (used * cell_w + 10 * (used + 1), r * (cell_h + 34) + 10), "#9aa0a6")
        d = ImageDraw.Draw(sheet)
        for idx, (n, c) in enumerate(cells):
            x = 10 + (idx % cols) * (cell_w + 10)
            y = 10 + (idx // cols) * (cell_h + 34)
            d.text((x, y), f"p.{n}", fill="white", font=font)
            sheet.paste(c, (x, y + 28))
        p = outdir / f"{name}-{k // per + 1}.png"
        sheet.save(p, optimize=True)
        paths.append(p)
    return paths


# ----------------------------------------------------------------------------- main
def safe(name: str) -> str:
    return re.sub(r"[^\w一-鿿.-]+", "_", name)


def parse_target(arg: str) -> tuple[Path, list[int] | None, str]:
    """'book.pdf:120-180,200' -> (path, pages, '120-180,200'). An existing path wins, so 'D:/x.pdf' stays a path."""
    m = re.fullmatch(r"(.+):(\d+(?:-\d+)?(?:,\d+(?:-\d+)?)*)", arg)
    if Path(arg).exists() or not m:
        return Path(arg), None, ""
    path = Path(m.group(1))
    # Git Bash rewrites "/c/x.pdf:1-3" as if it were a path list and hands over "\c\x.pdf"; undo that
    drive = re.fullmatch(r"[\\/]([A-Za-z])[\\/](.*)", m.group(1))
    if not path.exists() and drive and Path(f"{drive[1]}:/{drive[2]}").exists():
        path = Path(f"{drive[1]}:/{drive[2]}")
    pages: list[int] = []
    for part in m.group(2).split(","):
        lo, _, hi = part.partition("-")
        lo, hi = int(lo), int(hi or lo)
        if lo < 1 or hi < lo:  # "180-120" or ":0" would otherwise read nothing, or (before 2.4.1) the whole book
            raise ValueError(f"頁碼範圍 {part} 不合理：頁碼從 1 開始，寫成「起-迄」且起 ≤ 迄（例如 120-180）")
        pages += range(lo, hi + 1)
    return path, sorted(set(pages)), m.group(2)


def unique_name(name: str, used: list[str]) -> str:
    """ch1, ch1_2, ch1_3 ...: two files called ch1 would otherwise overwrite each other's output."""
    taken = {u.casefold() for u in used}  # Windows and macOS file names ignore case
    candidate, k = name, 2
    while candidate.casefold() in taken:
        candidate, k = f"{name}_{k}", k + 1
    return candidate


def same_document(src: Source, earlier: list[Source]) -> str:
    """Note for a file that looks like another format of one already read (ch1.pptx exported as ch1.pdf)."""
    if src.kind not in DOC_KINDS or not (src.pages or src.outline):
        return ""
    twin = next((e for e in earlier if e.kind in DOC_KINDS and e.kind != src.kind and (e.pages or e.outline)
                 and e.path.stem.casefold() == src.path.stem.casefold()), None)
    return f"和 `{twin.path.name}` 同名，可能是同一份的不同格式：先比對開頭幾頁，內容相同就只讀一份" if twin else ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+", help='files; "file.pdf:120-180,200" reads only those PDF pages')
    ap.add_argument("--out", type=Path, default=Path("ingest"))
    ap.add_argument("--dpi", type=int, default=72, help="render resolution for pages that need viewing")
    ap.add_argument("--max-visual", type=int, default=40, help="cap on rendered pages per file")
    ap.add_argument("--book-pages", type=int, default=150,
                    help="a PDF longer than this, given without pages, is treated as a whole book (outline only)")
    a = ap.parse_args()
    for stream in (sys.stdout, sys.stderr):  # the report and errors have text a cp950 console cannot print
        stream.reconfigure(encoding="utf-8", errors="replace")

    (a.out / "text").mkdir(parents=True, exist_ok=True)
    (a.out / "sheets").mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="ingest-"))
    sources: list[Source] = []

    names: list[str] = []
    for arg in a.files:
        try:
            f, wanted, spec = parse_target(arg)
        except ValueError as e:
            print(f"{arg}: {e}", file=sys.stderr)
            return 2
        if not f.exists():
            print(f"skip (not found): {f}", file=sys.stderr)
            continue
        ext = f.suffix.lower()
        src = Source(f, ext.lstrip("."), wanted=wanted, spec=spec)
        # the range goes into the name: the same book may be given twice with different chapters
        base = safe(f.stem) + (f"_p{spec.replace(',', '_')}" if spec else "")
        name = unique_name(base, names)
        src_work = work / str(len(sources))  # per file: same-named files convert to the same file name
        src_work.mkdir()
        try:
            if ext == ".pdf":
                read_pdf(src, f, a.book_pages, name)
            elif ext == ".doc":  # by way of PDF, not .docx: its equations and figures can then be viewed
                read_pdf(src, convert_office(f, "pdf", src_work), a.book_pages, name)
            elif ext == ".pptx":
                read_pptx(src, f, src_work)
            elif ext == ".ppt":  # by way of .pptx, not PDF: a PDF would lose the speaker notes
                read_pptx(src, convert_office(f, "pptx", src_work), src_work)
            elif ext == ".docx":
                read_docx(src)
            elif ext in IMG_EXT:
                read_image(src, src_work)
            elif ext in {".md", ".txt", ".markdown"}:
                src.pages.append(Page(1, f.read_text(encoding="utf-8", errors="replace"), []))
            else:
                src.note = f"不支援的格式 {ext}，請手動處理"
        except Exception as e:  # noqa: BLE001
            src.note = f"讀取失敗：{e}"
        if wanted is not None and ext != ".pdf":
            src.pages = [pg for pg in src.pages if pg.n in wanted]
        renamed = f"檔名重複，這份的輸出檔名是 `{name}`" if name != base and (src.pages or src.outline) else ""
        src.note = "；".join(n for n in (src.note, same_document(src, sources), renamed) if n)
        sources.append(src)
        names.append(name)

    lines = ["# Ingest report", "",
             "先讀這份報告，再依序：① 讀 `text/` 的文字 ② **只看**下表列出的 sheets ③ 寫 `materials.md`。",
             "沒列在 sheets 的頁面，文字層已足夠，不需要再看圖。", "",
             "| 檔案 | 類型 | 頁數 | 文字字數 | 需要看圖的頁 | sheets |", "|---|---|---|---|---|---|"]
    total_sheets = 0
    for src, name in zip(sources, names):
        if src.outline:
            (a.out / "text" / f"{name}-outline.md").write_text(
                f"# {src.path.name} 目錄（共 {src.pages_total} 頁）\n\n{src.outline}\n", encoding="utf-8")
            lines.append(f"| {src.path.name} | 整本書 | {src.pages_total} | — | — | — |")
            lines.append(f"| ↳ 注意 | {src.note} | | | | |")
            continue
        if src.pages:
            body = "\n\n".join(f"=== {src.path.name} p.{p.n} ===\n{p.text.strip()}" for p in src.pages)
            (a.out / "text" / f"{name}.txt").write_text(body + "\n", encoding="utf-8")
        visual = [p for p in src.pages if p.reasons]
        sheets: list[Path] = []
        if src.image is not None:
            dst = a.out / "sheets" / f"{name}-1.jpg"
            shutil.copy(src.image, dst)
            sheets = [dst]
        elif visual and src.render_pdf:
            pick = [p.n for p in visual][: a.max_visual]
            if len(visual) > a.max_visual:
                src.note += f"（需要看圖的頁面有 {len(visual)} 頁，只渲染前 {a.max_visual} 頁；其餘請依需要用 --dpi 或手動處理）"
            sheets = make_sheets(name, render_pages(src.render_pdf, pick, work, a.dpi), a.out / "sheets")
        total_sheets += len(sheets)
        chars = sum(len(re.sub(r"\s", "", p.text)) for p in src.pages)
        vis = ", ".join(str(p.n) for p in visual) or "—"
        sh = ", ".join(f"`sheets/{s.name}`" for s in sheets) or "—"
        span = f"（p.{src.spec}）" if src.spec else ""
        lines.append(f"| {src.path.name}{span} | {src.kind} | {len(src.pages)} | {chars} | {vis} | {sh} |")
        if src.note:
            lines.append(f"| ↳ 注意 | {src.note} | | | | |")

    lines += ["", "## 需要看圖的原因", ""]
    for src in sources:
        for p in src.pages:
            if p.reasons:
                lines.append(f"- {src.path.name} p.{p.n}：{'；'.join(p.reasons)}")
    lines += ["", f"共 {total_sheets} 張 sheet。每張約 1,500–2,500 tokens；一頁一頁看則約每頁 1,000–1,500 tokens。"]
    (a.out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    shutil.rmtree(work, ignore_errors=True)
    print((a.out / "report.md").read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
