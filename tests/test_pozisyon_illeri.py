"""Pozisyon bazlı ilanda ilan `iller`'i = pozisyonlar[].iller birleşimi (birlestir.pozisyon_illeri_birlestir)."""
import copy
import json

import birlestir as b
from conftest import KOK


def ilan(pozlar, iller=None, pozisyon_bazli=True, il=None):
    return {"id": "x", "il": il, "iller": iller if iller is not None else [], "il_durumu": "kesin",
            "pozisyon_bazli": pozisyon_bazli, "pozisyonlar": pozlar}


def poz(ad, iller, kaynak="elle", adet=None):
    return {"ad": ad, "adet": adet, "iller": iller, "kaynak": kaynak}


def test_birlesim_tekil_sira_merkez_adet():
    i = ilan([poz("A", [{"il": "Ankara", "adet": 1, "merkez": True}, {"il": "İstanbul", "adet": 2}]),
              poz("B", [{"il": "İstanbul", "adet": 3}, {"il": "İzmir", "adet": 1}]),
              poz("C", [{"il": "Ankara", "adet": 1}])],
             iller=[{"il": "Ankara", "adet": 1, "pozisyon": "C", "uygun_pozisyon": True, "kaynak": "elle"}])
    assert b.pozisyon_illeri_birlestir(i) is True
    assert i["iller"] == [
        {"il": "Ankara", "adet": 2, "pozisyon": None, "kaynak": "elle", "merkez": True},
        {"il": "İstanbul", "adet": 5, "pozisyon": None, "kaynak": "elle"},
        {"il": "İzmir", "adet": 1, "pozisyon": "B", "kaynak": "elle"},
    ]
    assert all("uygun_pozisyon" not in x for x in i["iller"])
    assert i["il"] is None


def test_bilinmeyen_adet_bir_sayilmaz():
    i = ilan([poz("A", [{"il": "Ankara", "adet": 2}, {"il": "Van", "adet": 1}]),
              poz("B", [{"il": "Ankara", "adet": None}, {"il": "Van"}])])
    b.pozisyon_illeri_birlestir(i)
    assert [(x["il"], x["adet"]) for x in i["iller"]] == [("Ankara", None), ("Van", None)]


def test_il_adi_birebir_tekillestirilir():
    i = ilan([poz("A", [{"il": "İzmir", "adet": 1}]), poz("B", [{"il": "İzmir", "adet": 1}, {"il": "Iğdır", "adet": 1}])])
    b.pozisyon_illeri_birlestir(i)
    assert [x["il"] for x in i["iller"]] == ["İzmir", "Iğdır"]
    assert i["iller"][0]["adet"] == 2


def test_dokunulmayan_durumlar():
    for i in (ilan([poz("A", [{"il": "Ankara", "adet": 1}])], pozisyon_bazli=False, iller=[{"il": "Konya"}]),
              ilan([poz("A", None), poz("B", [])], iller=[{"il": "Konya"}]),
              ilan([{"ad": None, "iller": None}], pozisyon_bazli=True, iller=[{"il": "Konya", "adet": 3}])):
        once = copy.deepcopy(i)
        assert b.pozisyon_illeri_birlestir(i) is False
        assert i == once


def test_kismi_kapsam_ilan_illeri_dusurulmez_adet_bilinmez():
    i = ilan([poz("A", [{"il": "Ankara", "adet": 1, "merkez": True}, {"il": "Van", "adet": 2}]), poz("B", None)],
             iller=[{"il": "Konya", "adet": 4, "kaynak": "tablo"}, {"il": "Van", "adet": 2, "kaynak": "tablo"}])
    assert b.pozisyon_illeri_birlestir(i) is True
    assert i["iller"] == [
        {"il": "Ankara", "adet": None, "pozisyon": None, "kaynak": None, "merkez": True},
        {"il": "Van", "adet": None, "pozisyon": None, "kaynak": None},
        {"il": "Konya", "adet": None, "pozisyon": None, "kaynak": None},
    ]


def test_tek_il_ise_il_alani_doldurulur():
    i = ilan([poz("A", [{"il": "Sinop", "adet": 1}]), poz("B", [{"il": "Sinop", "adet": 2}])])
    b.pozisyon_illeri_birlestir(i)
    assert i["il"] == "Sinop" and i["iller"][0]["adet"] == 3


def test_iki_kez_uygulamak_ayni_sonuc():
    for i in (ilan([poz("A", [{"il": "Ankara", "adet": 1, "merkez": True}]), poz("B", [{"il": "Van", "adet": 2}])]),
              ilan([poz("A", [{"il": "Ankara", "adet": 1}]), poz("B", None)], iller=[{"il": "Konya", "adet": 4}])):
        b.pozisyon_illeri_birlestir(i)
        once = copy.deepcopy(i)
        assert b.pozisyon_illeri_birlestir(i) is False
        assert i == once


def test_gib_elle_dogrulanan_kaydi_14_il():
    """Gerçek elle düzeltme (GİB Tekniker, 20261129-4-5.pdf s.7-9): ilan iller'i yalnız Bilgisayar'ın 8 ilini taşıyordu."""
    d = next(x for x in json.loads((KOK / "data" / "elle_dogrulanan.json").read_text(encoding="utf-8"))
             if x["url"].endswith("20261129-4-5.pdf") and x.get("sayfa") == [7, 9])
    i = {"id": "rg-7e574eb20a-3", "il": None}
    i.update({k: v for k, v in d.items() if not k.startswith("_")})
    assert len(i["iller"]) == 8
    assert b.pozisyon_illeri_birlestir(i) is True
    adlar = [x["il"] for x in i["iller"]]
    assert len(adlar) == len(set(adlar)) == 14
    for il in ("Gaziantep", "Samsun", "İzmir", "Zonguldak", "Adana", "Antalya", "Ankara", "Van"):
        assert il in adlar
    ad = {x["il"]: x for x in i["iller"]}
    assert ad["Ankara"]["merkez"] is True and ad["Ankara"]["adet"] == 3
    assert ad["İstanbul"]["adet"] == 5 and ad["Gaziantep"]["adet"] == 2 and ad["İzmir"]["adet"] == 3
    assert ad["Van"]["pozisyon"] == "Tekniker (Bilgisayar)" and ad["Ankara"]["pozisyon"] is None
    # il toplamı = pozisyon adetleri toplamı
    assert sum(x["adet"] for x in i["iller"]) == sum(p["adet"] for p in i["pozisyonlar"])
