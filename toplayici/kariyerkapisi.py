"""Kariyer Kapısı (kariyerkapisi.gov.tr) herkese açık, girişsiz ilan uç noktalarından toplayıcı.

Çıktı: data/kk_ilanlar.json (şema: docs/sema-v2.md). Detay önbelleği: data/raw/kk/<guid>.json.
Kurallar: istekler arası >= 1,5 sn; 403/429/WAF/HTML yanıtında DUR (yarım veri yazılmaz, eski çıktı korunur);
erişim engeli aşma girişimi yok; ilan.gov.tr'ye hiç istek atılmaz.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ortak import il_bul, il_bul_metin, ilce_bul  # noqa: E402
import resmigazete  # noqa: E402
import sartlar  # noqa: E402

KOK = Path(__file__).resolve().parent.parent
HAM = KOK / "data" / "raw" / "kk"
CIKTI = KOK / "data" / "kk_ilanlar.json"
LISTE_URL = "https://api.kariyerkapisi.gov.tr/api/ilan/SearchIlanPublic"
DETAY_URL = "https://api.kariyerkapisi.gov.tr/api/ilan/GetIlanPreviewPublic"
SAYFA_URL = "https://kariyerkapisi.gov.tr/IlanDetay?i="
UA = "kpss-ilan-haritasi/0.2 (+https://github.com/emirozyilmaz/kpss-ilan-haritasi)"
BEKLE = 1.5
ZAMAN_ASIMI = 30


class ErisimHatasi(RuntimeError):
    """403/429/WAF/beklenmeyen yanıt: toplama durdurulur."""


# ------------------------------------------------------------------ BBCode -> düz metin
_ETIKET = (r"b|i|u|s|strike|size|color|font|justify|center|left|right|align|indent|table|tr|td|th|list|ul|ol|li|quote|"
           r"code|img|h[1-6]|sup|sub|hr|p|span|email|url|br")


def _etiket_sil(s: str) -> str:
    return re.sub(rf"\[/?(?:{_ETIKET})(?:[= ][^\]]*)?\]", "", s, flags=re.I)


def bbcode_temizle(ham: str | None) -> str:
    """BBCode -> düz metin. Satır yapısı korunur; tablo hücreleri sekmeyle, satırlar satır sonuyla ayrılır."""
    s = (ham or "").replace("\r\n", "\n").replace("\r", "\n")

    def _url(m: re.Match) -> str:
        href, etiket = m.group(1), _etiket_sil(m.group(2)).strip()
        if not href:
            return etiket
        if not etiket or etiket.rstrip("/") == href.rstrip("/") or re.match(r"https?://", etiket, re.I):
            return etiket or href
        return f"{etiket} ({href})"

    s = re.sub(r"\[url=([^\]]*)\](.*?)\[/url\]", _url, s, flags=re.I | re.S)
    s = re.sub(r"\[url\](.*?)\[/url\]", lambda m: m.group(1).strip(), s, flags=re.I | re.S)

    def _tablo(m: re.Match) -> str:
        satirlar = []
        for tr in re.findall(r"\[tr(?:[= ][^\]]*)?\](.*?)\[/tr\]", m.group(1), flags=re.I | re.S):
            hucreler = re.findall(r"\[t[dh](?:[= ][^\]]*)?\](.*?)\[/t[dh]\]", tr, flags=re.I | re.S)
            hucreler = [re.sub(r"\s*\n\s*", " ", _etiket_sil(h)).strip() for h in hucreler]
            if any(hucreler):
                satirlar.append("\t".join(hucreler))
        return "\n" + "\n".join(satirlar) + "\n"

    s = re.sub(r"\[table(?:[= ][^\]]*)?\](.*?)\[/table\]", _tablo, s, flags=re.I | re.S)
    s = re.sub(r"\[\*\]", "\n- ", s)
    s = re.sub(r"\[/?(?:br|hr)\s*/?\]|\[/(?:li|p|h[1-6]|quote)\]", "\n", s, flags=re.I)
    s = _etiket_sil(s)
    s = html.unescape(s).replace("\xa0", " ")
    s = re.sub(r"[ ]{2,}", " ", s)
    s = "\n".join(satir.rstrip() for satir in s.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", s).strip()


# ------------------------------------------------------------------ ağ
def _oturum():
    import requests

    o = requests.Session()
    o.headers.update({"User-Agent": UA, "Accept": "application/json", "Content-Type": "application/json"})
    return o


def _post(oturum, url: str, govde: dict):
    """Tek istek. 200 + JSON dışında her şey ErisimHatasi. Yalnız ağ zaman aşımında tek kısa yeniden deneme."""
    import requests

    for deneme in (1, 2):
        try:
            r = oturum.post(url, json=govde, timeout=ZAMAN_ASIMI)
            break
        except requests.Timeout:
            if deneme == 2:
                raise ErisimHatasi(f"zaman aşımı: {url}")
            time.sleep(BEKLE)
    ct = r.headers.get("Content-Type", "")
    if r.status_code != 200:
        raise ErisimHatasi(f"HTTP {r.status_code} ({url}) — durduruldu")
    if "json" not in ct.lower() or r.text.lstrip()[:1] == "<":
        raise ErisimHatasi(f"beklenmeyen yanıt (Content-Type={ct!r}, HTML/WAF olabilir) — durduruldu")
    try:
        return r.json()
    except ValueError as e:
        raise ErisimHatasi(f"JSON çözülemedi: {e}")


# ------------------------------------------------------------------ kayıt
def _tarih_saat(deger: str | None) -> tuple[str | None, str | None]:
    """'2026-12-09T17:00:00' (ofsetsiz = İstanbul yerel saati) -> ('2026-12-09', '17:00')."""
    if not deger or not re.match(r"\d{4}-\d{2}-\d{2}", deger):
        return None, None
    m = re.match(r"\d{4}-\d{2}-\d{2}T(\d{2}):(\d{2})", deger)
    return deger[:10], (f"{m.group(1)}:{m.group(2)}" if m else None)


def ilan_url(guid: str) -> str:
    return SAYFA_URL + guid


def _yollari_birlestir(metinden: list[dict] | None, detay: dict, tip: int, guid: str) -> list[dict] | None:
    yollar = [dict(y) for y in (metinden or [])]

    def ekle(tur: str, url: str | None):
        for y in yollar:
            if y["tur"] == tur:
                if url and not y.get("url"):
                    y["url"] = url
                return
        yollar.append({"tur": tur, **({"url": url} if url else {})})

    ed = (detay.get("eDevletServisURL") or "").strip()
    if ed:
        ekle("edevlet", ed)
    bl = (detay.get("basvuruLinki") or "").strip()
    if bl:
        ekle("kariyer_kapisi" if "kariyerkapisi.gov.tr" in bl.lower() else "kurum_sitesi", bl)
    if not yollar and tip == 1:
        ekle("kariyer_kapisi", ilan_url(guid))
    return yollar or None


# KK metni şart tablosunu çoğu zaman içermez; bir eke/listeye/tabloya atıf varsa "uygun değil" kanıtsızdır.
_EK_ATIF = re.compile(
    r"\bek\s*[-–]?\s*\d+(?:/\w)?\s*(?:[’']\s*\w+\s+)?(?:liste|tablo|çizelge|cetvel)"   # "Ek-1 listede"
    r"|(?:liste|tablo|çizelge|cetvel)\w*\s*\(\s*ek\b"                                  # "Tablosu (Ek-1/a)"
    r"|\bekli\s+(?:liste|tablo|çizelge|cetvel)"
    r"|\bekte(?:ki)?\s+(?:yer\s+alan\s+)?(?:liste|tablo|çizelge|cetvel|belge)"
    r"|\bekte\s+yer\s+alan|\bilan(?:ın)?\s+ekinde|\bekinde(?:ki)?\s+(?:liste|tablo|çizelge|cetvel)",
    re.I)
EK_NEDENI = "Şartlar ilanın ekindeki tabloda; Kariyer Kapısı metninde yok — ilana bakın"


def sartlar_ekte(metin: str) -> bool:
    return bool(_EK_ATIF.search(metin or ""))


_BOS_POZ = {
    "ad": None, "adet": None, "ogrenim": None, "bolumler": None, "herhangi_bolum": None,
    "puan_turu": None, "taban_puan": None, "yas_ust": None, "dogum_alt": None, "cinsiyet": None,
    "ehliyet": None, "boy_min": None, "ozel_kontenjan": None, "diger": [], "iller": None,
    "kaynak": "metin", "sartlar_okundu": False,
}


def kayit_olustur(ogeler: dict, detay: dict) -> tuple[dict | None, str | None]:
    """(kayıt, None) ya da (None, eleme_nedeni). ogeler: liste öğesi; detay: GetIlanPreviewPublic yanıtı."""
    guid = ogeler["guid"]
    if (ogeler.get("ilanTuru") or "").strip() == "Yurt Dışı Eğitim İlanları":
        return None, "yurt dışı eğitim ilanı"
    kurum = (detay.get("kurumAdi") or ogeler.get("kurumAdi") or "").strip()
    birim = (detay.get("birimAdi") or ogeler.get("birimAdi") or "").strip()
    baslik = (ogeler.get("ilanBaslik") or "").strip()
    metin = bbcode_temizle(detay.get("ilanMetni"))
    # siniflandir/baslik() RG biçimini bekler: 1. satır kurum, 2. satır ilan başlığı
    s = resmigazete.siniflandir(kurum, f"{kurum}\n{baslik}\n{metin}")
    if not s.get("personel"):
        return None, "personel ilanı değil / akademik / iptal (siniflandir)"
    nedenler = list(s["nedenler"])
    durum = s["durum"]
    if durum == "uygun_degil" and sartlar_ekte(metin):
        durum, nedenler = "incelenmeli", [EK_NEDENI]
    if s.get("taranmis"):
        nedenler = ["İlan metni çok kısa ya da boş; ayrıntılar ekteki belgede olabilir, ilan sayfasından kontrol edin"]
    son, saat = _tarih_saat(detay.get("bitTarih") or ogeler.get("bitTarih"))
    yayin, _ = _tarih_saat(detay.get("basTarih") or ogeler.get("basTarih"))
    il = il_bul(kurum) or il_bul_metin(metin)
    ilce = ilce_bul(kurum, il) or ilce_bul(metin[:1500], il)
    kayit = {
        "id": "kk-" + guid.replace("-", "")[:12],
        "kaynak": "Kariyer Kapısı",
        "kurum": kurum,
        "birim": birim or None,
        "baslik": baslik,
        "il": il,
        "ilce": ilce,
        "yayin_tarihi": yayin,
        "son_basvuru": son,
        "son_basvuru_saat": saat,
        "durum": durum,
        "nedenler": nedenler,
        "ozet": resmigazete.ozet(metin),
        "url": ilan_url(guid),
        "iller": [],
        "il_durumu": "yok",
        "kapsam": "genel",
    }
    try:
        kayit.update(sartlar.cikar_metin(metin, kurum))
    except Exception as e:  # noqa: BLE001  şart hatası ilanı düşürmemeli
        print(f"  ! şartlar çıkarılamadı ({guid}): {e}", file=sys.stderr)
        kayit.update({"kurum_turu": None, "kadro_turu": None, "basvuru_yolu": None,
                      "pozisyon_bazli": False, "pozisyonlar": [dict(_BOS_POZ)]})
    kayit["basvuru_yolu"] = _yollari_birlestir(kayit.get("basvuru_yolu"), detay, ogeler.get("ilanTipi"), guid)
    return kayit, None


# ------------------------------------------------------------------ toplama
def _yaz_atomik(yol: Path, veri) -> None:
    yol.parent.mkdir(parents=True, exist_ok=True)
    gecici = yol.with_name(yol.name + ".tmp")  # aynı dizin/sürücü: os.replace güvenli
    gecici.write_text(json.dumps(veri, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(gecici, yol)


def topla(onbellek_yalniz: bool = False) -> tuple[list[dict], dict]:
    HAM.mkdir(parents=True, exist_ok=True)
    liste_yol = HAM / "_liste.json"
    ist = {"istek": 0, "durumlar": Counter(), "elenen": Counter(), "detay_onbellekten": 0, "detay_eksik": 0}
    oturum = None
    son_istek = [0.0]

    def istek(url, govde):
        nonlocal oturum
        oturum = oturum or _oturum()
        bekle = BEKLE - (time.monotonic() - son_istek[0])
        if bekle > 0:
            time.sleep(bekle)
        try:
            sonuc = _post(oturum, url, govde)
            ist["durumlar"]["200"] += 1
            return sonuc
        finally:
            son_istek[0] = time.monotonic()
            ist["istek"] += 1

    if onbellek_yalniz:
        if not liste_yol.exists():
            raise ErisimHatasi("--onbellek-yalniz: önbellekte liste yok")
        liste = json.loads(liste_yol.read_text(encoding="utf-8"))
    else:
        liste = istek(LISTE_URL, {"krM_ID": 0, "searchText": "", "il": "0", "ilanTuru": "0"})
        if not isinstance(liste, list):
            raise ErisimHatasi("liste yanıtı beklenen biçimde değil")
        _yaz_atomik(liste_yol, liste)
    guidler = [x["guid"] for x in liste]
    if len(set(guidler)) != len(guidler):
        raise RuntimeError("listede yinelenen guid")
    ist["liste"] = len(liste)
    ist["son_durumu"] = Counter(x.get("sonDurumu") for x in liste)

    kayitlar = []
    for o in liste:
        # eleme ağ isteğinden önce: gereksiz detay çekilmez
        # ilanTipi=2 (duyuru) ELENMEZ: canlı örneklerde (İçişleri 4/B, DDY müfettiş yrd.) bitTarihi gelecekte, gerçek alım ilanı
        if (o.get("ilanTuru") or "").strip() == "Yurt Dışı Eğitim İlanları":
            _, neden = kayit_olustur(o, {})
            ist["elenen"][neden] += 1
            ist.setdefault("elenen_basliklar", []).append((neden, o.get("ilanBaslik")))
            continue
        onb = HAM / f"{o['guid']}.json"
        detay = None
        if onb.exists():
            c = json.loads(onb.read_text(encoding="utf-8"))
            if onbellek_yalniz or c.get("bitTarih") == o.get("bitTarih"):
                detay = c["detay"]
                ist["detay_onbellekten"] += 1
        if detay is None:
            if onbellek_yalniz:
                ist["detay_eksik"] += 1
                continue
            detay = istek(DETAY_URL, {"ilanGuid": o["guid"]})
            if not isinstance(detay, dict):
                raise ErisimHatasi(f"detay yanıtı beklenen biçimde değil: {o['guid']}")
            _yaz_atomik(onb, {"bitTarih": o.get("bitTarih"), "detay": detay})
        kayit, neden = kayit_olustur(o, detay)
        if kayit is None:
            ist["elenen"][neden] += 1
            ist.setdefault("elenen_basliklar", []).append((neden, o.get("ilanBaslik")))
        else:
            kayitlar.append(kayit)
    ids = [k["id"] for k in kayitlar]
    if len(set(ids)) != len(ids):
        raise RuntimeError("yinelenen kayıt id'si")
    kayitlar.sort(key=lambda k: (k["yayin_tarihi"] or "", k["id"]), reverse=True)
    return kayitlar, ist


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--onbellek-yalniz", action="store_true", help="ağsız: yalnız data/raw/kk önbelleğinden")
    a = ap.parse_args()
    t0 = time.monotonic()
    try:
        kayitlar, ist = topla(a.onbellek_yalniz)
    except ErisimHatasi as e:
        print(f"DURDU: {e}. Mevcut çıktı korundu.", file=sys.stderr)
        return 2
    except Exception as e:  # noqa: BLE001
        print(f"HATA: {type(e).__name__}: {e}. Mevcut çıktı korundu.", file=sys.stderr)
        return 1
    _yaz_atomik(CIKTI, kayitlar)
    kalan = sum(len(re.findall(r"\[/?[a-z]+", k.get("ozet") or "", re.I)) for k in kayitlar)
    print(f"{len(kayitlar)} kayıt -> {CIKTI} | liste={ist['liste']} istek={ist['istek']} süre={time.monotonic() - t0:.0f}sn "
          f"onbellekten={ist['detay_onbellekten']} detay_eksik={ist['detay_eksik']}", file=sys.stderr)
    print("HTTP durumları:", dict(ist["durumlar"]), "| sonDurumu:", dict(ist["son_durumu"]), file=sys.stderr)
    print("elenen:", dict(ist["elenen"]), "| durum dağılımı:", dict(Counter(k["durum"] for k in kayitlar)), file=sys.stderr)
    for n, b in ist.get("elenen_basliklar", []):
        print(f"  elendi [{n}]: {b}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
