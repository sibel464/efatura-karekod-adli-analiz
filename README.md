# İmzasız E-Fatura Karekodlarının Adli Güvenilirliği

**YZM365 Adli Bilişim – Dönem Projesi** · Sibel Yeter (231118056)

Saldırgan yeteneği (A0–A4) ve masum dönüşümler (B1–B4) üzerine deneysel bir analiz: imzasız e-Arşiv
karekodları PDF faturalarda pasif olarak ne ölçüde doğrulanabilir?

## Durum

| Hafta | Hedef | Durum |
|---|---|---|
| 1 | H1 Fizibilite · H2 delil zinciri, veri toplama, B1–B4 | ✅ |
| 2 | H2 A0–A4, gerçek araç alt kümesi · H3/H4 göstergeler ve eşik tanımı | ✅ |
| 3 | H3 Gösterge deneyi, B1–A3 testi, parmak izi | ✅ |
| 4 | H4 Kanıt derecelendirmeli HTML rapor aracı · bağımsız test · OCR karşılaştırması | ✅ |

## Modüller

| Dosya | Görev |
|---|---|
| `efqr/evidence.py` | SHA-256, salt okunur arşiv, zincirlenmiş işlem günlüğü ve bütünlük doğrulaması (ISO/IEC 27037 ilkeleri) |
| `efqr/qr.py` | Karekod bulma/çözme (gömülü görüntü + sayfa görüntüsü), JSON biçim imzası, sürüm/ECC/maske (biçim bitlerinden BCH ile), gömme biçimi (raster/vektör/font) |
| `efqr/features.py` | PDF yapısı, metaveri, zaman çizelgesi, karekod–görünen metin tutarlılığı |
| `efqr/transforms.py` | Masum dönüşümler: B1 PDF olarak yazdır, B2 yeniden sıkıştırma, B3 birleştir/ayır, B4 yeniden kaydet, B4b not ekleme |
| `efqr/extract_batch.py` | Paralel öznitelik çıkarımı |
| `efqr/indicators.py` | Göstergeler, düzenleyici profili, deneyden önce tanımlı kanıt derecesi eşikleri |
| `docs/kanit_derecesi_esikleri.md` | Eşik tanım belgesi |
| `efqr/ocr.py` | Görünen metnin OCR ile okunması (Tesseract, Türkçe); karekod tutarı ve metin katmanıyla karşılaştırma |
| `efqr/cli.py` | Komut satırı aracı: PDF'ten SHA-256, bulgular ve kanıt derecesiyle HTML adli rapor |
| `efqr/experiment.py` | Gösterge deneyi, gruplu bootstrap, B1–A3 testi, parmak izi |
| `notebooks/hafta3_deney.ipynb` | 3. hafta akışı |
| `notebooks/hafta2_veri_kumesi_gostergeler.ipynb` | 2. hafta akışı |
| `notebooks/hafta1_fizibilite.ipynb` | 1. hafta akışı (Colab) |

## 1. hafta sonuçları

- 89 dosya alındı → 85 benzersiz PDF arşivlendi (3 kopya, 1 kapsam dışı).
- 85 PDF'in 73'ünde GİB karekodu çözüldü; 59 farklı düzenleyici; biçim bitleri 73/73 hatasız.
- B1–B4 ile 365 masum dosya üretildi; karekod hepsinde okunabildi.
- Maskelenmiş ölçüm tablosu: [`sonuclar/hafta1_fizibilite_olcum.csv`](sonuclar/hafta1_fizibilite_olcum.csv)

## 2. hafta sonuçları

- Saldırı kümesi: A0, A1, A2, A3 (73'er) ve A4 (15) → 307 dosya; masum küme B1–B4b → 365 dosya ([özet](sonuclar/hafta2_veri_kumesi_ozeti.csv)).
- Gerçek araç alt kümesi ([tablo](sonuclar/hafta2_gercek_arac_alt_kumesi.csv)): Poppler 18/18 karekod okundu; LibreOffice 21 denemenin 18'ini dönüştürdü (3 Qt/wkhtmltopdf belgesi açılamadı), 14'ünde karekod okundu — fontla çizilmiş Türk Telekom karekodları (4) LibreOffice'te kayboluyor.
- Saldırı üretim modülü sorumlu açıklama gereği bu depoda yayımlanmaz; istenirse öğretim üyesine sunulur.

## 3. hafta sonuçları

| Karar kuralı | Masum yanlış alarm | A0 | A1 | A2 | A3 | A4 |
|---|---|---|---|---|---|---|
| Önceden tanımlı göstergeler | 12/438 (%2,7) | 1,00 | 1,00 | 0,14 | 0,21 | 0,55 |
| + rakam fontu (sonradan eklendi) | 18/438 (%4,1) | 1,00 | 1,00 | 0,70 | 0,75 | 0,55 |

- Karşılaştırma tabanları (yalnız metaveri/yapı, [3] tarzı profil) %1 ve %5 yanlış alarmda hiçbir saldırıyı yakalayamadı.
- B1–A3: rakam fontu 42/0 (McNemar p < 0,001); rastgele orman AUC 0,995, permütasyon p = 0,005.
- Parmak izi hipotezi kısmen kabul: ECC, JSON imzası, gömme ve üretici aynı düzenleyicide %100 sabit; 59 düzenleyicide 31 profil.
- Tarayıcı alt kümesi ([tablo](sonuclar/hafta3/gercek_arac_tarayici.csv)): Chrome 9/9 karekodu korudu; 8'inde güçlü/destekleyici alarm yok, rakam fontu hiç yanlış alarm vermedi. Microsoft Print to PDF metin katmanını siliyor.
- A4 bu hafta 15 kaynaktan 73 kaynağa genişletildi. Ayrıntılar: [`sonuclar/hafta3/`](sonuclar/hafta3/)

## 4. hafta sonuçları

- **Bağımsız test** (deneyden sonra toplanan 35 yeni fatura, eşikler dondurulmuş): F1 0,872; rakam fontu 192 masum dosyada 0 yanlış alarm ([ayrıntı](sonuclar/hafta4/)).
- **OCR karşılaştırması** (öneri formundaki görünen metin–metin katmanı kıyası; [tablo](sonuclar/hafta4/ocr_gostergeleri.csv)):
  - *Karekod tutarı sayfada görünmüyor*: 438 masum dosyada 0 yanlış alarm → güçlü kanıt; A0'ı %100 yakalıyor, karekodu da güncelleyen saldırganlarda (A1–A4) etkisiz. Metin katmanı olmayan Microsoft Print to PDF çıktılarında karekod–metin kontrolünü yeniden mümkün kılıyor.
  - *Metin katmanında olup sayfada görünmeyen tutar*: A0/A1'de %100, ancak masum dosyalarda %13,7 yanlış alarm (OCR okuma hataları) → yalnızca şüphe göstergesi.
  - OCR göstergeleri ana karar kuralına eklenmedi (F1 değişmez); HTML araçta `--ocr` ile isteğe bağlıdır.

## Kullanım

```bash
python -m efqr.cli fatura.pdf -o rapor.html          # pasif analiz, HTML adli rapor
python -m efqr.cli fatura.pdf -o rapor.html --ocr    # + görünen metnin OCR karşılaştırması
```

Rapor; dosyanın SHA-256 özetini, her göstergenin sonucunu, kanıt derecesini ve masum işlemlerdeki yanlış alarm
üst sınırını verir; VKN/TCKN ve ETTN maskelenir. Kesin doğrulama için GİB e-Arşiv sorgusu gerekir.

## Kurulum

```bash
sudo apt-get install -y qpdf poppler-utils libzbar0 tesseract-ocr tesseract-ocr-tur
pip install -r requirements.txt
```

## Veri ve KVKK

Faturalar yalnızca açık rıza ile toplanır ve **bu depoda bulunmaz** (`.gitignore`). Paylaşılan tablolarda
VKN/TCKN, ETTN, ad, adres ve özgün dosya adları yer almaz; dosyalar delil numarasıyla (E0001…) anılır.
