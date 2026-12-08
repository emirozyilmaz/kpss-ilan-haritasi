"""D2: uygun_degil kaydı tutulur, akademik/iptal düşer, elendi->uygun_degil, surum 2, cikar hatası düşürmez."""
import json
from pathlib import Path

import birlestir
import resmigazete
import tablo

K = {"kurum": "Örnek Belediye Başkanlığından", "pdf": "https://x/y.pdf", "tarih": "2026-12-01", "dosya": "y.pdf"}
GIRIS = "Örnek Belediye Başkanlığından:\n{b}\n"
GOVDE = ("Belediyemiz bünyesinde 4/B sözleşmeli personel alınacaktır. Lisans mezunu, KPSS P3 puanı ile "
         "Hukuk Fakültesi mezunu olmak. Başvurular 10.12.2026 tarihine kadar yapılır. ") * 6


def _kayit(baslik, govde=GOVDE, monkeypatch=None):
    metin = GIRIS.format(b=baslik) + govde
    return resmigazete._kayit(K, Path("yok.pdf"), [metin], 0, 0, None)


def _tablosuz(monkeypatch):
    monkeypatch.setattr(tablo, "iller_cikar", lambda *a, **k: {"iller": [], "il_durumu": "yok", "sorunlar": []})


def test_uygun_degil_tutulur(monkeypatch):
    _tablosuz(monkeypatch)
    r = _kayit("SÖZLEŞMELİ PERSONEL ALIM İLANI")
    assert r is not None and r["durum"] == "uygun_degil"
    assert r["kapsam"] == "genel" and len(r["pozisyonlar"]) >= 1
    assert "pozisyon_bazli" in r and "basvuru_yolu" in r


def test_akademik_ve_iptal_duser(monkeypatch):
    _tablosuz(monkeypatch)
    assert _kayit("ÖĞRETİM ÜYESİ ALIM İLANI") is None
    assert _kayit("PERSONEL ALIM İLANI İPTALİ") is None


def test_cikar_hatasi_kaydi_dusurmez(monkeypatch):
    _tablosuz(monkeypatch)
    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(resmigazete.sartlar, "cikar", boom)
    r = _kayit("SÖZLEŞMELİ PERSONEL ALIM İLANI")
    assert r is not None and r["pozisyon_bazli"] is False
    p = r["pozisyonlar"][0]
    assert p["sartlar_okundu"] is False and p["kaynak"] == "metin" and p["ad"] is None
    assert r["basvuru_yolu"] is None and r["kurum_turu"] is None


def test_birlestir_elendi_ve_surum(tmp_path, monkeypatch):
    rg = tmp_path / "rg.json"
    base = {"kurum": "K", "yayin_tarihi": "2999-01-01", "son_basvuru": "2999-02-01", "nedenler": []}
    rg.write_text(json.dumps([
        {**base, "id": "a", "durum": "uygun", "url": "u1"},
        {**base, "id": "b", "durum": "uygun_degil", "url": "u2"},
        {**base, "id": "c", "durum": "uygun", "url": "u3"},
    ]), encoding="utf-8")
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "elle_dogrulanan.json").write_text(json.dumps([
        {"url": "u3", "durum": "elendi", "pozisyonlar": [{"ad": "Elle"}], "basvuru_yolu": [{"tur": "edevlet"}]},
    ]), encoding="utf-8")
    hedef = tmp_path / "out.json"
    monkeypatch.setattr(birlestir, "KOK", tmp_path)
    monkeypatch.setattr(birlestir, "KAYNAKLAR", [rg])
    monkeypatch.setattr(birlestir, "HEDEF", hedef)
    birlestir.main()
    v = json.loads(hedef.read_text(encoding="utf-8"))
    assert v["surum"] == 2
    d = {i["id"]: i for i in v["ilanlar"]}
    assert d["c"]["durum"] == "uygun_degil"
    assert d["c"]["pozisyonlar"] == [{"ad": "Elle"}] and d["c"]["basvuru_yolu"] == [{"tur": "edevlet"}]
    assert [i["id"] for i in v["ilanlar"]][0] == "a"
    assert {i["durum"] for i in v["ilanlar"][1:]} == {"uygun_degil"}
