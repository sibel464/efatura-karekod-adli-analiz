"""Masum (iyi niyetli) dönüşümler B1–B4: sahtecilik içermeyen, günlük hayatta faturaya yapılan işlemler."""
import io, os, shutil, subprocess, tempfile
import pikepdf, pymupdf
from PIL import Image


def _run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)


def b1_print_to_pdf(src, dst):
    """B1: 'PDF olarak yazdır' — belge yeniden çizilip yeni bir PDF üretilir (Poppler/cairo)."""
    _run(["pdftocairo", "-pdf", src, dst])


def b1_libreoffice(src, dst):
    """B1 (gerçek araç alt kümesi): LibreOffice Draw ile açıp PDF olarak dışa aktarma."""
    with tempfile.TemporaryDirectory() as td:
        tmp = os.path.join(td, "in.pdf")
        shutil.copyfile(src, tmp)
        _run(["soffice", "--headless", "--infilter=draw_pdf_import", "--convert-to", "pdf:draw_pdf_Export",
              "--outdir", os.path.join(td, "o"), tmp])
        shutil.move(os.path.join(td, "o", "in.pdf"), dst)


def b2_recompress(src, dst, jpeg_quality=70):
    """B2: 'PDF küçültme' — görüntüler JPEG olarak yeniden sıkıştırılır, akışlar yeniden paketlenir."""
    with pikepdf.open(src) as pdf:
        for page in pdf.pages:
            for name, raw in list(page.images.items()):
                try:
                    pim = pikepdf.PdfImage(raw)
                    if pim.width < 32 or pim.height < 32:
                        continue
                    im = pim.as_pil_image()
                    if im.mode not in ("RGB", "L"):
                        im = im.convert("RGB")
                    buf = io.BytesIO()
                    im.save(buf, "JPEG", quality=jpeg_quality)
                    raw.write(buf.getvalue(), filter=pikepdf.Name.DCTDecode)
                    raw.ColorSpace = pikepdf.Name.DeviceGray if im.mode == "L" else pikepdf.Name.DeviceRGB
                    raw.BitsPerComponent = 8
                    for k in ("/DecodeParms", "/SMask", "/Decode"):
                        if k in raw and k != "/SMask":
                            del raw[k]
                except Exception:
                    continue
        pdf.save(dst, compress_streams=True, recompress_flate=True,
                 object_stream_mode=pikepdf.ObjectStreamMode.generate)


def b3_merge_split(src, other, dst):
    """B3: iki faturayı birleştirip ilk belgenin sayfalarını yeniden ayırma (qpdf)."""
    with tempfile.TemporaryDirectory() as td:
        merged = os.path.join(td, "m.pdf")
        _run(["qpdf", "--empty", "--pages", src, other, "--", merged])
        n = len(pikepdf.open(src).pages)
        _run(["qpdf", merged, "--pages", merged, f"1-{n}", "--", dst])


def b4_resave(src, dst):
    """B4: 'Farklı kaydet' — belge açılıp değiştirilmeden yeniden kaydedilir (tam yeniden yazım)."""
    with pikepdf.open(src) as pdf:
        pdf.save(dst)


def b4_annotate(src, dst):
    """B4b: kullanıcı faturaya not/vurgu ekleyip kaydeder (görüntüleyicilerin yaptığı gibi artımlı)."""
    shutil.copyfile(src, dst)
    doc = pymupdf.open(dst)
    page = doc[0]
    r = page.rect
    page.add_text_annot((r.width - 40, 20), "ödendi")
    doc.save(dst, incremental=True, encryption=pymupdf.PDF_ENCRYPT_KEEP)


BENIGN = {
    "B1": lambda s, d, **k: b1_print_to_pdf(s, d),
    "B2": lambda s, d, **k: b2_recompress(s, d),
    "B3": lambda s, d, other=None, **k: b3_merge_split(s, other, d),
    "B4": lambda s, d, **k: b4_resave(s, d),
    "B4b": lambda s, d, **k: b4_annotate(s, d),
}
