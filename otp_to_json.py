import re, json, time, argparse
from pathlib import Path
from pypdf import PdfReader

UPPER = re.compile(r"^[A-Z0-9 .,&()\/\-]{4,}$")

def clean(t: str) -> str:
    if not t: return ""
    t = t.replace("\r", "\n")
    t = re.sub(r"-\n(\w)", r"\1", t)
    t = re.sub(r"\n{2,}", "\n\n", t)
    t = re.sub(r"[ \t]+", " ", t)
    return t.strip()

def chunk_text(text, max_chars=1000, overlap=150):
    chunks, i, n = [], 0, len(text)
    while i < n:
        j = min(n, i + max_chars)
        win = text[i:j]
        cut = max(win.rfind(". "), win.rfind("\n\n"), win.rfind("\n"))
        if cut == -1 or j == n or cut < int(0.6 * len(win)):
            cut = len(win)
        seg = win[:cut].strip()
        if seg:
            chunks.append((i, i + cut, seg))
        i = i + cut - overlap
        if i < 0: i = 0
    return chunks

def pdf_to_pages(pdf_path: Path):
    reader = PdfReader(str(pdf_path))
    pages = []
    for i, p in enumerate(reader.pages):
        txt = clean(p.extract_text() or "")
        pages.append({"page": i + 1, "content": txt})
    return pages

def pages_to_rag(pages, chunk=1000, overlap=150):
    rag, cid = [], 1
    for pg in pages:
        page_no, content = pg["page"], pg["content"]
        lines = [ln.strip() for ln in content.split("\n") if ln.strip()]
        heads, off = [], 0
        for ln in lines:
            idx = content.find(ln, off); idx = off if idx == -1 else idx
            if UPPER.match(ln) and not ln.isdigit() and len(ln) <= 80:
                heads.append((idx, ln))
            off = idx + len(ln)
        cur = "GENERAL"
        for s, e, seg in chunk_text(content, chunk, overlap):
            for pos, name in heads:
                if pos <= s: cur = name
                else: break
            rag.append({
                "id": f"chunk-{cid:05d}",
                "page": page_no,
                "section": cur,
                "start_char": s,
                "end_char": e,
                "content": seg
            })
            cid += 1
    return rag

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf", help="Path ke PDF sumber (pakai tanda kutip jika ada spasi)")
    ap.add_argument("--chunk", type=int, default=1000, help="Ukuran chunk (karakter)")
    ap.add_argument("--overlap", type=int, default=150, help="Overlap antar chunk")
    ap.add_argument("--outdir", default="out_json", help="Folder output")
    args = ap.parse_args()

    pdf_path = Path(args.pdf)
    outdir = Path(args.outdir); outdir.mkdir(parents=True, exist_ok=True)

    pages = pdf_to_pages(pdf_path)
    (outdir / f"{pdf_path.stem}_pages.json").write_text(
        json.dumps(pages, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    rag_chunks = pages_to_rag(pages, args.chunk, args.overlap)
    rag = {
        "source_file": pdf_path.name,
        "schema": "otp_rag_v1",
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "chunk_size_chars": args.chunk,
        "overlap_chars": args.overlap,
        "num_pages": len(pages),
        "num_chunks": len(rag_chunks),
        "chunks": rag_chunks
    }
    (outdir / f"{pdf_path.stem}_RAG_chunks.json").write_text(
        json.dumps(rag, ensure_ascii=False), encoding="utf-8"
    )
    print("✅ Selesai. File tersedia di:", outdir)

if __name__ == "__main__":
    main()
