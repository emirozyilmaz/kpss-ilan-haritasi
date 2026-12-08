# Proje kartı — KPSS ilan haritası

- **Amaç**: Resmî Gazete personel ilanlarından şart + görev yeri çıkarıp haritada göstermek; insanlar tercih/başvuru için kullanır → **doğruluk birinci öncelik**, bilinmeyen "bilinmiyor" gösterilir, tahmin edilmez.
- **Canlı**: https://emirozyilmaz.github.io/kpss-ilan-haritasi/ (herkese açık depo `emirozyilmaz/kpss-ilan-haritasi`; `main`'e her push yayınlar → büyük işler dalda).
- **Yapı**: `toplayici/resmigazete.py` (indeks + PDF + OCR + sınıflandırma + bölme), `tablo.py` (il×pozisyon tablosu), `ortak.py` (il/ilçe), `kariyerkapisi.py` (Kariyer Kapısı herkese açık uç noktaları → `data/kk_ilanlar.json`), `sartlar.py` (pozisyon şartları), `birlestir.py` (elle düzeltme + RG↔KK tekilleştirme + `web/veri/ilanlar.json`, `surum: 2`), `web/index.html` (tek dosya, Leaflet 1.9.4 + OSM, kütüphane yok).
- **Şema**: `docs/sema-v2.md` (sözleşme; veri ve UI dilimleri buna uyar).
- **Hızlı doğrulama**:
  - `python -X utf8 -m pytest tests -q -p no:cacheprovider` + `node tests/eslestir_test.js`
  - `python -I -X utf8 toplayici/birlestir.py`
  - `python -m http.server 8765 -d web`
- **Tam toplama**: `python -I -X utf8 toplayici/resmigazete.py --gun 60` (yerelde ~30-40 dk, OCR önbellekli).
- **Kısıtlar**: ÖSYM/ilan.gov.tr/Kariyer Kapısı erişim engellerini AŞMA (WAF/403'te dur). İstekler arası 1,5 sn. OCR metninden il tahmini yapma. Akademik/iptal ilanları ele.
- **CI**: `.github/workflows/guncelle.yml` saatlik; test → topla → birleştir → 0 kayıtta yayın yok.
- **Riskli alanlar**: sınıflandırma kuralları (regresyon: `tests/regresyon_karsilastir.py`), elle düzeltmelerin url+sayfa eşlemesi, taranmış PDF OCR.
