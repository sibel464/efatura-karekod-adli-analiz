"""Görünen metnin OCR ile okunması (Tesseract, Türkçe) ve metin katmanı / karekodla karşılaştırılması.

PDF'in metin katmanı, sayfada gerçekte görünenle aynı olmak zorunda değildir: beyaz kutuyla örtülmüş eski
tutar metin katmanında durur ama sayfada görünmez; sayfa resme çevrilmişse (Microsoft Print to PDF) metin
katmanı hiç yoktur. OCR, incelemeciye "sayfada gözle ne görünüyor" sorusunun cevabını verir.

Üretilen öznitelikler:
  ocr_chars            OCR ile okunan karakter sayısı
  ocr_qr_mismatches    karekoddaki tutar/no/tarih alanlarından sayfada GÖRÜNMEYENLERİN sayısı
  ocr_qr_checked       karşılaştırılan alan sayısı
  ocr_hidden_amounts   metin katmanında bulunup sayfada görünmeyen tutar sayısı (gizli/örtülmüş metin)
  ocr_layer_amounts    metin katmanındaki tutar sayısı
"""
import re
import subprocess

import numpy as np
import pymupdf

from . import features as F

DPI = 250
AMT = re.compile(r"^(?:\d{1,3}(?:[.,]\d{3})+|\d+)[.,]\d{2}$")
QR_AMOUNTS = ("odenecek", "vergidahil", "malhizmettoplam")


def ocr_page_text(path, dpi=DPI):
    doc = pymupdf.open(path)
    out = []
    for page in doc:
        pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)
        r = subprocess.run(["tesseract", "stdin", "stdout", "-l", "tur", "--psm", "3"],
                           input=pix.tobytes("png"), capture_output=True, timeout=120)
        out.append(r.stdout.decode("utf-8", "ignore"))
    return "\n".join(out), doc


def amounts(text):
    """Boşlukla ayrılmış sözcüklerden tutar biçimindekiler (yüzde oranları hariç, >= 1,00)."""
    vals = set()
    for tok in text.split():
        if "%" in tok:
            continue
        tok = tok.strip("₺TLtl:;()[]*")
        if AMT.match(tok):
            v = F.num(tok)
            if v is not None and v >= 1:
                vals.add(round(v, 2))
    return vals


def ocr_features(path, qr_data=None, otext=None):
    if otext is None:
        otext, doc = ocr_page_text(path)
    else:
        doc = pymupdf.open(path)
    layer = F.page_text(doc)
    f = {"ocr_chars": len(otext.strip())}
    if isinstance(qr_data, dict) and qr_data:
        # Yalnızca tutar alanları: uzun ETTN ve fatura no OCR'da güvenilir okunamaz
        c = F.consistency({k: v for k, v in qr_data.items() if k.lower() in QR_AMOUNTS}, otext)
        f["ocr_qr_mismatches"], f["ocr_qr_checked"] = c.get("qr_text_mismatches"), c.get("qr_text_checked")
    else:
        f["ocr_qr_mismatches"], f["ocr_qr_checked"] = None, 0
    la, oa = amounts(layer), amounts(otext)
    f["ocr_layer_amounts"] = len(la)
    f["ocr_hidden_amounts"] = len(la - oa) if la else None
    return f
