# İmzasız E-Fatura Karekodlarının Adli Güvenilirliği

**YZM365 Adli Bilişim – Dönem Projesi** · Sibel Yeter (231118056)

Saldırgan yeteneği (A0–A4) ve masum dönüşümler (B1–B4) üzerine deneysel bir analiz: imzasız e-Arşiv
karekodları PDF faturalarda pasif olarak ne ölçüde doğrulanabilir?

## Durum

| Hafta | Hedef | Durum |
|---|---|---|
| 1 | H1 Fizibilite · H2 delil zinciri, veri toplama, B1–B4 | ✅ |
| 2 | H2 A0–A4, gerçek araç alt kümesi | ⏳ |
| 3 | H3 Gösterge deneyi, B1–A3 testi | ⏳ |
| 4 | H4 Kanıt derecelendirmeli rapor ve prototip | ⏳ |

## Modüller

| Dosya | Görev |
|---|---|
| `efqr/evidence.py` | SHA-256, salt okunur arşiv, zincirlenmiş işlem günlüğü ve bütünlük doğrulaması (ISO/IEC 27037 ilkeleri) |
| `efqr/qr.py` | Karekod bulma/çözme (gömülü görüntü + sayfa görüntüsü), JSON biçim imzası, sürüm/ECC/maske (biçim bitlerinden BCH ile), gömme biçimi (raster/vektör/font) |
| `efqr/features.py` | PDF yapısı, metaveri, zaman çizelgesi, karekod–görünen metin tutarlılığı |
| `efqr/transforms.py` | Masum dönüşümler: B1 PDF olarak yazdır, B2 yeniden sıkıştırma, B3 birleştir/ayır, B4 yeniden kaydet, B4b not ekleme |
| `efqr/extract_batch.py` | Paralel öznitelik çıkarımı |
| `notebooks/hafta1_fizibilite.ipynb` | 1. hafta akışı (Colab) |

## 1. hafta sonuçları

- 89 dosya alındı → 85 benzersiz PDF arşivlendi (3 kopya, 1 kapsam dışı).
- 85 PDF'in 73'ünde GİB karekodu çözüldü; 59 farklı düzenleyici; biçim bitleri 73/73 hatasız.
- B1–B4 ile 365 masum dosya üretildi; karekod hepsinde okunabildi.
- Maskelenmiş ölçüm tablosu: [`sonuclar/hafta1_fizibilite_olcum.csv`](sonuclar/hafta1_fizibilite_olcum.csv)

## Kurulum

```bash
sudo apt-get install -y qpdf poppler-utils libzbar0
pip install -r requirements.txt
```

## Veri ve KVKK

Faturalar yalnızca açık rıza ile toplanır ve **bu depoda bulunmaz** (`.gitignore`). Paylaşılan tablolarda
VKN/TCKN, ETTN, ad, adres ve özgün dosya adları yer almaz; dosyalar delil numarasıyla (E0001…) anılır.
