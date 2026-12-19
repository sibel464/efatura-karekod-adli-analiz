"""PDF yapısı, metaveri, zaman çizelgesi ve içerik tutarlılığı öznitelikleri.

Tümü pasiftir: yalnızca incelenen dosyaya bakılır, orijinale ihtiyaç duyulmaz.
"""
import datetime as dt, re
import pikepdf, pymupdf
from . import qr as qrmod

SUBSET = re.compile(r"^[A-Z]{6}\+")
STD14 = {"Helvetica", "Helvetica-Bold", "Times-Roman", "Courier", "Symbol", "ZapfDingbats", "Helv", "TiRo",
         "Cour", "Arial", "ArialMT"}


# ---------------------------------------------------------------- yardımcılar

def pdf_date(s):
    if not s:
        return None
    m = re.match(r"D:(\d{4})(\d{2})?(\d{2})?(\d{2})?(\d{2})?(\d{2})?([Z+\-])?(\d{2})?'?(\d{2})?", str(s))
    if not m:
        return None
    y, mo, d, h, mi, se = (int(x) if x else dflt for x, dflt in zip(m.groups()[:6], (0, 1, 1, 0, 0, 0)))
    try:
        t = dt.datetime(y, mo, d, h, mi, se)
    except ValueError:
        return None
    sign, oh, om = m.group(7), m.group(8), m.group(9)
    if sign in ("+", "-") and oh:
        off = dt.timedelta(hours=int(oh), minutes=int(om or 0))
        t = t - off if sign == "+" else t + off
    return t  # UTC'ye çevrilmiş (bölge yoksa yerel kabul)


def qr_date(s):
    if not s:
        return None
    for f in ("%Y-%m-%d", "%d/%m/%Y", "%d.%m.%Y", "%d-%m-%Y", "%Y/%m/%d"):
        try:
            return dt.datetime.strptime(str(s).strip()[:10], f)
        except ValueError:
            pass
    return None


def num(v):
    if v is None:
        return None
    s = str(v).strip().replace(" ", "").replace("TL", "").replace("TRY", "")
    if not s:
        return None
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def amount_variants(x):
    """Bir tutarın faturada görünebileceği yazımlar."""
    if x is None:
        return []
    a = f"{x:,.2f}"  # 1,234.56
    tr = a.replace(",", "X").replace(".", ",").replace("X", ".")  # 1.234,56
    return list({a, tr, a.replace(",", ""), tr.replace(".", "")})


AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]


def date_variants(d):
    if not d:
        return []
    v = [d.strftime(f) for f in ("%d.%m.%Y", "%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d.%m.%y", "%Y.%m.%d")]
    v += [f"{d.day} {AYLAR[d.month - 1]} {d.year}", f"{d.day:02d} {AYLAR[d.month - 1]} {d.year}"]
    return v


# ---------------------------------------------------------------- yapı ve metaveri

def structure(path):
    raw = open(path, "rb").read()
    f = {"file_size": len(raw), "pdf_header": raw[:8].decode("latin1", "replace").strip(),
         "eof_count": raw.count(b"%%EOF"), "startxref_count": raw.count(b"startxref"),
         "xref_table": b"\nxref" in raw or b"\rxref" in raw, "xref_stream": b"/XRef" in raw,
         "objstm": b"/ObjStm" in raw, "linearized": b"/Linearized" in raw[:2048]}
    f["incremental_updates"] = max(f["startxref_count"] - 1 - (1 if f["linearized"] else 0), 0)
    with pikepdf.open(path) as pdf:
        di = pdf.docinfo
        f["producer"] = str(di.get("/Producer", "")).strip()
        f["creator"] = str(di.get("/Creator", "")).strip()
        f["info_keys"] = ",".join(sorted(str(k) for k in di.keys()))
        f["creation_date"] = str(di.get("/CreationDate", ""))
        f["mod_date"] = str(di.get("/ModDate", ""))
        f["n_objects"] = len(pdf.objects)
        f["n_pages"] = len(pdf.pages)
        f["has_xmp"] = "/Metadata" in pdf.Root
        tid = pdf.trailer.get("/ID")
        f["has_id"] = tid is not None
        f["id_equal"] = bool(tid is not None and len(tid) == 2 and bytes(tid[0]) == bytes(tid[1]))
        xmp_prod = ""
        if f["has_xmp"]:
            try:
                with pdf.open_metadata(set_pikepdf_as_editor=False) as m:
                    xmp_prod = str(m.get("pdf:Producer", "") or "")
            except Exception:
                xmp_prod = "?"
        f["xmp_producer"] = xmp_prod
    f["xmp_info_mismatch"] = bool(f["has_xmp"] and xmp_prod and xmp_prod != "?" and xmp_prod != f["producer"])
    doc = pymupdf.open(path)
    fonts = {}
    for pno in range(len(doc)):
        for xref, ext, typ, base, name, enc, *_ in doc.get_page_fonts(pno, full=True):
            fonts[xref] = (base, ext, typ)
    bases = [b for b, _, _ in fonts.values()]
    f["n_fonts"] = len(fonts)
    f["font_bases"] = ",".join(sorted({SUBSET.sub("", b) for b in bases}))
    f["n_subset_fonts"] = sum(1 for b in bases if SUBSET.match(b))
    f["n_nonembedded_fonts"] = sum(1 for b, ext, t in fonts.values() if ext in ("n/a", "") and t != "Type3")
    f["std_font_added"] = any(SUBSET.sub("", b) in STD14 for b in bases)
    f["dup_font_bases"] = len(bases) - len({SUBSET.sub("", b) for b in bases})
    f["n_images"] = sum(len(doc.get_page_images(p)) for p in range(len(doc)))
    f["n_annots"] = sum(len(list(p.annots())) for p in doc)
    return f, doc


def producer_family(p):
    p = (p or "").lower()
    for key in ("ironpdf", "wkhtmltopdf", "qt ", "skia", "winnovative", "engageone", "pdfsharp", "pd4ml", "mpdf",
                "cairo", "libreoffice", "pikepdf", "qpdf", "pymupdf", "reportlab", "ghostscript", "itext"):
        if key.strip() in p:
            return key.strip()
    return p.split(" ")[0] if p else "yok"


# ---------------------------------------------------------------- içerik

def page_text(doc):
    return "\n".join(p.get_text("text") for p in doc)


def overlap_text(doc, thr=0.5):
    """Aynı konumda üst üste binen, içeriği farklı metin parçaları (üstüne yazma izi)."""
    n = 0
    for page in doc:
        spans = [(pymupdf.Rect(s["bbox"]), s["text"].strip()) for b in page.get_text("dict")["blocks"]
                 for l in b.get("lines", []) for s in l["spans"] if s["text"].strip()]
        for i in range(len(spans)):
            ri, ti = spans[i]
            for j in range(i + 1, len(spans)):
                rj, tj = spans[j]
                inter = ri & rj
                if inter.is_empty or ti == tj:
                    continue
                if inter.get_area() / max(min(ri.get_area(), rj.get_area()), 1e-6) > thr:
                    n += 1
    return n


def covered_text(doc):
    """Dolu, beyaz bir dikdörtgenle sonradan örtülmüş metin sayısı (çizim sırası metinden sonra)."""
    n = 0
    for page in doc:
        trace = page.get_texttrace()
        for d in page.get_drawings():
            if d.get("fill") not in ((1.0, 1.0, 1.0),) or d.get("type") not in ("f", "fs"):
                continue
            r = pymupdf.Rect(d["rect"])
            if r.get_area() > 0.25 * page.rect.get_area():
                continue
            for t in trace:
                if t["seqno"] < d["seqno"] and pymupdf.Rect(t["bbox"]).intersects(r):
                    tb = pymupdf.Rect(t["bbox"]) & r
                    if tb.get_area() > 0.5 * pymupdf.Rect(t["bbox"]).get_area():
                        n += 1
                        break
    return n


def consistency(data, text):
    """Karekod JSON'u ile görünen metin ve JSON'un kendi aritmetiği."""
    out = {}
    t = re.sub(r"\s+", "", re.sub(r"[\u2010-\u2015\u2212]", "-", text))
    tl = t.lower()
    if not isinstance(data, dict):
        return out
    d = {k.lower(): v for k, v in data.items()}

    def found(variants):
        return any(re.sub(r"\s+", "", v).lower() in tl for v in variants if v)

    for key in ("odenecek", "vergidahil", "malhizmettoplam"):
        x = num(d.get(key))
        out[f"txt_{key}"] = None if x is None else found(amount_variants(x))
    no = str(d.get("no", "")).strip()
    out["txt_no"] = found([no]) if no else None
    ettn = str(d.get("ettn", "")).strip()
    out["txt_ettn"] = found([ettn]) if ettn else None
    qd = qr_date(d.get("tarih"))
    out["txt_tarih"] = found(date_variants(qd)) if qd else None
    checks = [v for k, v in out.items() if k.startswith("txt_") and v is not None]
    out["qr_text_mismatches"] = sum(1 for v in checks if v is False)
    out["qr_text_checked"] = len(checks)
    # aritmetik
    matrah = sum(num(v) or 0 for k, v in d.items() if k.startswith("kdvmatrah"))
    kdv = sum(num(v) or 0 for k, v in d.items() if k.startswith("hesaplanankdv"))
    vd, od, mh = num(d.get("vergidahil")), num(d.get("odenecek")), num(d.get("malhizmettoplam"))
    errs = 0
    out["arith_gap_pos"] = bool(vd is not None and (matrah or kdv) and vd - (matrah + kdv) > 0.05)
    if vd is not None and (matrah or kdv) and matrah + kdv - vd > 0.05:
        errs += 1
    for k, v in d.items():
        m = re.match(r"hesaplanankdv\((\d+(?:[.,]\d+)?)\)", k)
        if m:
            rate = num(m.group(1))
            base = num(d.get(f"kdvmatrah({m.group(1)})"))
            if base is not None and num(v) is not None and abs(base * rate / 100 - num(v)) > 0.05 + 0.005 * base:
                errs += 1
    if od is not None and vd is not None and od - vd > 0.05:
        errs += 1
    if mh is not None and matrah and mh + 0.05 < matrah:
        errs += 1
    out["arith_errors"] = errs
    out["qr_date"] = qd.date().isoformat() if qd else None
    return out


def timeline(struct, qrdate_iso):
    c, m = pdf_date(struct["creation_date"]), pdf_date(struct["mod_date"])
    q = dt.datetime.fromisoformat(qrdate_iso) if qrdate_iso else None
    out = {"has_creation": c is not None, "has_mod": m is not None}
    out["mod_after_creation_s"] = (m - c).total_seconds() if c and m else None
    out["mod_differs"] = bool(c and m and abs((m - c).total_seconds()) > 60)
    out["creation_before_invoice_days"] = round((q - c).total_seconds() / 86400, 2) if q and c else None
    out["creation_before_invoice"] = bool(q and c and (q - c).total_seconds() > 86400 * 1.5)
    return out


# ---------------------------------------------------------------- hepsi

def extract_all(path):
    s, doc = structure(path)
    q = qrmod.extract(path)
    txt = page_text(doc)
    f = dict(s)
    f["text_chars"] = len(txt.strip())
    f["producer_family"] = producer_family(s["producer"])
    f["overlap_text"] = overlap_text(doc)
    f["covered_text"] = covered_text(doc)
    f.update(edit_traces(doc))
    f["qr_found"] = q.get("qr_found", False)
    if q.get("qr_found"):
        for k in ("json_ok", "qr_version", "qr_ecc", "qr_mask", "format_bit_errors", "module_px", "embed",
                  "img_w", "img_h", "img_filter", "img_eff_dpi", "qr_font", "pos_x", "pos_y", "size_rel",
                  "decoded_from", "n_gib_payloads", "visible_differs_embedded", "bbox"):
            f[k] = q.get(k)
        f["json_sig"] = q["fmt"]["signature"]
        f["json_keys"] = q["fmt"].get("key_order")
        data = q.get("data") or {}
        f["issuer"] = str(data.get("vkntckn", "")).strip()
        f.update(consistency(data, txt))
        if not txt.strip():  # metin katmanı yok (ör. Microsoft Print to PDF sayfayı resme çevirir):
            for k in [k for k in f if k.startswith("txt_")]:  # karekod–metin karşılaştırması uygulanamaz
                f[k] = None
            f["qr_text_mismatches"], f["qr_text_checked"] = None, 0
        f["text_layer"] = bool(txt.strip())
        f.update(timeline(s, f.get("qr_date")))
        f["_qr_data"] = data
    else:
        f.update(timeline(s, None))
    return f


# ---------------------------------------------------------------- ince düzenleme izleri (v2)
AMOUNT_RE = re.compile(r"^[\s\d.,\-₺%]*\d[\s\d.,\-₺%]*(TL|TRY)?\s*$")


def edit_traces(doc):
    """Tutar yeniden yazıldığında kalan iki iz:
    digit_only_fonts : yalnızca rakam/tutar basan font sayısı (sonradan eklenen font)
    tail_amounts     : içerik akışının sonunda, kendinden sonra hiç başka metin çizilmeyen tutar parçaları
    """
    by_font, spans = {}, []
    for page in doc:
        h = page.rect.height
        for t in page.get_texttrace():
            txt = "".join(chr(c[0]) for c in t["chars"] if c[0] > 0)
            if not txt.strip():
                continue
            by_font.setdefault(t["font"], []).append(txt)
            spans.append((t["seqno"], txt, t["bbox"][3] / h))
    digit_only = 0
    for font, texts in by_font.items():
        joined = "".join(texts)
        if AMOUNT_RE.match(joined.replace(" ", "")) is not None or all(AMOUNT_RE.match(x) for x in texts):
            if any(ch.isdigit() for ch in joined) and len(joined) <= 80:
                digit_only += 1
    spans.sort()
    tail = 0
    for _, txt, ybot in reversed(spans):
        if AMOUNT_RE.match(txt) and any(ch.isdigit() for ch in txt):
            if ybot < 0.93:  # sayfa altbilgisi değil
                tail += 1
            continue
        break
    return {"digit_only_fonts": digit_only, "tail_amounts": tail}
