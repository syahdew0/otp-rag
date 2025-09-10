#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Convert OTP PDF → JSON ARRAY per Judul/Subjudul (H1–H4) untuk Flowise JSON Loader.

Output elemen:
{
  "id": "<uuid>",
  "parent_id": "<uuid atau null>",
  "level": 1..4,
  "title": "Judul/Subjudul",
  "pages": [12, 13, ...],
  "text": "Isi gabungan di bawah judul tsb"
}

Cara pakai:
  python3 otp_pdf_to_sections_json.py "OTP AI Knowledge v.3.1.pdf" --out out_sections/otp_sections.json
"""

import re, json, uuid, argparse
from pathlib import Path
try:
    from pypdf import PdfReader   # lebih ringan
except Exception:
    from PyPDF2 import PdfReader  # fallback

# ====== Pola heading (bisa kamu sesuaikan) ======
# H1: blok judul besar (ALL CAPS / blok utama)
H1_PAT = re.compile(r"^(FAQ|KARYAWAN|JADWAL|KEHADIRAN|PENGGAJIAN|ORGANISASI|PENDAFTARAN|UMUM|PENGATURAN|PERANGKAT)\s*$")

# H2: daftar bernomor besar: "1. Karyawan", "2. Cuti Karyawan", atau angka Romawi.
H2_PAT = re.compile(r"^(?:\d+\.|[IVXLC]+\.)\s+[A-ZÉÈÊÂÍÓÚÀÄÖÜ][^\n]{2,}$")

# H3: subbagian umum (kata kunci sering muncul di dokumen OTP)
H3_PAT = re.compile(r"^(Penjelasan|Data|Daftar|Form|Proses|Pengaturan|Persyaratan|Support|Catatan|Tab|Laporan|Template)\b[^\n]*$", re.IGNORECASE)

# H4: sub‑sub judul ringan: label/kolom/list kecil
H4_PAT = re.compile(r"^([A-Da-d]\.|[0-9]+\))\s+.+|^(Nama|Keterangan|Tanggal|Jenis|Status|Nomor|Metode|Periode)\b[^\n]*$", re.IGNORECASE)

def clean_line(s: str) -> str:
    s = s.replace("\r", "\n")
    s = re.sub(r"[ \t]+", " ", s)
    s = s.strip()
    # normalisasi bullet aneh
    s = s.replace("■", "-").replace("●", "-").replace("○", "-")
    return s

def level_of(line: str) -> int:
    if H1_PAT.match(line): return 1
    if H2_PAT.match(line): return 2
    if H3_PAT.match(line): return 3
    if H4_PAT.match(line): return 4
    return 0

def pdf_to_lines(pdf_path: Path):
    reader = PdfReader(str(pdf_path))
    for pno, p in enumerate(reader.pages, start=1):
        try:
            text = p.extract_text() or ""
        except Exception:
            text = ""
        for raw in text.splitlines():
            line = clean_line(raw)
            if line:
                yield pno, line

def new_node(title: str, level: int, page: int, parent_id: str | None):
    return {
        "id": str(uuid.uuid4()),
        "parent_id": parent_id,
        "level": level,
        "title": title,
        "pages": [page],
        "text": []
    }

def build_sections(pdf_path: Path):
    sections = []
    stack = []  # tumpukan node (level menaik)

    for page, line in pdf_to_lines(pdf_path):
        lv = level_of(line)

        if lv == 0:
            if stack:
                stack[-1]["text"].append(line)
                if stack[-1]["pages"][-1] != page:
                    stack[-1]["pages"].append(page)
            continue

        # heading baru → tutup node >= level ini
        while stack and stack[-1]["level"] >= lv:
            sections.append(stack.pop())

        parent_id = stack[-1]["id"] if stack else None
        node = new_node(title=line, level=lv, page=page, parent_id=parent_id)
        stack.append(node)

    # flush sisa
    while stack:
        sections.append(stack.pop())

    # rapikan text
    for s in sections:
        s["text"] = "\n".join(s["text"]).strip()

    # buang yang benar‑benar kosong (judul tanpa isi & tanpa child)
    keep = []
    ids = {s["id"] for s in sections}
    parent_has_child = {pid: True for pid in (s["parent_id"] for s in sections if s["parent_id"])}

    for s in sections:
        if s["text"] or s["id"] in parent_has_child or s["level"] in (1, 2, 3):
            keep.append(s)

    return keep

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf", help="Path ke PDF sumber (kutip jika ada spasi)")
    ap.add_argument("--out", default="out_sections/otp_sections.json", help="Path output JSON array")
    args = ap.parse_args()

    pdf_path = Path(args.pdf).expanduser().resolve()
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    data = build_sections(pdf_path)
    out_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    # ringkasan
    by_level = {}
    for s in data:
        by_level[s["level"]] = by_level.get(s["level"], 0) + 1
    print(f"✅ Selesai. Segmen: {len(data)}  |  H1:{by_level.get(1,0)} H2:{by_level.get(2,0)} H3:{by_level.get(3,0)} H4:{by_level.get(4,0)}")
    print(f"📄 Output: {out_path}")

if __name__ == "__main__":
    main()
