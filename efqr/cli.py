"""Komut satırı aracı: bir PDF e-Arşiv faturasını inceleyip HTML adli rapor üretir.

Kullanım:
  python -m efqr.cli fatura.pdf -o rapor.html [--ocr] [--kalibrasyon sonuclar/gosterge_tablosu.csv]
                                             [--profiller sonuclar/profiller.json]
"""
import argparse, datetime as dt, html, json, os
import pandas as pd
from . import features, indicators as ind
from .evidence import sha256_file

DERECE_RENK = {"güçlü kanıt": "#b91c1c", "destekleyici bulgu": "#c2410c", "şüphe göstergesi": "#a16207"}


def mask(v):
    s = str(v or "")
    return s if len(s) < 4 else "*" * (len(s) - 2) + s[-2:]


OCR_IND = [
    ("I_ocr_qr", "Karekoddaki tutar sayfada görünmüyor (OCR)",
     lambda r: (r["ocr_qr_mismatches"] or 0) > 0 if r.get("ocr_qr_checked") else None),
    ("I_ocr_hidden", "Metin katmanında olup sayfada görünmeyen tutar (gizli/örtülmüş metin, OCR)",
     lambda r: (r["ocr_hidden_amounts"] or 0) > 0 if r.get("ocr_layer_amounts") else None),
]


def analyze(path, calib_csv=None, profiles_json=None, use_ocr=False, ocr_calib_csv=None):
    f = features.extract_all(path)
    data = f.pop("_qr_data", {}) or {}
    f["source"] = "incelenen"
    if profiles_json and os.path.exists(profiles_json):
        profiles = json.load(open(profiles_json, encoding="utf-8"))
        a, b, d = ind.profile_check(f, profiles, exclude_source=False)
        f["prof_doc_mismatch"], f["prof_qr_mismatch"], f["prof_diffs"] = a, b, ",".join(d)
    ev = ind.evaluate(f)
    calib = {}
    if calib_csv and os.path.exists(calib_csv):
        for r in pd.read_csv(calib_csv).to_dict("records"):
            calib[r["gosterge"]] = r
    findings = []
    for name, grp, desc, _ in ind.INDICATORS:
        v = ev.get(name)
        c = calib.get(name, {})
        findings.append({"gosterge": name, "aciklama": desc, "sonuc": v,
                         "derece": c.get("derece", "kalibre edilmedi"),
                         "fpr_ust95": c.get("fpr_ust95"), "benign_n": c.get("benign_n")})
    if use_ocr:  # Tesseract (Türkçe) gerekir
        from . import ocr
        f.update(ocr.ocr_features(path, data or None))
        oc = {}
        if ocr_calib_csv and os.path.exists(ocr_calib_csv):
            oc = {r["gosterge"]: r for r in pd.read_csv(ocr_calib_csv).to_dict("records")}
        for name, desc, fn in OCR_IND:
            c = oc.get(name, {})
            findings.append({"gosterge": name, "aciklama": desc, "sonuc": fn(f),
                             "derece": c.get("derece", "kalibre edilmedi"),
                             "fpr_ust95": c.get("fpr_ust95"), "benign_n": c.get("benign_n")})
    return f, data, findings


def render(path, f, data, findings):
    pos = [x for x in findings if x["sonuc"]]
    order = {"güçlü kanıt": 0, "destekleyici bulgu": 1, "şüphe göstergesi": 2}
    pos.sort(key=lambda x: order.get(x["derece"], 3))
    if any(x["derece"] == "güçlü kanıt" for x in pos):
        verdict = "Değişiklik yapıldığına dair GÜÇLÜ KANIT bulundu."
    elif any(x["derece"] == "destekleyici bulgu" for x in pos):
        verdict = "Değişikliği destekleyen bulgular var; tek başına kesin değil."
    elif pos:
        verdict = "Yalnızca masum işlemlerde de görülebilen şüphe göstergeleri var."
    else:
        verdict = "Pasif analizde değişiklik izi bulunamadı. Bu, belgenin gerçek olduğunu kanıtlamaz."
    e = html.escape
    rows = "".join(
        f"<tr><td>{e(x['gosterge'])}</td><td>{e(x['aciklama'])}</td>"
        f"<td>{'VAR' if x['sonuc'] else ('—' if x['sonuc'] is None else 'yok')}</td>"
        f"<td style='color:{DERECE_RENK.get(x['derece'], '#555')}'>{e(str(x['derece']))}</td>"
        f"<td>{'' if x['fpr_ust95'] is None or pd.isna(x['fpr_ust95']) else '%' + format(100 * x['fpr_ust95'], '.1f')}</td></tr>"
        for x in findings)
    qr_rows = "".join(f"<tr><td>{e(k)}</td><td>{e(mask(v) if k in ('vkntckn', 'avkntckn', 'ettn') else str(v))}</td></tr>"
                      for k, v in data.items())
    meta = {k: f.get(k) for k in ("producer", "creator", "creation_date", "mod_date", "pdf_header",
                                  "incremental_updates", "n_fonts", "qr_version", "qr_ecc", "qr_mask", "embed",
                                  "img_filter", "n_gib_payloads")}
    meta_rows = "".join(f"<tr><td>{e(k)}</td><td>{e(str(v))}</td></tr>" for k, v in meta.items())
    return f"""<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8"><title>Adli İnceleme Raporu</title>
<style>body{{font-family:Arial,sans-serif;max-width:900px;margin:30px auto;color:#1f2937}}
table{{border-collapse:collapse;width:100%;margin:10px 0 24px}}td,th{{border:1px solid #d1d5db;padding:6px 8px;font-size:13px;text-align:left}}
th{{background:#eef2ff}}h1{{font-size:22px}}h2{{font-size:16px;border-bottom:2px solid #1e3a8a;padding-bottom:4px}}
.v{{padding:12px;background:#f3f4f6;border-left:5px solid #1e3a8a;font-weight:bold}}.n{{font-size:12px;color:#6b7280}}</style></head><body>
<h1>E-Arşiv Fatura Adli İnceleme Raporu</h1>
<table><tr><th>Dosya</th><td>{e(os.path.basename(path))}</td></tr>
<tr><th>SHA-256</th><td><code>{sha256_file(path)}</code></td></tr>
<tr><th>Boyut</th><td>{os.path.getsize(path)} bayt</td></tr>
<tr><th>İnceleme zamanı (UTC)</th><td>{dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')}</td></tr>
<tr><th>Araç</th><td>efqr (pasif analiz, dosya değiştirilmedi)</td></tr></table>
<div class="v">{e(verdict)}</div>
<h2>Bulgular</h2><table><tr><th>Gösterge</th><th>Açıklama</th><th>Sonuç</th><th>Kanıt derecesi</th><th>Masum işlemde yanlış alarm (üst %95)</th></tr>{rows}</table>
<p class="n">Kanıt dereceleri, deneyden önce tanımlanan eşiklere göre masum dönüşümlerde (B1–B4) ölçülen yanlış alarm oranından gelir:
güçlü ≤ %1, destekleyici ≤ %5 (Clopper–Pearson %95 üst sınırı).</p>
<h2>Karekod içeriği (maskelenmiş)</h2><table>{qr_rows or '<tr><td>Karekod okunamadı</td></tr>'}</table>
<h2>Teknik özet</h2><table>{meta_rows}</table>
<p class="n">Bu rapor yalnızca pasif göstergelere dayanır. Kesin doğrulama için GİB e-Arşiv sorgusu yapılmalıdır;
karekod imzasız olduğundan içeriği tek başına doğruluk kanıtı değildir.</p></body></html>"""


def main():
    ap = argparse.ArgumentParser(description="E-Arşiv fatura PDF adli analiz aracı")
    ap.add_argument("pdf")
    ap.add_argument("-o", "--cikti", default="rapor.html")
    ap.add_argument("--kalibrasyon", default="sonuclar/hafta3/gosterge_tablosu.csv")
    ap.add_argument("--profiller", default="sonuclar/hafta3/profiller.json")
    ap.add_argument("--ocr", action="store_true", help="görünen metni Tesseract ile okuyup karşılaştır")
    ap.add_argument("--ocr-kalibrasyon", default="sonuclar/hafta4/ocr_kalibrasyon.csv")
    a = ap.parse_args()
    f, data, findings = analyze(a.pdf, a.kalibrasyon, a.profiller, a.ocr, a.ocr_kalibrasyon)
    open(a.cikti, "w", encoding="utf-8").write(render(a.pdf, f, data, findings))
    print(f"Rapor yazıldı: {a.cikti}")
    for x in findings:
        if x["sonuc"]:
            print(f"  [{x['derece']}] {x['aciklama']}")


if __name__ == "__main__":
    main()
