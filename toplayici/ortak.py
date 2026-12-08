"""Ortak yardımcılar: Türkçe normalleştirme, il / ilçe bulma."""
from __future__ import annotations

import json
import re
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
_GEO = KOK / "web" / "veri" / "tr-iller.json"


def normalize(s: str) -> str:
    """Türkçe büyük/küçük harf duyarsız karşılaştırma için."""
    s = s.replace("İ", "i").replace("I", "ı").lower()
    s = s.replace("â", "a").replace("î", "i").replace("û", "u")
    return re.sub(r"\s+", " ", s).strip()


ILLER: list[str] = [f["properties"]["name"] for f in json.loads(_GEO.read_text(encoding="utf-8"))["features"]]
# GeoJSON'daki yazımlarla eşleşmeyebilecek yaygın varyantlar
_VARYANT = {"afyonkarahisar": "Afyon", "k.maraş": "Kahramanmaraş", "içel": "Mersin"}
_IL_NORM = sorted(((normalize(i), i) for i in ILLER), key=lambda x: -len(x[0]))


def il_bul(metin: str) -> str | None:
    """Metinde geçen ilk il adını döndürür. Önce 'X İli' / 'X Valiliği' kalıplarına bakar."""
    n = normalize(metin)
    for kalip in (r"([a-zçğıöşü]+) ili\b", r"([a-zçğıöşü]+) valili", r"([a-zçğıöşü]+) büyükşehir"):
        for m in re.finditer(kalip, n):
            if m.group(1) in _VARYANT:
                return _VARYANT[m.group(1)]
            for ad_n, ad in _IL_NORM:
                if m.group(1) == ad_n:
                    return ad
    for v, ad in _VARYANT.items():
        if re.search(rf"\b{re.escape(v)}\b", n):
            return ad
    en_erken = None
    for ad_n, ad in _IL_NORM:
        m = re.search(rf"(?<![a-zçğıöşü]){re.escape(ad_n)}(?![a-zçğıöşü])", n)
        if m and (en_erken is None or m.start() < en_erken[0]):
            en_erken = (m.start(), ad)
    return en_erken[1] if en_erken else None


def il_bul_metin(metin: str) -> str | None:
    """İlan gövdesinde en çok geçen ili döndürür (adres/görev yeri satırları).

    Kurum adında il yoksa kullanılır. Birden çok ilde eşit sıklıkta geçiyorsa
    (ör. bölge müdürlüklerine dağılmış kadrolar) belirsiz sayılır ve None döner.
    """
    n = normalize(metin)
    # Önce 'X Bölge Müdürlüğü (Kastamonu)' / 'Görev yeri: Konya' gibi açık görev yeri kalıpları
    adaylar = set()
    for m in re.finditer(r"(?:müdürlüğü|başkanlığı|görev yeri|çalışma yeri|birimi)\s*[:(]\s*([a-zçğıöşü]+)", n):
        for ad_n, ad in _IL_NORM:
            if m.group(1) == ad_n:
                adaylar.add(ad)
    if len(adaylar) == 1:
        return adaylar.pop()
    if len(adaylar) > 1:
        return None  # birden çok ilde kadro: konumu belirsiz listesinde kalsın
    # İletişim / adres satırları görev yeri değildir: sayımdan çıkar
    # normalize() satır sonlarını da sildiği için süzme ham metin üzerinde yapılır
    n = normalize("\n".join(
        s for s in metin.splitlines()
        if not re.search(r"adres|tel\b|telefon|e-?posta|iletişim|faks|posta kodu|www\.|@|bulvar|cadde|cad\.|sokak|sk\.|mahalle|kışla|no\s*:|sınav|mülakat", normalize(s))
        and not re.search(r"/\s*[A-ZÇĞİÖŞÜ]{3,}\s*$", s.strip())  # 'İncek/Çankaya/ANKARA' biçimli adres satırı
    ))
    sayac: dict[str, int] = {}
    for ad_n, ad in _IL_NORM:
        c = len(re.findall(rf"(?<![a-zçğıöşü]){re.escape(ad_n)}(?![a-zçğıöşü])", n))
        if c:
            sayac[ad] = c
    if not sayac:
        return None
    sirali = sorted(sayac.items(), key=lambda x: -x[1])
    if len(sirali) > 1 and sirali[1][1] * 2 > sirali[0][1]:
        return None  # açık bir baskın il yok
    return sirali[0][0]


def ilce_bul(metin: str, il: str | None) -> str | None:
    """'X İli Y Belediye Başkanlığı' veya 'Y Kaymakamlığı' kalıbından ilçe adı çıkarır."""
    n = normalize(metin)
    il_n = normalize(il) if il else None
    for kalip in (
        r"([a-zçğıöşü]+) ili ([a-zçğıöşü]+) (?:belediye|kaymakaml|ilçe)",
        r"([a-zçğıöşü]+) ilçesi",
        r"([a-zçğıöşü]+) kaymakamlı",
    ):
        m = re.search(kalip, n)
        if m:
            ad = m.group(m.lastindex)
            if ad != il_n and ad not in {"il", "merkez"}:
                ilk = {"i": "İ", "ı": "I"}.get(ad[0], ad[0].upper())
                return ilk + ad[1:]
    return None
