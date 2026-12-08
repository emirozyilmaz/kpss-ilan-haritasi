"""Kadro tablosu çıkarma: il x pozisyon adetleri.

Üç yol vardır ve hiçbiri tahmin yapmaz:
  * metinli PDF   -> pdfplumber extract_tables (metin_tablosu)
  * taranmış PDF  -> ızgara çizgileri + Tesseract image_to_data (sol sütunda il adları),
                     sayı hücreleri x konumuna göre, dikey başlıklar 90 derece döndürülüp OCR
  * ikisi de yoksa -> görev yeri bölümünde geçen il adları "aday" olarak verilir

"kesin" yalnız şu koşulların hepsi tutarsa yazılır: tüm il adları tam eşleşti, tüm hücreler
okundu, tüm sütun başlıkları ilan metnindeki "X (Başlık) pozisyonu" adlarıyla eşleşti ve hücre
toplamı ilandaki "toplam N" ile aynı. Biri tutmazsa sonuç "aday"dır (pozisyon null)."""
from __future__ import annotations

import difflib
import json
import re
import statistics
from pathlib import Path

from ortak import ILLER, _VARYANT, il_bul, normalize

_IL_NORM = {normalize(i): i for i in ILLER}
POZ_DESEN = re.compile(r"([A-Za-zÇĞİÖŞÜçğıöşü]+)\s*\(\s*([^)\n]{3,40}?)\s*\)\s*pozisyon", re.I)
BILG_PROG = re.compile(r"bilgisayar\s+programc[ıi]l[ıi][ğg]|bilgisayar\s+pro\w{4,}", re.I)


# ---------------------------------------------------------------- yardımcılar
def il_hucre(t: str) -> str | None:
    """Hücre metni TAM olarak bir il adıysa o ili döndürür (bulanık eşleme yok)."""
    n = normalize(re.sub(r"[^A-Za-zÇĞİIÖŞÜçğıöşüâîû ]", "", t or ""))
    if not n:
        return None
    if n in _IL_NORM:
        return _IL_NORM[n]
    if n in _VARYANT:
        return _VARYANT[n]
    return None


def merkez_mi(t: str) -> bool:
    return bool(re.search(r"merkez", normalize(t or "")))


def pozisyon_sozlugu(metin: str) -> list[dict]:
    """İlan metnindeki 'Tekniker (Elektrik) pozisyonu için' kalıplarından pozisyon adları."""
    sonuc, gorulen = [], set()
    for m in POZ_DESEN.finditer(metin):
        ic = m.group(2).strip()
        anahtar = normalize(ic)
        if anahtar in gorulen:
            continue
        gorulen.add(anahtar)
        sonuc.append({"unvan": m.group(1).strip(), "ic": ic, "n": anahtar, "bas": m.end(), "m": m})
    return sonuc


def baslik_esle(ham: str | None, sozluk: list[dict]) -> dict | None:
    """OCR/ham sütun başlığını sözlükteki pozisyonla eşler; belirsizse None."""
    if not ham or not sozluk:
        return None
    kelimeler = [normalize(k) for k in re.findall(r"[A-Za-zÇĞİIÖŞÜçğıöşü]{4,}", ham)]
    if not kelimeler:
        return None
    puanlar = []
    for s in sozluk:
        en = max((difflib.SequenceMatcher(None, k, s["n"]).ratio() for k in kelimeler), default=0)
        puanlar.append((en, s))
    puanlar.sort(key=lambda x: -x[0])
    if puanlar[0][0] < 0.8:
        return None
    if len(puanlar) > 1 and puanlar[1][0] >= puanlar[0][0] - 0.05:
        return None  # iki aday yakın: belirsiz
    return puanlar[0][1]


def uygunluk(metin: str, poz: dict, sozluk: list[dict]) -> bool | None:
    """Pozisyonun kadro şartı metninden Bilgisayar Programcılığı mezununa açık mı. Emin değilse None."""
    bas = poz["bas"]
    sonraki = [s["m"].start() for s in sozluk if s["m"].start() > bas]
    bolum = metin[bas : min(sonraki) if sonraki else bas + 1500]
    bolum = bolum[:1500]
    if len(bolum.strip()) < 40:
        return None
    n = normalize(bolum)
    if BILG_PROG.search(bolum) and re.search(r"[öo]n\s*lisans", n):
        return True
    if re.search(r"herhangi\s+bir\s+[öo]n\s*lisans", n):
        return True
    if "lisans" in n and "bilgisayar" not in n and "herhangi" not in n and "bilişim" not in n:
        return False
    return None


def toplam_bul(metin: str) -> int | None:
    m = re.search(r"toplam\s+(\d{1,4})\s*\(", metin, re.I)
    return int(m.group(1)) if m else None


# ---------------------------------------------------------------- ortak sonuçlandırma
def sonuclandir(tablo: dict, metin: str, merkez_il: str = "Ankara") -> dict:
    """tablo: {'satirlar': [{'il','merkez','hucreler':[int|None]}], 'basliklar': [str|None], 'sorunlar': [..]}
    -> {'durum': 'kesin'|'aday', 'iller': [...], 'sorunlar': [...]}"""
    sorunlar = list(tablo.get("sorunlar", []))
    sozluk = pozisyon_sozlugu(metin)
    esler = [baslik_esle(h, sozluk) for h in tablo.get("basliklar", [])]
    if not tablo.get("satirlar"):
        sorunlar.append("tablo satırı yok")
    for i, e in enumerate(esler):
        if e is None:
            sorunlar.append(f"sütun {i + 1} başlığı okunamadı/eşleşmedi: {tablo['basliklar'][i]!r}")
    adlar = [e["n"] for e in esler if e]
    if len(adlar) != len(set(adlar)):
        sorunlar.append("iki sütun aynı pozisyona eşlendi")
    toplam = sum(v for s in tablo.get("satirlar", []) for v in s["hucreler"] if v)
    beyan = toplam_bul(metin)
    if beyan is None:
        sorunlar.append("ilanda 'toplam N' ifadesi bulunamadı; hücre toplamı doğrulanamadı")
    elif beyan != toplam:
        sorunlar.append(f"hücre toplamı {toplam} != ilandaki toplam {beyan}")
    kesin = not sorunlar
    iller = []
    for s in tablo.get("satirlar", []):
        for j, v in enumerate(s["hucreler"]):
            if not v:
                continue
            e = esler[j] if j < len(esler) else None
            kayit = {
                "il": merkez_il if s["merkez"] else s["il"],
                "adet": v,
                "pozisyon": f"{e['unvan']} ({e['ic'].title() if e['ic'].isupper() else e['ic']})" if (e and kesin) else None,
                "uygun_pozisyon": uygunluk(metin, e, sozluk) if (e and kesin) else None,
                "kaynak": "tablo" if kesin else "metin",
            }
            if s["merkez"]:
                kayit["merkez"] = True
            if not kesin:
                kayit["adet"] = None
            iller.append(kayit)
    if not kesin:  # aday: yalnız il adları, tekrarsız
        gorulen, aday = set(), []
        for k in iller:
            if k["il"] not in gorulen:
                gorulen.add(k["il"])
                aday.append({**k, "pozisyon": None, "uygun_pozisyon": None, "adet": None})
        iller = aday
    return {"durum": "kesin" if kesin else "aday", "iller": iller, "sorunlar": sorunlar}


# ---------------------------------------------------------------- metinli PDF
def tablo_satirlari(tablolar: list[list[list[str | None]]]) -> dict:
    """pdfplumber extract_tables çıktısından ortak tablo yapısını kurar (saf fonksiyon, test edilebilir)."""
    satirlar, basliklar, sorunlar = [], [], []
    for t in tablolar:
        baslik_satirlari = []
        for r in t:
            if not r:
                continue
            il = il_hucre(r[0] or "")
            mer = merkez_mi(r[0] or "") and il is None
            if il is None and not mer:
                if not satirlar:
                    baslik_satirlari.append(r)
                continue
            hucre = []
            for c in r[1:]:
                c = (c or "").strip()
                hucre.append(int(c) if c.isdigit() else (None if not c else -1))
            if -1 in hucre:
                sorunlar.append(f"{r[0]!r} satırında sayı olmayan hücre")
                hucre = [None if v == -1 else v for v in hucre]
            satirlar.append({"il": il, "merkez": mer, "hucreler": hucre})
        if satirlar and not basliklar and baslik_satirlari:
            n = max(len(r) for r in baslik_satirlari)
            for j in range(1, n):
                parca = " ".join((r[j] or "").replace("\n", " ") for r in baslik_satirlari if len(r) > j and r[j])
                basliklar.append(parca.strip() or None)
    return {"satirlar": satirlar, "basliklar": basliklar, "sorunlar": sorunlar}


def metin_tablosu(sayfalar) -> dict | None:
    """pdfplumber sayfalarında il satırlı tablo varsa ortak yapıyı döndürür."""
    tum = []
    for pg in sayfalar:
        try:
            tum.extend(pg.extract_tables())
        except Exception:  # noqa: BLE001
            continue
    t = tablo_satirlari(tum)
    return t if t["satirlar"] else None


# ---------------------------------------------------------------- taranmış PDF
def _gruplar(idx: list[int], bosluk: int = 4) -> list[float]:
    sonuc, cur = [], []
    for i in idx:
        if cur and i - cur[-1] > bosluk:
            sonuc.append(sum(cur) / len(cur))
            cur = []
        cur.append(i)
    if cur:
        sonuc.append(sum(cur) / len(cur))
    return sonuc


def _rakam_oku(img) -> int | None:
    import pytesseract
    from PIL import Image, ImageOps

    g = ImageOps.expand(img, border=25, fill=255)
    for psm in (8, 10, 7):
        t = pytesseract.image_to_string(
            g, config=f"--psm {psm} -c tessedit_char_whitelist=0123456789").strip()
        if t.isdigit():
            return int(t)
    return None


def _sil_uzun_kosular(m, minlen: int):
    """İkili görüntüde (satır yönünde) minlen'den uzun dolu koşuları siler: ızgara/çizgi kalıntıları."""
    import numpy as np

    m = m.copy()
    for y in range(m.shape[0]):
        satir = m[y]
        if satir.sum() < minlen:
            continue
        d = np.diff(np.concatenate(([0], satir.astype(np.int8), [0])))
        for b0, b1 in zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)):
            if b1 - b0 >= minlen:
                m[y, b0:b1] = False
    return m


def _temizle(m, ymin_h: int, ymin_v: int, ince: bool = False):
    """Yatay ve dikey uzun çizgileri siler; ince=True ise ayrıca 4 px'ten ince yatay çizgi parçalarını
    (eğik ızgara kalıntıları) dikey aşındırma+geri yükleme ile atar."""
    m = _sil_uzun_kosular(m, ymin_h)
    m = _sil_uzun_kosular(m.T, ymin_v).T
    if ince and m.shape[0] > 12:
        er = m.copy()
        for k in range(1, 5):
            er[:-k] &= m[k:]
        gen = er.copy()
        for k in range(1, 5):
            gen[k:] |= er[:-k]
        m = m & gen
    return m


def _bantlar(m, bosluk: int = 8, min_yuk: int = 10) -> list[tuple[int, int]]:
    """Satır yönünde ink içeren dikey bantlar (küçük boşluklar birleştirilir)."""
    import numpy as np

    var = np.flatnonzero(m.sum(1) > 2)
    bantlar, bas, son = [], None, None
    for y in var:
        if son is not None and y - son <= bosluk:
            son = y
        else:
            if bas is not None and son - bas >= min_yuk:
                bantlar.append((int(bas), int(son)))
            bas = son = y
    if bas is not None and son - bas >= min_yuk:
        bantlar.append((int(bas), int(son)))
    return bantlar


def taranmis_tablo(img) -> dict:
    """Taranmış sayfa görüntüsünden (PIL, ~300 dpi) il x sütun tablosunu çıkarır.

    Izgara: uzun dikey çizgiler. Sol sütun: çizgi kalıntıları silinip satır bantlarına ayrılır, her bant
    image_to_data ile okunur (il adı TAM eşleşmeli). Sayı hücreleri: sütunların x konumu x satırın bandı,
    rakam beyaz listeli Tesseract ile. Başlıklar: hücre 90 derece döndürülüp okunur."""
    import numpy as np
    import ocr  # noqa: F401  (Tesseract yolunu ve tessdata'yı ayarlar)
    import pytesseract
    from PIL import Image, ImageOps
    from pytesseract import Output

    g = img.convert("L")
    a = np.array(g) < 140
    H, W = a.shape
    sorunlar: list[str] = []
    bos = {"satirlar": [], "basliklar": [], "sorunlar": sorunlar}

    def kosu(x):
        """x'teki çizginin en uzun kesintisiz (<=4 px boşluklu) dikey koşusu: (başlangıç, bitiş)."""
        kol = a[:, max(0, x - 1) : x + 2].any(axis=1)
        en, bas, son = (0, 0), None, None
        for y in np.flatnonzero(kol):
            if son is not None and y - son <= 4:
                son = y
            else:
                bas = son = y
            if son - bas > en[1] - en[0]:
                en = (bas, son)
        return en

    f = a.sum(0) / H
    aday_x = [i for i in range(W) if f[i] > 0.04 and (lambda e: e[1] - e[0] > 0.12 * H)(kosu(i))]
    xs = [int(round(x)) for x in _gruplar(aday_x)]
    if len(xs) < 3:
        sorunlar.append("tablo ızgarası (dikey çizgiler) bulunamadı")
        return bos
    kosular = [kosu(x) for x in xs]
    ust, alt = min(k[0] for k in kosular), max(k[1] for k in kosular)
    # 1) sol sütun: bantlara ayır, her bandı image_to_data ile oku
    sol = a[ust : alt + 1, xs[0] + 6 : xs[1] - 5]
    sol = _temizle(sol, 120, int(0.3 * (alt - ust)))
    sol_acik = _temizle(sol, 120, int(0.3 * (alt - ust)), ince=True)  # yalnız bant tespiti için
    satirlar_ham = []
    for (b0, b1) in _bantlar(sol_acik):
        kutu = sol[max(0, b0 - 4) : b1 + 5]
        im = ImageOps.expand(Image.fromarray(np.where(kutu, 0, 255).astype("uint8")), border=20, fill=255)
        d = pytesseract.image_to_data(im, lang="tur", config="--psm 7", output_type=Output.DICT)
        kel = [d["text"][i].strip() for i in range(len(d["text"])) if d["text"][i].strip() and float(d["conf"][i]) >= 0]
        metin = " ".join(kel)
        il = next((il_hucre(k) for k in kel if il_hucre(k)), None)
        mer = il is None and merkez_mi(metin)
        satirlar_ham.append({"metin": metin, "il": il, "merkez": mer, "orta": ust + (b0 + b1) / 2,
                             "ust": ust + b0, "alt": ust + b1})
    veri = [s_ for s_ in satirlar_ham if s_["il"] or s_["merkez"]]
    if len(veri) < 2:
        sorunlar.append("sol sütunda il adı satırı bulunamadı")
        return bos
    ilk = satirlar_ham.index(veri[0])
    for s_ in satirlar_ham[ilk:]:
        if not (s_["il"] or s_["merkez"]):
            sorunlar.append(f"tanınmayan satır: {s_['metin']!r}")
    orta = [s_["orta"] for s_ in veri]
    aralik = statistics.median(b - a_ for a_, b in zip(orta, orta[1:]))
    if any(b - a_ > 1.6 * aralik for a_, b in zip(orta, orta[1:])):
        sorunlar.append("il satırları arasında okunamayan satır olabilir (boşluk)")
    # 2) sayı hücreleri
    satirlar = []
    for s_ in veri:
        y0, y1 = int(s_["orta"] - 0.4 * aralik), int(s_["orta"] + 0.4 * aralik)
        hucre = []
        for j in range(1, len(xs) - 1):
            kutu = a[y0:y1, xs[j] + 7 : xs[j + 1] - 6]
            kutu = _temizle(kutu, int(0.6 * kutu.shape[1]), int(0.97 * kutu.shape[0]))
            if _temizle(kutu, 10**6, 10**6, ince=True).sum() < 30:
                hucre.append(None)
                continue
            v = _rakam_oku(Image.fromarray(np.where(kutu, 0, 255).astype("uint8")))
            if v is None:
                sorunlar.append(f"hücre okunamadı: {s_['metin']!r} sütun {j}")
            hucre.append(v)
        satirlar.append({"il": s_["il"], "merkez": s_["merkez"], "hucreler": hucre})
    # 3) başlıklar: her sütunun başlık hücresi 90 derece döndürülüp okunur
    basliklar = []
    y1 = int(veri[0]["ust"]) - 4
    for j in range(1, len(xs) - 1):
        kutu = a[ust + 4 : y1, xs[j] + 7 : xs[j + 1] - 6]
        if kutu.shape[0] < 40:
            basliklar.append(None)
            continue
        kutu = _temizle(kutu, int(0.6 * kutu.shape[1]), int(0.6 * kutu.shape[0]))
        h = Image.fromarray(np.where(kutu, 0, 255).astype("uint8")).rotate(-90, expand=True)
        h = ImageOps.expand(h, border=20, fill=255)
        t = pytesseract.image_to_string(h, lang="tur", config="--psm 7").strip()
        basliklar.append(t or None)
    return {"satirlar": satirlar, "basliklar": basliklar, "sorunlar": sorunlar}


def il_satiri_sayisi(ocr_metni: str) -> int:
    """OCR sayfa metninde 'İL ... sayı/işaret' biçimli satır sayısı (tablo sayfası mı?)."""
    n = 0
    for s in ocr_metni.splitlines():
        ilk = re.split(r"\s+", s.strip())[:1]
        if ilk and (il_hucre(ilk[0]) or re.match(r"(?i)merkez|gelir", ilk[0])):
            n += 1
    return n


# ---------------------------------------------------------------- aday (yalnız il adları)
def aday_iller(metin: str) -> list[str]:
    """'Görev yeri' bölümlerinde ve 'İL <sayı>' biçimli satırlarda geçen il adları (pozisyon eşlemesi yok)."""
    parcalar = []
    for m in re.finditer(r"g[öÖoO][rR][eE][vV]\s+yer", metin, re.I):
        parcalar.append(metin[m.start() : m.start() + 2500])
    for s in metin.splitlines():
        if re.match(r"^\s*[A-ZÇĞİÖŞÜa-zçğıöşü]+\s+\d", s):
            parcalar.append(s)
    gorulen: list[str] = []
    for p in parcalar:
        for tok in re.findall(r"[A-Za-zÇĞİIÖŞÜçğıöşüâîû]+", p):
            if tok[0].isupper() and normalize(tok) in _IL_NORM:
                il = _IL_NORM[normalize(tok)]
                if il not in gorulen:
                    gorulen.append(il)
    return gorulen


# ---------------------------------------------------------------- üst düzey
def iller_cikar(yol: Path, sayfa_idx: list[int], metin: str, sayfa_ocr: dict[int, str],
                merkez_il: str = "Ankara") -> dict:
    """Bir ilan parçası için {'iller': [...], 'il_durumu': 'kesin|aday|yok', 'sorunlar': [...]}.

    yol: PDF; sayfa_idx: parçanın 0 tabanlı sayfaları; metin: parçanın birleşik metni;
    sayfa_ocr: {sayfa: OCR metni} (yalnız taranmış sayfalar). Taranmış tablo sonucu
    <pdf>.tablo.json içinde önbelleğe alınır."""
    import pdfplumber

    sorunlar: list[str] = []
    tablolar: list[dict] = []
    onbellek_yol = yol.with_suffix(".tablo.json")
    onbellek = json.loads(onbellek_yol.read_text(encoding="utf-8")) if onbellek_yol.exists() else {}
    # Eski sürümün önbelleğe yazdığı ortam hatalarını at (yeniden denensin)
    onbellek = {k: v for k, v in onbellek.items() if not any("tablo OCR hatası" in s for s in v.get("sorunlar", []))}
    degisti = False
    try:
        with pdfplumber.open(yol) as p:
            metin_sayfalari = [i for i in sayfa_idx if i not in sayfa_ocr]
            if metin_sayfalari:
                t = metin_tablosu([p.pages[i] for i in metin_sayfalari])
                if t:
                    tablolar.append(t)
            tablo_sayfalari = [i for i in sayfa_idx if i in sayfa_ocr and il_satiri_sayisi(sayfa_ocr[i]) >= 3][:6]
            for i in tablo_sayfalari:
                anahtar = str(i)
                if anahtar not in onbellek:
                    try:
                        img = p.pages[i].to_image(resolution=300).original
                        onbellek[anahtar] = taranmis_tablo(img)
                        degisti = True
                    except Exception as e:  # noqa: BLE001  (Tesseract/numpy yok vb.)
                        # Ortam hatası önbelleğe YAZILMAZ: ortam düzelince bir sonraki çalıştırma yeniden dener
                        tablolar.append({"satirlar": [], "basliklar": [], "sorunlar": [f"tablo OCR hatası: {e}"]})
                        continue
                tablolar.append(onbellek[anahtar])
    except Exception as e:  # noqa: BLE001
        sorunlar.append(f"PDF tablo okuma hatası: {e}")
    if degisti:
        onbellek_yol.write_text(json.dumps(onbellek, ensure_ascii=False), encoding="utf-8")
    sonuclar = [sonuclandir(t, metin, merkez_il) for t in tablolar if t.get("satirlar") or t.get("sorunlar")]
    if sonuclar and all(s["durum"] == "kesin" for s in sonuclar):
        return {"iller": [k for s in sonuclar for k in s["iller"]], "il_durumu": "kesin", "sorunlar": sorunlar}
    for s in sonuclar:
        sorunlar.extend(s["sorunlar"])
    adaylar = aday_iller(metin)
    for s in sonuclar:
        for k in s["iller"]:
            if k["il"] not in adaylar:
                adaylar.append(k["il"])
    if adaylar:
        return {"iller": [{"il": il, "adet": None, "pozisyon": None, "uygun_pozisyon": None, "kaynak": "metin"}
                          for il in adaylar], "il_durumu": "aday", "sorunlar": sorunlar}
    return {"iller": [], "il_durumu": "yok", "sorunlar": sorunlar}
