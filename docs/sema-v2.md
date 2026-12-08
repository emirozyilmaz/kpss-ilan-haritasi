# Veri şeması v2 (sözleşme)

`web/veri/ilanlar.json` → `{"guncelleme": ISO, "surum": 2, "ilanlar": [İlan]}`.
v1 alanları (`id, kaynak, kurum, baslik, il, ilce, yayin_tarihi, son_basvuru, durum, nedenler, ozet, url, sayfa?, iller, il_durumu`)
**aynen kalır**; `durum` = "Bilgisayar Programcılığı önlisans" hazır profilinin sonucu (uygun | olasi | incelenmeli | uygun_degil).
Yeni alanlar eklenir; **`null` = ilandan okunamadı (bilinmiyor)**, boş liste = "yok/şart konmamış" DEĞİLDİR, bilinmiyorsa `null` yazılır.

## İlan (yeni alanlar)

| Alan | Tip | Açıklama |
|---|---|---|
| `kapsam` | `"genel"` | Artık tüm öğrenim düzeylerinin personel ilanları yayımlanır (akademik ve iptal hariç). |
| `kurum_turu` | `bakanlik \| belediye \| universite \| yargi \| ajans_kurul \| diger` | Kurum adından. |
| `kadro_turu` | `"4/B sözleşmeli" \| "657 memur" \| "daimi işçi" \| "geçici işçi" \| "diğer" \| null` | |
| `basvuru_yolu` | `[{"tur": "kariyer_kapisi\|kurum_sitesi\|edevlet\|sahsen\|posta\|eposta\|iskur\|diger", "url"?: str, "not"?: str}] \| null` | İlandan; birden çok olabilir. `null` = okunamadı. |
| `pozisyon_bazli` | bool | `true`: `pozisyonlar` ilandaki pozisyon tablosundan satır satır çıkarıldı. `false`: tek "ilan geneli" kaydı (şartlar ilanın tamamından toplandı; satırlar arası karışma olabilir → UI uyarır). |
| `pozisyonlar` | `[Pozisyon]` | En az 1 öğe. |

## Pozisyon

| Alan | Tip | Açıklama |
|---|---|---|
| `ad` | str \| null | "Tekniker (Bilgisayar)", "Zabıta Memuru"; ilan geneli kaydında null. |
| `adet` | int \| null | |
| `ogrenim` | `["ortaogretim","onlisans","lisans","yukseklisans"]` alt kümesi \| null | Bu pozisyona kabul edilen düzeyler. |
| `bolumler` | [str] \| null | İlandaki bölüm/program adları (ham, kısaltılmış). |
| `herhangi_bolum` | bool \| null | "herhangi bir önlisans programı" vb. |
| `puan_turu` | str \| null | "P3", "P93", "P94", "KPSSP10"… |
| `taban_puan` | number \| null | |
| `yas_ust` | int \| null | En büyük tamamlanmış yaş, dahil (bkz. Netleştirmeler). `dogum_alt` varsa o esas. |
| `dogum_alt` | "YYYY-MM-DD" \| null | "01.01.1991 ve sonrası doğumlu" / "1 Ocak 1991 ve sonrası" / "… tarihinden itibaren doğan" → tarih dahil; "01.01.1992 tarihinden sonra doğmuş" → ertesi gün (1992-01-02). Doğum bağlamı (doğan/doğmuş/doğumlu) şart; takvimde olmayan tarih alınmaz. |
| `cinsiyet` | `"kadin" \| "erkek" \| "hepsi" \| null` | |
| `ehliyet` | [str] \| null | ["B"], ["D","E"]… |
| `boy_min` | `{"erkek": int?, "kadin": int?}` \| null | cm |
| `ozel_kontenjan` | str \| null | "engelli", "eski hükümlü/TMY", "şehit yakını/gazi"… (yalnız bu gruba açık). Pozisyon adından ya da ilan başlığı/ilk paragrafı ilanın tamamını gruba ayırıyorsa tüm pozisyonlara yazılır. |
| `bolumler_tam` | bool, isteğe bağlı | Yalnız `false` yazılır: liste kırpık ("vb.", "gibi", "…") ya da cümle parçası/OCR çöpü öğeler atıldı; yoksa alan yok. |
| `diger` | [str] | Kısa şart notları (askerlik, sertifika, deneyim…), en çok ~6, her biri ≤ 60 karakter. |
| `iller` | [{il, adet}] \| null | Pozisyonun görev yerleri (tablodan); yoksa ilanın `iller`'i geçerli. |
| `kaynak` | `"tablo" \| "metin" \| "elle"` | |

## Netleştirmeler (altın set sonrası, 08.12)
- **`sartlar_okundu`** (pozisyon, bool): pozisyonun şart metni/satırı okunabildi (metinli PDF ya da güvenilir OCR).
  `true` iken **kısıt alanları** (`yas_ust`, `dogum_alt`, `ehliyet`, `boy_min`, `ozel_kontenjan`) `null` ise = "ilanda bu şart yok" (kısıt uygulanmaz).
  `false` iken `null` = okunamadı (bilinmiyor). **Gerekli alanlar** (`ogrenim`, `bolumler`/`herhangi_bolum`, `puan_turu`) için `null` her zaman bilinmiyor.
- **`ozel_kontenjan_ipucu`** (ilan düzeyi, `str | null`; `cikar`/`cikar_metin` çıktısında, kayıtta da taşınır): metinde gruba ayrılmış kontenjan/şart ifadesi var ("eski hükümlü/TMY", "engelli", "şehit yakını/gazi"; birden çoksa virgülle) ama pozisyona bağlanamadı (örn. tablo okunamadı, ilan karışık). Arayüz: ipucu doluyken `ozel_kontenjan` boş pozisyon için özel kontenjan şartı *bilinmiyor* sayılır (profilde özel durum yoksa "uyar" denmez). Standart cümleler ("engelli adaylar sınav salonu", "engelli bulunmamak", 657/48) tetiklemez.
- `bolumler_tam` (pozisyon, bool, isteğe bağlı): `false` = bölüm listesi kısaltılmış/eksik. Eşleştirmede bölüm listede yoksa yalnız `sartlar_okundu === true` ve `bolumler_tam !== false` iken *uymaz*; aksi halde *bilinmiyor* (eksik/OCR listesi yanlış "uymaz" üretmesin).
- Boy: profilde boy girilmediyse kontrol yapılmaz (diğer profil alanları gibi). Özel kontenjan: profilde özel durum yoksa `ozel_kontenjan` dolu pozisyon *uymaz*.
- `cinsiyet`: ilan susuyorsa `"hepsi"`.
- `puan_turu`: **liste** (`["P94","P93"]`); değerler `P3, P93, P94, P10…, EKPSS`; KPSSP3 → P3.
- `yas_ust` = başvurabilecek **en büyük tamamlanmış yaş (dahil)**: "N yaşını doldurmamış" → N-1; "N yaşından gün almamış" → **N-1** (yaklaşım: referans tarih ilanda "ocak ayının 1. günü" gibi olabilir; metinde açık doğum tarihi varsa `dogum_alt` esas alınır; pozisyon `diger`'ine "Yaş sınırı ilandaki referans tarihine göre; ilana bakın" notu düşülür); "N yaşından büyük olmamak" / "N yaşını geçmemiş" → N.
- `iller` içinde "MERKEZ" satırı → `{"il": <kurumun merkez ili, genelde Ankara>, "merkez": true}`.
- **İlan `iller` (pozisyon bazlı ilan, 08.12)**: `pozisyon_bazli: true` ve en az bir pozisyonda `iller` doluysa ilan `iller`'i
  pozisyon illerinin **birleşimidir** (`birlestir.py` → `pozisyon_illeri_birlestir`; il haritası/il filtresi bunu kullanır):
  il adı birebir tekil, ilk görülme sırası; `merkez: true` herhangi bir pozisyonda varsa korunur; `adet` = o ildeki pozisyon
  adetlerinin toplamı, biri bile sayı değilse `null` (bilinmeyen 1 sayılmaz); `pozisyon` = o ile tek pozisyon katkı veriyorsa
  adı, yoksa `null`; `uygun_pozisyon` yazılmaz; `kaynak` = katkı verenlerin ortak kaynağı, değilse `null`.
  Bazı pozisyonların `iller`'i yoksa ilanın mevcut illeri düşürülmez, birleşime eklenir ve tüm kalemlerde `adet`/`pozisyon`/`kaynak` `null` olur.
- Birime göre değişen şart (ör. bazı illerde D+SRC) → `diger` notu; ana alan en geniş/ortak şartı tutar.
- Pozisyon kimliği: `ad` tekrarlayabilir; sıra (tablodaki satır sırası) korunur.

## Eşleştirme (UI, istemci tarafı) — üç değerli
Profil: öğrenim düzeyi, bölüm (serbest metin + hazır liste), puan türü + puan, doğum tarihi/yaş, cinsiyet, ehliyet.
Her pozisyon her şart için **uyar / uymaz / bilinmiyor** verir. Pozisyon sonucu: herhangi biri *uymaz* → uymaz;
hepsi *uyar* → uygun; aksi halde *şartı okunamadı*. İlan sonucu = pozisyonların en iyisi. **Bilinmiyor hiçbir zaman gizlenmez**
("Şartı okunamadı — ilana bakın" grubunda gösterilir). Profil yalnız `localStorage`'da tutulur (URL'ye yazılmaz).
İlk ziyarette profil boştur; "Bilgisayar Programcılığı önlisans" hazır profili tek dokunuşla seçilir.

## Elle düzeltmeler (`data/elle_dogrulanan.json`)
`"durum": "elendi"` artık yayından düşürmez; `durum` = `"uygun_degil"` (BP profili) olarak kalır ve kayıt yayımlanır.
Elle kayıt `pozisyonlar`/`basvuru_yolu` da verebilir; otomatik sonucu ezer.
