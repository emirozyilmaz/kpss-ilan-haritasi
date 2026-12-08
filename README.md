# KPSS Önlisans İlan Haritası

2 yıllık **Bilgisayar Programcılığı** mezununun başvurabileceği kamu personel ilanlarını resmî
kaynaklardan toplar ve Türkiye il haritasında gösterir.

## Çalıştırma

OCR için (taranmış PDF ilanları): `winget install UB-Mannheim.TesseractOCR` ve
`tessdata/tur.traineddata` (tesseract-ocr/tessdata_fast deposundan; git'e girmez).
OCR sonuçları PDF'in yanına `.ocr.txt` olarak önbelleğe yazılır.

```powershell
python -m pip install pdfplumber requests pytesseract numpy
python -I -X utf8 toplayici/resmigazete.py --gun 30   # son 30 günün Resmî Gazete ilanları
python -I -X utf8 toplayici/birlestir.py              # web/veri/ilanlar.json üretir
python -m http.server 8765 -d web                     # http://localhost:8765
```

İndirilen PDF'ler `data/raw/` altında önbelleğe alınır (git'e girmez); tekrar çalıştırma
yalnız yeni günleri indirir. İstekler arası 1,5 sn beklenir.

## Otomatik güncelleme (GitHub Pages)

`.github/workflows/guncelle.yml` her saat (xx:17) çalışır; bugünün ve dünün RG indeksi her seferinde yeniden çekilir, PDF önbelleği günde bir kez kaydedilir: testler → son 60 günün RG ilanları
(PDF ve OCR önbelleği `actions/cache` ile korunur) → `birlestir.py` → `web/` klasörü Pages'e yayınlanır.
Kayıt sayısı 0 ise ya da bir adım hata verirse yayın yapılmaz, önceki site kalır. Elle çalıştırmak için:
Actions → "İlanları güncelle ve yayınla" → Run workflow.

### Kariyer Kapısı yerel toplama

`api.kariyerkapisi.gov.tr` GitHub'ın yurt dışı sunucularına yanıt vermiyor. Bu yüzden Kariyer Kapısı ilanları
kullanıcının bilgisayarında (Türkiye) ayrı bir klonda (`D:\projects\kpss-kk`) Görev Zamanlayıcı ile saatlik (xx:05)
toplanır: `araclar/kk_yerel.ps1` → `data/kk_ilanlar.json` + `data/kk_durum.json` commit/push. CI önce kendisi dener;
olmazsa depodaki dosyayı **6 saatten yeniyse** kullanır, değilse KK verisi atlanır. Günlük: `kpss-kk/kk-log.txt`.
Görev adı: `KPSS Kariyer Kapisi` (`schtasks /Query /TN "KPSS Kariyer Kapisi"`).

## Kaynaklar ve durumları

| Kaynak | Durum |
|---|---|
| Resmî Gazete – Çeşitli İlanlar (`resmigazete.gov.tr/ilanlar/eskiilanlar/...-4.htm`) | **Çalışıyor.** Günlük indeks + ilan PDF'leri. |
| ÖSYM KPSS tercih kılavuzları | Site otomatik indirmeyi engelliyor → kılavuz elle indirilip `data/raw/osym/` altına konacak; ayrıştırıcı yazılacak. |
| ilan.gov.tr | Veri servisi otomatik isteklere 403 veriyor; resmî API/RSS yok (08.12.2026 araştırması); kullanılmıyor. RG'de yayımlanmayan ilanlar kaçabilir (kapsam kısmi). |
| Kariyer Kapısı | Resmî API/RSS/açık veri yok; başvuru e-Devlet girişli. Bağlanmadı. |
| İlçe sınırları | geoBoundaries TUR ADM2 + ADM1 2021 (OpenStreetMap, **ODbL 1.0**, © OpenStreetMap katkıcıları). `toplayici/ilceler.py` ile il başına `web/veri/ilceler/<slug>.json` (973 ilçe). Kaynak: `https://www.geoboundaries.org/api/current/gbOpen/TUR/ADM2/` (simplified GeoJSON). |

## Sınıflandırma (`toplayici/resmigazete.py`)

- **uygun**: önlisans + Bilgisayar Programcılığı aynı şartta geçiyor, ya da "herhangi bir önlisans programı" mezunu alınıyor.
- **olasi**: önlisans kadrosu var ama bölüm farklı/kontrol gerekli; ya da yalnız KPSS P93 isteniyor.
- **incelenmeli**: PDF taranmış görüntü ve OCR yapılamadı (Tesseract yoksa).
- Taranmış PDF'lerde önce ilk görüntü sayfası OCR'lanır; personel ipucu (alım, sınav, KPSS, sözleşmeli…) yoksa
  ilan elenir, varsa tüm sayfalar (en çok 40) okunur. OCR metninden il tahmini yapılmaz; yıl okuma hatası düzeltilir.
- `data/elle_dogrulanan.json`: elle doğrulanmış kayıtlar otomatik sonucu ezer.
- Akademik (öğretim üyesi/elemanı) ve iptal ilanları elenir.
- İl: kurum adından ("X İli", "X Valiliği"), yoksa görev yeri kalıbından; birden çok il veya belirsizse boş bırakılır ("Konumu belirsiz" listesi).

## Veri modeli (`data/rg_ilanlar.json`)

Eski alanlar (`id, kaynak, kurum, baslik, il, ilce, yayin_tarihi, son_basvuru, durum, nedenler, ozet, url`) aynen kalır. Yeni alanlar:

- **Birleşik PDF bölme**: bir PDF'te sayfa başı `<Kurum>dan/den:` ile başlıyorsa her parça ayrı kayıt olur
  (`toplayici/resmigazete.py: bol`). Bölünen PDF'lerde `id` = `rg-<hash>-<parça no>`, `url` aynı PDF'i gösterir,
  `sayfa: [ilk, son]` (1 tabanlı, uçlar dahil). Bölünmeyen kayıtlarda `sayfa` yoktur, `id` değişmez.
- `iller`: `[{"il", "adet", "pozisyon", "uygun_pozisyon", "kaynak": "tablo|metin|elle", "merkez"?: true}]`
  - `merkez: true`: tabloda "MERKEZ" satırı; kurumun merkezi olan Ankara'ya eşlenir.
  - `uygun_pozisyon`: pozisyonun kadro şartı Bilgisayar Programcılığı mezununa açık mı (`true/false/null`; emin değilsek `null`).
- `il_durumu`:
  - `kesin`: il x pozisyon eşlemesi tablodan doğrulandı (tüm il adları tam eşleşti, tüm hücreler okundu, sütun başlıkları
    ilandaki "X (Başlık) pozisyonu" adlarıyla eşleşti ve hücre toplamı ilandaki "toplam N" ile tuttu).
  - `aday`: il adları görev yeri bölümünde geçiyor ama pozisyon eşlemesi çıkarılamadı; `pozisyon`/`adet` = `null`.
  - `yok`: il listesi bulunamadı (kurumdan gelen tek `il` alanı varsa o geçerlidir).
- `il`: tek il varsa o, birden çok il varsa `null`. `tablo_sorunlari`: kesin yazılamamasının nedenleri (varsa).
- Tablo çıkarma `toplayici/tablo.py`: metinli PDF'te `pdfplumber.extract_tables`; taranmışta ızgara çizgileri +
  Tesseract `image_to_data` (sol sütun il adları, sayı hücreleri x konumuyla, başlıklar 90 derece döndürülüp). Sonuç
  `<pdf>.tablo.json` önbelleğine yazılır.
- `data/elle_dogrulanan.json`: `url` + `sayfa` ile eşlenir (sayfa yoksa PDF'in tüm kayıtları); elle kayıt otomatik sonucu ezer.
  `"durum": "elendi"` olan kayıt yayımlanmaz (elle incelemede bölüme kapalı bulunan ilan). Hiçbir kayda eşleşmeyen
  düzeltme için `birlestir.py` UYARI basar.

## Testler

```powershell
python -m pip install pytest
python -m pytest tests -q
python -I -X utf8 tests/regresyon_karsilastir.py   # data/rg_ilanlar.onceki.json ile fark listesi
```

Bu bir yardımcı araçtır; başvuru öncesi resmî ilan metni mutlaka okunmalıdır.
