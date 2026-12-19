"""Göstergeler, düzenleyici profili ve kanıt derecelendirmesi.

KANIT DERECESİ EŞİKLERİ (deneyden ÖNCE tanımlanmıştır, sonuçlara göre değiştirilmez):
  - Güçlü kanıt       : göstergenin masum dönüşümler + orijinallerdeki yanlış alarm oranının
                         %95 Clopper–Pearson üst sınırı <= %1
  - Destekleyici bulgu: aynı üst sınır <= %5
  - Şüphe göstergesi  : aksi hâlde
Hiç yanlış alarm görülmemesi "sıfır" olarak değil, bu üst sınırla raporlanır.
"""
import hashlib
from scipy.stats import beta

STRONG_MAX, SUPPORT_MAX = 0.01, 0.05

EDIT_TOOLS = {"pymupdf", "pikepdf", "qpdf", "cairo", "libreoffice", "reportlab", "ghostscript", "itext"}

# (ad, grup, açıklama, fonksiyon(satır) -> True/False/None)
INDICATORS = [
    ("I_incremental", "yapi", "Artımlı güncelleme (dosya sonradan eklemeyle değiştirilmiş)",
     lambda r: r["incremental_updates"] > 0),
    ("I_moddate", "metaveri", "Değiştirme tarihi oluşturma tarihinden farklı",
     lambda r: bool(r["mod_differs"])),
    ("I_timeline", "zaman", "PDF, karekoddaki fatura tarihinden önce oluşturulmuş",
     lambda r: bool(r["creation_before_invoice"]) if r.get("qr_found") else None),
    ("I_xmp", "metaveri", "XMP ve Info üretici bilgisi çelişiyor", lambda r: bool(r["xmp_info_mismatch"])),
    ("I_edit_tool", "metaveri", "Üretici alanında düzenleme/dönüştürme aracı",
     lambda r: r["producer_family"] in EDIT_TOOLS),
    ("I_dup_font", "yapi", "Aynı fontun birden fazla kopyası (sonradan font eklenmiş)",
     lambda r: r["dup_font_bases"] > 0),
    ("I_digit_font", "icerik", "Yalnızca rakam/tutar basan font (tutar sonradan yeniden yazılmış)",
     lambda r: (r.get("digit_only_fonts") or 0) > 0),
    ("I_overlap", "icerik", "Aynı konumda üst üste binen farklı metin", lambda r: r["overlap_text"] > 0),
    ("I_covered", "icerik", "Beyaz kutuyla örtülmüş metin", lambda r: r["covered_text"] > 0),
    ("I_no_qr", "karekod", "Karekod okunamıyor / JSON geçersiz",
     lambda r: (not r.get("qr_found")) or (not r.get("json_ok"))),
    ("I_qr_text", "karekod", "Karekod içeriği görünen metinle uyuşmuyor",
     lambda r: (r.get("qr_text_mismatches") or 0) > 0 if r.get("qr_found") and r.get("qr_text_checked") else None),
    ("I_multi_qr", "karekod", "Dosyada birden fazla farklı karekod içeriği (örtülmüş eski karekod)",
     lambda r: (r.get("n_gib_payloads") or 0) > 1 if r.get("qr_found") else None),
    ("I_arith_gap", "karekod", "Vergiler dahil tutar, matrah + KDV toplamından büyük",
     lambda r: bool(r.get("arith_gap_pos")) if r.get("qr_found") else None),
    ("I_arith", "karekod", "Karekod JSON aritmetiği tutarsız",
     lambda r: (r.get("arith_errors") or 0) > 0 if r.get("qr_found") else None),
    ("P_doc", "profil", "Belge profili düzenleyicinin referans profiline uymuyor ([3] tarzı)",
     lambda r: r.get("prof_doc_mismatch")),
    ("P_qr", "profil", "Karekod kodlama/gömme profili düzenleyicinin referansına uymuyor",
     lambda r: r.get("prof_qr_mismatch")),
]

BASELINES = {
    "T1_metaveri_yapi": ["I_incremental", "I_moddate", "I_timeline", "I_xmp", "I_edit_tool", "I_dup_font"],
    "T2_profil_[3]": ["P_doc"],
    "Tam_gosterge_seti": [i[0] for i in INDICATORS],
}

DOC_ATTRS = ["producer", "creator", "pdf_header", "xref_stream", "objstm", "id_equal", "has_xmp", "font_bases"]
QR_ATTRS = ["qr_ecc", "json_sig", "embed", "img_filter", "img_w", "pos_x", "pos_y", "size_rel"]


def cp_upper(k, n, alpha=0.05):
    if n == 0:
        return 1.0
    return 1.0 if k == n else float(beta.ppf(1 - alpha / 2, k + 1, n - k))


def cp_lower(k, n, alpha=0.05):
    return 0.0 if k == 0 else float(beta.ppf(alpha / 2, k, n - k + 1))


def grade(fp, n):
    u = cp_upper(fp, n)
    if u <= STRONG_MAX:
        return "güçlü kanıt", u
    if u <= SUPPORT_MAX:
        return "destekleyici bulgu", u
    return "şüphe göstergesi", u


def _same(a, b, attr):
    if attr in ("pos_x", "pos_y", "size_rel"):
        try:
            return abs(float(a) - float(b)) <= 0.01
        except (TypeError, ValueError):
            return a == b
    if str(a) == str(b):
        return True
    try:  # 445 ile 445.0 aynı değer (CSV/JSON tür farkı)
        fa, fb = float(a), float(b)
        return fa == fb or (fa != fa and fb != fb)
    except (TypeError, ValueError):
        return False


def hkey(vkn):
    """VKN/TCKN açık saklanmaz: profil anahtarı olarak özet kullanılır (KVKK)."""
    return hashlib.sha256(str(vkn).strip().encode()).hexdigest()[:16]


def build_profiles(originals):
    """Düzenleyici (VKN) başına referans profilleri: orijinal belgelerden."""
    prof = {}
    for r in originals:
        if r.get("qr_found") and r.get("issuer"):
            prof.setdefault(hkey(r["issuer"]), []).append({a: r.get(a) for a in DOC_ATTRS + QR_ATTRS} | {"src": r["source"]})
    return prof


def profile_check(row, profiles, exclude_source=True):
    """Referans: aynı düzenleyicinin, incelenen belgeden farklı kaynaktan gelen orijinalleri."""
    if not row.get("qr_found") or not row.get("issuer"):
        return None, None, []
    refs = [p for p in profiles.get(hkey(row["issuer"]), []) if not (exclude_source and p["src"] == row["source"])]
    if not refs:
        return None, None, []
    diffs_doc = [a for a in DOC_ATTRS if not any(_same(row.get(a), p[a], a) for p in refs)]
    diffs_qr = [a for a in QR_ATTRS if not any(_same(row.get(a), p[a], a) for p in refs)]
    return bool(diffs_doc), bool(diffs_qr), diffs_doc + diffs_qr


def evaluate(row):
    out = {}
    for name, _, _, fn in INDICATORS:
        try:
            v = fn(row)
        except Exception:
            v = None
        out[name] = None if v is None else bool(v)
    return out
