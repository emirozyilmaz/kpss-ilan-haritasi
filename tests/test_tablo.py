"""Kadro tablosu ve birleşik PDF bölme testleri. Gerçek PDF yoksa ilgili testler atlanır."""
import json
from pathlib import Path

import pytest

import tablo
from conftest import KOK

GIB = KOK / "data" / "raw" / "rg" / "20261129" / "20261129-4-5.pdf"
GIB_OCR = GIB.with_suffix(".ocr.txt")
var = pytest.mark.skipif(not (GIB.exists() and GIB_OCR.exists()), reason="GİB PDF'i/OCR önbelleği yok")

# 20261129-4-5.pdf 7. sayfa (0 tabanlı 6): ilandan elle doğrulanmış gerçek değer (toplam 23)
GERCEK = {
    "Bilgisayar": {("Ankara", 1), ("Ağrı", 1), ("İstanbul", 1), ("Kırşehir", 1), ("Konya", 1), ("Ordu", 1), ("Sinop", 1), ("Van", 1)},
    "Elektrik": {("Ankara", 1), ("Gaziantep", 1), ("İstanbul", 2), ("Samsun", 1)},
    "İnşaat": {("Ankara", 1), ("Gaziantep", 1), ("İzmir", 2), ("Zonguldak", 1)},
    "İklimlendirme": {("Adana", 1), ("İstanbul", 2)},
    "Tesisat": {("Antalya", 1), ("İzmir", 1)},
}


def _ocr():
    return {int(k): v for k, v in json.loads(GIB_OCR.read_text(encoding="utf-8")).items()}


@var
def test_gib_bolme_bes_ilan():
    import resmigazete as rg
    o = _ocr()
    sayfalar = [o.get(i, "") for i in range(15)]
    assert rg.bol(sayfalar) == [(0, 2), (3, 5), (6, 8), (9, 11), (12, 14)]


@var
def test_gib_tekniker_tablosu_yanlis_eslesme_yok():
    """Ya doğru-kesin ya da aday (pozisyon null). Asla yanlış pozisyon/il eşlemesi olmamalı."""
    o = _ocr()
    idx = [6, 7, 8]
    r = tablo.iller_cikar(GIB, idx, "\n".join(o[i] for i in idx), {i: o[i] for i in idx})
    if r["il_durumu"] == "kesin":
        bulunan = {}
        for k in r["iller"]:
            poz = k["pozisyon"].split("(")[1].rstrip(")")
            bulunan.setdefault(poz, set()).add((k["il"], k["adet"]))
        assert bulunan == GERCEK
    else:
        assert r["il_durumu"] == "aday"
        assert all(k["pozisyon"] is None and k["uygun_pozisyon"] is None for k in r["iller"])


@var
def test_gib_tekniker_otomatik_kesin_ve_sekiz_bilgisayar_ili():
    o = _ocr()
    idx = [6, 7, 8]
    r = tablo.iller_cikar(GIB, idx, "\n".join(o[i] for i in idx), {i: o[i] for i in idx})
    assert r["il_durumu"] == "kesin", r["sorunlar"]
    bil = [k for k in r["iller"] if k["uygun_pozisyon"]]
    assert {(k["il"], k["adet"]) for k in bil} == GERCEK["Bilgisayar"]
    assert sum(k["adet"] for k in r["iller"]) == 23
    merkez = [k for k in r["iller"] if k.get("merkez")]
    assert merkez and all(k["il"] == "Ankara" for k in merkez)
    assert all(k["kaynak"] == "tablo" for k in r["iller"])


METIN = ("Tekniker (Elektrik) pozisyonu için; Elektrik ön lisans mezunu olmak.\n"
         "Tekniker (Bilgisayar) pozisyonu için; Bilgisayar Programcılığı ön lisans programından mezun olmak.\n"
         "toplam 3 (üç) sözleşmeli personel")


def _tablo(basliklar, hucreler, sorun=()):
    return {"satirlar": [{"il": "Van", "merkez": False, "hucreler": hucreler[0]},
                         {"il": None, "merkez": True, "hucreler": hucreler[1]}],
            "basliklar": basliklar, "sorunlar": list(sorun)}


def test_sonuclandir_dogru_kesin():
    r = tablo.sonuclandir(_tablo(["ELEKTRİK", "BİLGİSAYAR |"], [[1, 1], [1, None]]), METIN)
    assert r["durum"] == "kesin"
    bil = [k for k in r["iller"] if k["pozisyon"] == "Tekniker (Bilgisayar)"]
    assert bil[0]["uygun_pozisyon"] is True and bil[0]["il"] == "Van"
    el = [k for k in r["iller"] if k["pozisyon"] == "Tekniker (Elektrik)"]
    assert {k["il"] for k in el} == {"Van", "Ankara"}  # MERKEZ -> Ankara
    assert any(k.get("merkez") for k in el)


def test_sonuclandir_baslik_okunamazsa_aday():
    r = tablo.sonuclandir(_tablo(["ELEKTRİK", None], [[1, 1], [1, None]]), METIN)
    assert r["durum"] == "aday"
    assert all(k["pozisyon"] is None and k["uygun_pozisyon"] is None for k in r["iller"])


def test_sonuclandir_toplam_tutmazsa_aday():
    r = tablo.sonuclandir(_tablo(["ELEKTRİK", "BİLGİSAYAR"], [[1, 1], [2, None]]), METIN)
    assert r["durum"] == "aday"
    assert all(k["pozisyon"] is None for k in r["iller"])


def test_sonuclandir_hucre_okunamadiysa_aday():
    r = tablo.sonuclandir(_tablo(["ELEKTRİK", "BİLGİSAYAR"], [[1, 1], [1, None]], sorun=["hücre okunamadı"]), METIN)
    assert r["durum"] == "aday"


def test_metin_tablosu_satirlari():
    t = tablo.tablo_satirlari([[["GÖREV YERİ", "ELEKTRİK", "BİLGİSAYAR"], ["MERKEZ", "1", ""], ["VAN", "", "1"]]])
    assert t["basliklar"] == ["ELEKTRİK", "BİLGİSAYAR"]
    assert t["satirlar"][0]["merkez"] and t["satirlar"][1]["il"] == "Van"
    assert t["satirlar"][1]["hucreler"] == [None, 1]


def test_il_hucre_bulanik_eslesme_yapmaz():
    assert tablo.il_hucre("KIRŞEHİR") == "Kırşehir"
    assert tablo.il_hucre("KIRSEHI") is None
    assert tablo.il_hucre("GAZLANTIP") is None


def test_elle_dogrulanan_gib_kaydi():
    d = json.loads((KOK / "data" / "elle_dogrulanan.json").read_text(encoding="utf-8"))
    k = next(x for x in d if x["url"].endswith("20261129-4-5.pdf"))
    assert k["sayfa"] == [7, 9] and k["il_durumu"] == "kesin" and "il" not in k
    assert {(x["il"], x["adet"]) for x in k["iller"]} == GERCEK["Bilgisayar"]
    assert all(x["kaynak"] == "elle" and x["uygun_pozisyon"] is True for x in k["iller"])
