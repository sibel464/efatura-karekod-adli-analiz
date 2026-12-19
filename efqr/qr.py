"""Karekod bulma, çözme, JSON ayrıştırma ve kodlama/gömme özelliklerinin çıkarılması.

Kodlama özellikleri (sürüm, hata düzeltme seviyesi, maske) zbar tarafından verilmediği için
karekodun modül ızgarası görüntüden yeniden örneklenir ve biçim bilgisi (format information)
BCH koduna göre okunur.
"""
import hashlib, json, re
import cv2, numpy as np, pymupdf
try:  # zbar sistem kütüphanesi yoksa (ör. Colab'da apt başarısız) zxing-cpp kullanılır
    from pyzbar import pyzbar
except ImportError:
    pyzbar = None
    import zxingcpp

ECC_NAMES = {0b01: "L", 0b00: "M", 0b11: "Q", 0b10: "H"}


def _bch_format(data5):
    g = 0b10100110111
    v = data5 << 10
    for i in range(14, 9, -1):
        if v & (1 << i):
            v ^= g << (i - 10)
    return ((data5 << 10) | v) ^ 0b101010000010010


VALID_FORMATS = {_bch_format(d): d for d in range(32)}

# ---------------------------------------------------------------- görüntü

def render_gray(page, dpi):
    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY, alpha=False)
    return np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w).copy()


def _decode_img(img):
    out, seen = [], set()
    if pyzbar is not None:
        for d in pyzbar.decode(img, symbols=[pyzbar.ZBarSymbol.QRCODE]):
            pts = np.array([(p.x, p.y) for p in d.polygon], np.float32)
            out.append((d.data, pts)); seen.add(d.data)
    else:
        for k in zxingcpp.read_barcodes(img, formats=zxingcpp.BarcodeFormat.QRCode):
            p = k.position
            pts = np.float32([(c.x, c.y) for c in (p.top_left, p.top_right, p.bottom_right, p.bottom_left)])
            out.append((k.text.encode("utf-8"), pts)); seen.add(k.text.encode("utf-8"))
    try:
        ok, texts, pts, _ = cv2.QRCodeDetector().detectAndDecodeMulti(img)
    except cv2.error:
        ok = False
    if ok:
        for t, p in zip(texts, pts):
            b = t.encode("utf-8")
            if t and b not in seen:
                out.append((b, p.astype(np.float32)))
    return out


def _image_candidates(doc, page):
    """Sayfadaki gömülü görüntüleri doğrudan çözmeyi dener (render kaybı olmadan)."""
    for info in page.get_image_info(xrefs=True):
        if not info.get("xref") or min(info["width"], info["height"]) < 21:
            continue
        try:
            pix = pymupdf.Pixmap(doc, info["xref"])
            if pix.alpha:
                pix = pymupdf.Pixmap(pix, 0)
            if pix.n > 1:
                pix = pymupdf.Pixmap(pymupdf.csGRAY, pix)
        except Exception:
            continue
        im = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w)
        for sc in (1, 3):
            big = cv2.resize(im, None, fx=sc, fy=sc, interpolation=cv2.INTER_NEAREST) if sc > 1 else im
            big = cv2.copyMakeBorder(big, 30, 30, 30, 30, cv2.BORDER_CONSTANT, value=255)
            for raw, pts in _decode_img(big):
                yield raw, info, big, pts


def _order_corners(pts):
    hull = cv2.convexHull(pts.reshape(-1, 1, 2)).reshape(-1, 2)
    if len(hull) > 4:
        rect = cv2.minAreaRect(hull)
        hull = cv2.boxPoints(rect)
    s, d = hull.sum(1), np.diff(hull, axis=1).ravel()
    return np.array([hull[np.argmin(s)], hull[np.argmin(d)], hull[np.argmax(s)], hull[np.argmax(d)]], np.float32)


FINDER = np.array([[1, 1, 1, 1, 1, 1, 1], [1, 0, 0, 0, 0, 0, 1], [1, 0, 1, 1, 1, 0, 1], [1, 0, 1, 1, 1, 0, 1],
                   [1, 0, 1, 1, 1, 0, 1], [1, 0, 0, 0, 0, 0, 1], [1, 1, 1, 1, 1, 1, 1]])


def _grid(img, corners, n, cell=8):
    size = n * cell
    dst = np.array([[0, 0], [size, 0], [size, size], [0, size]], np.float32)
    m = cv2.getPerspectiveTransform(corners, dst)
    w = cv2.warpPerspective(img, m, (size, size), flags=cv2.INTER_AREA, borderValue=255)
    _, b = cv2.threshold(w, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    c = cell // 2
    sub = b[c - 2:size:cell, c - 2:size:cell][:n, :n].astype(np.float32)
    for dy in range(-1, 2):
        for dx in range(-1, 2):
            if dx or dy:
                sub += b[c + dy:size:cell, c + dx:size:cell][:n, :n]
    return (sub / 9 < 128).astype(np.uint8)  # 1 = koyu


def _grid_score(g):
    n = g.shape[0]
    s = (g[:7, :7] == FINDER).mean() + (g[:7, -7:] == FINDER).mean() + (g[-7:, :7] == FINDER).mean()
    t = np.array([(i + 1) % 2 for i in range(8, n - 8)])
    s += (g[6, 8:n - 8] == t).mean() + (g[8:n - 8, 6] == t).mean()
    return s / 5


def _read_format(g):
    bits = [g[8, c] for c in range(6)] + [g[8, 7], g[8, 8], g[7, 8]] + [g[r, 8] for r in range(5, -1, -1)]
    v = 0
    for b in bits:
        v = (v << 1) | int(b)
    best, dist = None, 99
    for code, data in VALID_FORMATS.items():
        d = bin(code ^ v).count("1")
        if d < dist:
            best, dist = data, d
    if dist > 3:
        return None, None, dist
    return ECC_NAMES[best >> 3], best & 0b111, dist


def encoding_features(img, pts):
    """Görüntüdeki karekodun sürümü, hata düzeltme seviyesi ve maskesi."""
    corners = _order_corners(pts)
    side = np.linalg.norm(corners[1] - corners[0])
    if side < 400:  # küçük görüntüleri büyüt (modül başına yeterli piksel)
        k = int(np.ceil(400 / max(side, 1)))
        img = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_NEAREST)
        corners, side = corners * k, side * k
    best = (0, None, None)
    for ver in range(1, 26):
        n = 17 + 4 * ver
        if side / n < 1.5:
            break
        g = _grid(img, corners, n)
        for rot in range(4):
            gr = np.rot90(g, rot)
            sc = _grid_score(gr)
            if sc > best[0]:
                best = (sc, ver, gr)
    sc, ver, g = best
    if ver is None or sc < 0.85:
        return {"qr_version": None, "qr_ecc": None, "qr_mask": None, "grid_score": round(float(sc), 3)}
    ecc, mask, dist = _read_format(g)
    return {"qr_version": ver, "qr_ecc": ecc, "qr_mask": mask, "grid_score": round(float(sc), 3),
            "format_bit_errors": dist, "module_px": round(float(side / (17 + 4 * ver)), 2)}


# ---------------------------------------------------------------- JSON

def parse_payload(raw: bytes):
    txt = raw.decode("utf-8", "replace")
    if raw.startswith(b"\xef\xbb\xbf"):
        txt = txt[1:]
    fmt = {
        "leading_ws": bool(re.match(r"\s", txt)),
        "has_newline": "\n" in txt,
        "space_after_colon": bool(re.search(r'":\s', txt)),
        "space_after_comma": bool(re.search(r'",\s"', txt)),
        "padded_values": bool(re.search(r'\s"[,}]', txt)),
        "length": len(raw),
    }
    s = txt.strip()
    data, ok = None, False
    for cand in (s, re.sub(r",\s*}", "}", s), s.replace("'", '"')):
        try:
            data = json.loads(cand, strict=False)
            ok = isinstance(data, dict)
            break
        except Exception:
            continue
    if ok:
        data = {k.strip(): (v.strip() if isinstance(v, str) else v) for k, v in data.items()}
        fmt["key_order"] = ",".join(data.keys())
        nums = [v for v in data.values() if isinstance(v, str) and re.fullmatch(r"-?\d+[.,]\d+", v)]
        fmt["decimal_sep"] = "," if any("," in v for v in nums) else "."
        fmt["decimals"] = max((len(re.split(r"[.,]", v)[1]) for v in nums), default=0)
    fmt["signature"] = hashlib.sha1(json.dumps(
        {k: fmt.get(k) for k in ("leading_ws", "has_newline", "space_after_colon", "space_after_comma",
                                  "padded_values", "key_order", "decimal_sep", "decimals")},
        sort_keys=True).encode()).hexdigest()[:10]
    return (data if ok else None), fmt, txt


def is_gib(data):
    return isinstance(data, dict) and ("vkntckn" in data or "ettn" in data)


# ---------------------------------------------------------------- gömme

def embedding_features(page, bbox_pt):
    """Karekod PDF'e raster görüntü olarak mı, vektör çizim olarak mı gömülmüş?"""
    r = pymupdf.Rect(bbox_pt)
    area = max(r.get_area(), 1e-6)
    feats = {"embed": "vector", "img_w": None, "img_h": None, "img_filter": None, "img_eff_dpi": None}
    for info in page.get_image_info(xrefs=True):
        ib = pymupdf.Rect(info["bbox"])
        inter = ib & r
        if inter.is_empty or inter.get_area() / area < 0.8:
            continue
        feats.update(embed="raster", img_w=info["width"], img_h=info["height"],
                     img_eff_dpi=round(info["width"] / max(ib.width, 1e-6) * 72, 1))
        xref = info.get("xref") or 0
        if xref:
            filt = page.parent.xref_get_key(xref, "Filter")
            feats["img_filter"] = filt[1] if filt[0] != "null" else "none"
        else:
            feats["img_filter"] = "inline"
        break
    if feats["embed"] == "vector":
        spans = [sp for b in page.get_text("dict", clip=r)["blocks"] for l in b.get("lines", [])
                 for sp in l["spans"] if sp["text"].strip()]
        if spans:
            feats.update(embed="font", qr_font=spans[0]["font"], font_rows=len(spans))
            spans = None
    if feats["embed"] == "vector":
        paths = [d for d in page.get_drawings() if pymupdf.Rect(d["rect"]).intersects(r)]
        feats["vector_paths"] = len(paths)
        feats["vector_items"] = sum(len(d["items"]) for d in paths)
        if not paths:
            feats["embed"] = "unknown"
    pw, ph = page.rect.width, page.rect.height
    feats.update(bbox=[round(v, 2) for v in r], pos_x=round(r.x0 / pw, 3), pos_y=round(r.y0 / ph, 3), size_rel=round(r.width / pw, 3))
    return feats


# ---------------------------------------------------------------- ana fonksiyon

def _result(page, data, fmt, txt, bbox, img, pts, how, pno):
    res = {"qr_found": True, "page": pno, "decoded_from": how, "json_ok": data is not None,
           "data": data, "raw_text": txt, "fmt": fmt}
    res.update(encoding_features(img, pts))
    res.update(embedding_features(page, bbox))
    return res


def extract(pdf_path, dpis=(300, 600, 900)):
    """PDF'teki GİB karekodunu bulur.

    Öncelik, sayfada GÖRÜNEN karekoddadır (telefonla okutulan içerik). Gömülü görüntülerden doğrudan
    okunan içerikler de toplanır; birden fazla farklı GİB içeriği varsa (ör. üstü örtülmüş eski karekod)
    'n_gib_payloads' > 1 olur. Dönüş: dict (bulunamazsa qr_found=False).
    """
    doc = pymupdf.open(pdf_path)
    others, payloads = set(), {}
    visible = embedded = None

    def check(raw):
        data, fmt, txt = parse_payload(raw)
        if is_gib(data) or is_gib_text(txt):
            payloads.setdefault(txt.strip(), 0)
            payloads[txt.strip()] += 1
            return data, fmt, txt
        others.add(txt.strip()[:60])
        return None

    for pno, page in enumerate(doc):
        for raw, info, img, pts in _image_candidates(doc, page):
            r = check(raw)
            if r and embedded is None:
                embedded = (page, r, info["bbox"], img, pts, "gomulu_goruntu", pno)
        for dpi in dpis:
            img = render_gray(page, dpi)
            hit = False
            for raw, pts in _decode_img(img):
                r = check(raw)
                if r and visible is None:
                    sc = 72 / dpi
                    (x0, y0), (x1, y1) = pts.min(0) * sc, pts.max(0) * sc
                    visible = (page, r, (x0, y0, x1, y1), img, pts, f"render_{dpi}dpi", pno)
                    hit = True
            if hit:
                break
    chosen = None
    if visible and embedded and visible[1][2].strip() == embedded[1][2].strip():
        chosen = embedded  # aynı içerik: gömülü görüntü daha hassas ölçüm verir
    else:
        chosen = visible or embedded
    if not chosen:
        return {"qr_found": False, "other_codes": len(others), "other_sample": sorted(others)[:2],
                "n_gib_payloads": 0}
    page, r, bbox, img, pts, how, pno = chosen
    res = _result(page, *r, bbox, img, pts, how, pno)
    res["n_gib_payloads"] = len(payloads)
    res["visible_found"] = visible is not None
    res["visible_differs_embedded"] = bool(visible and embedded and
                                           visible[1][2].strip() != embedded[1][2].strip())
    return res


def is_gib_text(txt):
    return '"vkntckn"' in txt or '"ettn"' in txt
