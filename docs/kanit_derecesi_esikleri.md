# Kanıt Derecesi Eşikleri (deneyden önce tanımlanmıştır)

**Tanım tarihi:** 2. hafta, gösterge deneyi (3. hafta) çalıştırılmadan önce. Eşikler sonuçlara göre değiştirilmez.

Her gösterge için masum belgelerde (orijinaller + B1–B4 dönüşümleri) gözlenen yanlış alarm sayısı *k* ve
masum belge sayısı *n* üzerinden %95 Clopper–Pearson üst sınırı hesaplanır.

| Derece | Koşul | Rapordaki anlamı |
|---|---|---|
| **Güçlü kanıt** | üst sınır ≤ %1 | Masum işlemlerde neredeyse hiç görülmeyen iz |
| **Destekleyici bulgu** | üst sınır ≤ %5 | Tek başına kesin değil, başka bulguyla birlikte değerlendirilir |
| **Şüphe göstergesi** | aksi hâlde | Masum işlemlerde de sık görülür; tek başına sonuç çıkarılmaz |

Kurallar:
1. Hiç yanlış alarm görülmemesi "sıfır" olarak değil, üst sınırla raporlanır (ör. 0/438 → ≤ %0,8).
2. Tespit oranları kaynak belge bazında gruplanmış bootstrap (%95 GA) ile verilir; aynı faturadan türeyen dosyalar bağımsız sayılmaz.
3. Toplu skor için eşik, masum belgelerde yanlış alarm %1 ve %5'i aşmayacak biçimde seçilir.
4. Deneyden sonra eklenen her gösterge ayrı satırda "sonradan eklendi" notuyla raporlanır.

Uygulama: `efqr/indicators.py` (`STRONG_MAX = 0.01`, `SUPPORT_MAX = 0.05`, `grade()`).

## Sonradan eklenen göstergeler

| Gösterge | Eklenme | Neden | Masum yanlış alarm |
|---|---|---|---|
| `I_digit_font` — yalnızca rakam/tutar basan font | 3. hafta, deney sonuçları incelendikten sonra | A2/A3 saldırılarının tutarı yeniden yazarken yeni bir font eklediği görüldü | 6/438 (üst sınır %3,0 → destekleyici) |

Bu gösterge aynı veri üzerinde seçildiği için sonuçlar "önceden tanımlı" ve "+ sonradan eklenen" olarak
iki ayrı satırda raporlanır; bağımsız faturalarla yeniden sınanması gerekir.
