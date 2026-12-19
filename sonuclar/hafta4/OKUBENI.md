# 4. hafta: bağımsız (holdout) test

Deney bittikten sonra toplanan, ana kümede bulunmayan 35 yeni fatura PDF'i (32'sinde karekod; 28 düzenleyici, 24'ü ana kümede yok).
Göstergeler ve eşikler 3. haftadaki hâliyle **dondurulmuştur**; bu kümede hiçbir ayar yapılmamıştır.

- Masum dönüşüm: 192 dosya (B1–B4b), saldırı: 160 dosya (A0–A4)
- Önceden tanımlı kural: F1 0,725 (yanlış alarm 7/192)
- + rakam fontu: F1 0,872 (yanlış alarm 7/192; A2/A3 0,72)
- Yalnız rakam fontu: 192 masum dosyada 0 yanlış alarm
- B1–A3 eşleştirilmiş karşılaştırma (rakam fontu): 22/0, McNemar p = 4,8·10⁻⁷

Ayrıntı: `bagimsiz_test.csv` (parantez içi değerler grup bootstrap %95 güven aralığıdır).
Faturalar kişisel veri içerdiği için (KVKK) depoya eklenmemiştir.
