"""Kariyer Kapısı toplayıcısı: ağsız testler (fikstür: tests/fikstur/kk_ilan.json, kk_liste.json)."""
import json
import re
from pathlib import Path

import pytest

import kariyerkapisi as kk

FIK = Path(__file__).resolve().parent / "fikstur"


@pytest.fixture(scope="module")
def liste():
    return json.loads((FIK / "kk_liste.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def detay():
    return json.loads((FIK / "kk_ilan.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def oge(liste, detay):
    return next(x for x in liste if x["ilanBaslik"] == detay["ilanBaslik"])


def test_bbcode_etiketler_temizlenir():
    s = kk.bbcode_temizle("[justify][size=14pt][b]BAŞLIK[/b][/size]\nmetin [i]eğik[/i]&nbsp;x &amp; y[/justify]")
    assert "[" not in s and "BAŞLIK\nmetin eğik" in s and "&" in s and "&amp;" not in s


def test_bbcode_url():
    assert kk.bbcode_temizle("[url=https://a.gov.tr/x.pdf][b]Tıklayınız[/b][/url]") == "Tıklayınız (https://a.gov.tr/x.pdf)"
    assert kk.bbcode_temizle("[url=https://a.gov.tr]https://a.gov.tr[/url]") == "https://a.gov.tr"
    assert kk.bbcode_temizle("([b]https://kariyerkapisi.gov.tr/isealim[/b])") == "(https://kariyerkapisi.gov.tr/isealim)"


def test_bbcode_tablo_ve_liste():
    s = kk.bbcode_temizle("[table][tr][td][b]Unvan[/b][/td][td]Adet[/td][/tr][tr][td]Tekniker\n(Bilgisayar)[/td][td]3[/td][/tr][/table]\n[*]madde\xa0bir")
    assert "Unvan\tAdet" in s.splitlines()
    assert "Tekniker (Bilgisayar)\t3" in s.splitlines()
    assert "- madde bir" in s.splitlines()


def test_bbcode_gercek_ornek_satir_yapisi(detay):
    s = kk.bbcode_temizle(detay["ilanMetni"])
    assert not re.search(r"\[/?(?:b|i|size|justify|url)\b", s)
    assert "\xa0" not in s and "\n\n" in s
    assert "- 657 sayılı Devlet Memurları" in s
    assert "ortaöğretim kurumlarının herhangi bir alanından mezun olmak" in s.lower()


def test_tarih_saat():
    assert kk._tarih_saat("2026-12-09T17:00:00") == ("2026-12-09", "17:00")
    assert kk._tarih_saat("2026-12-09") == ("2026-12-09", None)
    assert kk._tarih_saat(None) == (None, None)


def test_kayit_alanlari(oge, detay):
    k, neden = kk.kayit_olustur(oge, detay)
    assert neden is None
    assert k["id"] == "kk-" + oge["guid"].replace("-", "")[:12]
    assert k["kaynak"] == "Kariyer Kapısı"
    assert k["kurum"] == "GELİR İDARESİ BAŞKANLIĞI" and k["birim"] == "PERSONEL DAİRE BAŞKANLIĞI"
    assert k["baslik"] == oge["ilanBaslik"]
    assert k["yayin_tarihi"] == "2026-12-02"
    assert k["son_basvuru"] == "2026-12-09" and k["son_basvuru_saat"] == "17:00"
    assert k["url"] == "https://kariyerkapisi.gov.tr/IlanDetay?i=" + oge["guid"]
    assert k["iller"] == [] and k["il_durumu"] == "yok" and k["kapsam"] == "genel"
    assert k["durum"] in {"uygun", "olasi", "incelenmeli", "uygun_degil"}
    assert k["pozisyon_bazli"] is False and len(k["pozisyonlar"]) == 1
    p = k["pozisyonlar"][0]
    assert p["puan_turu"] == ["P94"] and p["taban_puan"] == 70
    assert p["ogrenim"] == ["ortaogretim"] and p["dogum_alt"] == "1991-01-01"
    assert p["yas_ust"] == 34 and p["sartlar_okundu"] is False
    json.dumps(k, ensure_ascii=False)


def test_basvuru_yolu_birlesir_tekrarsiz(oge, detay):
    k, _ = kk.kayit_olustur(oge, detay)
    turler = [y["tur"] for y in k["basvuru_yolu"]]
    assert len(turler) == len(set(turler))
    ed = next(y for y in k["basvuru_yolu"] if y["tur"] == "edevlet")
    assert ed["url"] == detay["eDevletServisURL"]
    assert any(y["tur"] == "kariyer_kapisi" for y in k["basvuru_yolu"])


def test_basvuru_yolu_yedek_ve_harici_link():
    guid = "abc"
    assert kk._yollari_birlestir(None, {}, 1, guid) == [{"tur": "kariyer_kapisi", "url": kk.ilan_url(guid)}]
    assert kk._yollari_birlestir(None, {}, 2, guid) is None
    y = kk._yollari_birlestir(None, {"basvuruLinki": "https://kurum.gov.tr/basvuru"}, 1, guid)
    assert y == [{"tur": "kurum_sitesi", "url": "https://kurum.gov.tr/basvuru"}]
    y = kk._yollari_birlestir([{"tur": "edevlet"}], {"eDevletServisURL": "https://www.turkiye.gov.tr/x"}, 1, guid)
    assert y == [{"tur": "edevlet", "url": "https://www.turkiye.gov.tr/x"}]


def test_yurt_disi_elenir_duyuru_tipi_elenmez(liste, detay):
    yd = next(x for x in liste if x["ilanTuru"] == "Yurt Dışı Eğitim İlanları")
    k, neden = kk.kayit_olustur(yd, detay)
    assert k is None and "yurt dışı" in neden
    # ilanTipi=2 canlıda gerçek alım ilanı da içeriyor (İçişleri 4/B, DDY): tipe göre elenmez
    duy = dict(next(x for x in liste if x["ilanTipi"] == 2), ilanBaslik=detay["ilanBaslik"])
    k, neden = kk.kayit_olustur(duy, detay)
    assert k is not None and neden is None


def test_iptal_ve_akademik_elenir(oge, detay):
    d = dict(detay, ilanMetni="[b]İLAN İPTAL EDİLMİŞTİR[/b]\nSözleşmeli personel alım ilanı iptal edilmiştir.")
    o = dict(oge, ilanBaslik="X BAŞKANLIĞI - SÖZLEŞMELİ PERSONEL ALIM İLANI İPTALİ")
    assert kk.kayit_olustur(o, d)[0] is None
    o = dict(oge, ilanBaslik="X ÜNİVERSİTESİ ÖĞRETİM ÜYESİ ALIM İLANI")
    assert kk.kayit_olustur(o, detay)[0] is None
