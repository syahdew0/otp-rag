#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import re, json, argparse, uuid
from pathlib import Path
from typing import List, Dict
from pypdf import PdfReader

# ===== Heuristik heading =====
# H1: baris kapital penuhh/monokata (KARYAWAN, JADWAL, KEHADIRAN, PENGGAJIAN, FAQ, dsb)
H1_PAT = re.compile(r"^(?:[A-Z0-9][A-Z0-9 &/()-]{2,}|FAQ)\s*$")

# H2: daftar bernomor besar: `^\d+\.\s+[A-Z].+` (contoh "1. Karyawan", "2. Cuti Karyawan")
H2_PAT = re.compile(r"^(?:\d+\.|[IVXLC]+\.)\s+[A-ZÉÈÊÂÍÓÚÀÄÖÜ][^\n]{2,}$")

# H3: subbagian umum: "Penjelasan ...", "Data ...", "Form ...", "Proses ...", "FAQ ..." dst.
H3_PAT = re.compile(r"^(Penjelasan|Data|Daftar|Form|Proses|FAQ|Persyaratan|Support|Catatan|Tab)\b[^\n]*$", re.IGNORECASE)

# H4: baris label kolom/tabel/form yang diawali "Nama Input Jenis", atau sub-sub bernomor (a., A., 1) dalam blok
H4_PAT = re.compile(r"^([A-Da-d]\.|[0-9]+\))\s+.+|^(Nama|Keterangan|Tanggal|Jenis|Status)\b[^\n]*$", re.IGNORECASE)

# Normalisasi judul (hapus spasi ganda, linebreak aneh)
def clean(s: str) -> str:
    s = re.sub(r"[ \t]+", " ", s).strip()
    # singkirkan bullet aneh
    s = s.replace("■", "-").replace("●", "-").replace("○", "-")
    return s

def pdf_to_lines(pdf_path: Path):
    reader = PdfReader(str(pdf_path))
    all_lines: List[Dict] = []
    for i, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""
        # pecah per baris, simpan nomor halaman
        for raw in text.splitlines():
            line = clean(raw)
            if not line:
                continue
            all_lines.append({"page": i, "line": line})
    return all_lines

def level_of(line: str) -> int:
    # urutan penting: H1 > H2 > H3 > H4
    if H1_PAT.match(line):
        return 1
    if H2_PAT.match(line):
        return 2
    if H3_PAT.match(line):
        return 3
    if H4_PAT.match(line):
        return 4
    return 0

def new_node(title: str, level: int, page: int, parent_id: str|None):
    return {
        "id": str(uuid.uuid4()),
        "parent_id": parent_id,
        "level": level,
        "title": title,
        "pages": [page],
        "text": []
    }

def build_sections(lines: List[Dict]):
    sections: List[Dict] = []
    stack: List[Dict] = []  # tumpuk node per level

    for item in lines:
        page, line = item["page"], item["line"]
        lv = level_of(line)

        if lv == 0:
            # append sebagai konten pada node terakhir (jika ada)
            if stack:
                stack[-1]["text"].append(line)
                # track halaman
                if stack[-1]["pages"][-1] != page:
                    stack[-1]["pages"].append(page)
            continue

        # Ini heading baru
        # tutup semua node level >= lv
        while stack and stack[-1]["level"] >= lv:
            sections.append(stack.pop())

        parent_id = stack[-1]["id"] if stack else None
        node = new_node(title=clean(line), level=lv, page=page, parent_id=parent_id)
        stack.append(node)

    # flush sisa
    while stack:
        sections.append(stack.pop())

    # rapikan text jadi string
    for s in sections:
        s["text"] = "\n".join(s["text"]).strip()

    # buang segmen kosong (jika judul tanpa isi dan tanpa child) – opsional
    pruned = [s for s in sections if s["text"] or s["level"] in (1,2,3)]
    return pruned

def to_jsonl(sections: List[Dict], out_path: Path):
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        for s in sections:
            f.write(json.dumps(s, ensure_ascii=False) + "\n")

def main():
    ap = argparse.ArgumentParser(description="Convert PDF OTP → JSONL per Judul/Subjudul (H1–H4)")
    ap.add_argument("pdf", help="Path ke file PDF")
    ap.add_argument("--out", default="out_sections/otp_sections.jsonl", help="Path output JSONL")
    args = ap.parse_args()

    pdf_path = Path(args.pdf).expanduser().resolve()
    out_path = Path(args.out)

    lines = pdf_to_lines(pdf_path)
    sections = build_sections(lines)
    to_jsonl(sections, out_path)

    # ringkasan
    by_level = {}
    for s in sections:
        by_level[s["level"]] = by_level.get(s["level"], 0) + 1
    print(f"Selesai. Total segmen: {len(sections)} | H1:{by_level.get(1,0)} H2:{by_level.get(2,0)} H3:{by_level.get(3,0)} H4:{by_level.get(4,0)}")
    print(f"Output: {out_path}")

if __name__ == "__main__":
    main()
