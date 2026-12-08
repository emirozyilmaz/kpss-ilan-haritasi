"""RG <-> Kariyer Kapısı tekilleştirme ve KK 'şartlar ekte' kuralı (ağsız, satır içi fikstür)."""
import birlestir as b
import kariyerkapisi as kk


def rg(id, kurum, baslik, tarih, durum="uygun", ogrenim=None, **ek):
    return {"id": id, "kaynak": "Resmî Gazete", "kurum": kurum, "baslik": baslik, "son_basvuru": tarih, "durum": durum,
            "url": f"https://x/{id}.pdf", "basvuru_yolu": [{"tur": "edevlet", "url": "https://e"}],
            "pozisyonlar": [{"ad": None, "ogrenim": ogrenim}], **ek}


def kkk(id, kurum, baslik, tarih, durum="uygun", birim=None, ogrenim=None):
    return {"id": id, "kaynak": "Kariyer Kapısı", "kurum": kurum, "birim": birim, "baslik": f"{kurum} - {baslik}",
            "son_basvuru": tarih, "son_basvuru_saat": "17:00", "durum": durum, "url": f"https://kk/{id}",
            "basvuru_yolu": [{"tur": "edevlet", "url": "https://e"}, {"tur": "kurum_sitesi", "url": "https://k"}],
            "pozisyonlar": [{"ad": None, "ogrenim": ogrenim}]}


GIB_RG = "Gelir İdaresi Başkanlığından"
GIB_KK = "GELİR İDARESİ BAŞKANLIĞI"
PAR = [("Avukat", "SÖZLEŞMELİ AVUKAT GİRİŞ SINAVI İLANI", "Sözleşmeli Avukat"),
       ("Koruma", "SÖZLEŞMELİ KORUMA VE GÜVENLİK GÖREVLİSİ", "SÖZLEŞMELİ KORUMA VE GÜVENLİK GÖREVLİSİ GİRİŞ SINAVI"),
       ("Tekniker", "SÖZLEŞMELİ TEKNİKER GİRİŞ SINAVI İLANI", "SÖZLEŞMELİ TEKNİKER GİRİŞ SINAVI"),
       ("Hizmetli", "SÖZLEŞMELİ DESTEK PERSONELİ (HİZMETLİ)", "SÖZLEŞMELİ DESTEK PERSONELİ (HİZMETLİ)"),
       ("Sofor", "SÖZLEŞMELİ DESTEK PERSONELİ (ŞOFÖR)", "SÖZLEŞMELİ DESTEK PERSONELİ (ŞOFÖR) GİRİŞ SINAVI")]


def test_gib_bes_bese_birebir():
    rgs = [rg(f"rg-gib-{n}", GIB_RG, r, "2026-12-09") for n, r, _ in PAR]
    kks = [kkk(f"kk-{n}", GIB_KK, k, "2026-12-09", birim="PERSONEL DAİRE BAŞKANLIĞI") for n, _, k in reversed(PAR)]
    out, ciftler = b.kk_birlestir(rgs, kks, log=lambda s: None)
    assert len(out) == 5 and len(ciftler) == 5
    assert dict(ciftler) == {f"rg-gib-{n}": f"kk-{n}" for n, _, _ in PAR}
    assert all(o["kaynaklar"] == ["Resmî Gazete", "Kariyer Kapısı"] for o in out)


def test_birlesen_kayitta_rg_esas_kk_ek_bilgi():
    out, _ = b.kk_birlestir([rg("rg-1", "Rektörlüğünden".join(["Selçuk Üniversitesi ", ""]), "SÖZLEŞMELİ PERSONEL ALIM İLANI",
                                "2026-12-21", durum="olasi")],
                            [kkk("kk-1", "SELÇUK ÜNİVERSİTESİ REKTÖRLÜĞÜ", "SÖZLEŞMELİ PERSONEL ALIM İLANI", "2026-12-21", durum="olasi")],
                            log=lambda s: None)
    (s,) = out
    assert s["id"] == "rg-1" and s["durum"] == "olasi" and s["url"] == "https://x/rg-1.pdf"
    assert s["kk_url"] == "https://kk/kk-1" and s["son_basvuru_saat"] == "17:00"
    turler = [(y["tur"], y.get("url")) for y in s["basvuru_yolu"]]
    assert turler.count(("edevlet", "https://e")) == 1 and ("kariyer_kapisi", "https://kk/kk-1") in turler
    assert ("kurum_sitesi", "https://k") in turler
    assert "uyarilar" not in s


def test_belirsiz_eslesmede_iki_kayit_kalir():
    logs = []
    rgs = [rg("rg-a", "Karayolları Genel Müdürlüğünden", "SÖZLEŞMELİ PERSONEL ALIM İLANI", "2026-12-17"),
           rg("rg-b", "Karayolları Genel Müdürlüğünden", "SÖZLEŞMELİ PERSONEL ALIM İLANI", "2026-12-17")]
    out, ciftler = b.kk_birlestir(rgs, [kkk("kk-a", "KARAYOLLARI GENEL MÜDÜRLÜĞÜ", "SÖZLEŞMELİ PERSONEL ALIM", "2026-12-17")],
                                  log=logs.append)
    assert ciftler == [] and len(out) == 3
    assert any(l.startswith("BELİRSİZ EŞLEŞME") for l in logs)


def test_esik_alti_birlestirilmez():
    logs = []
    out, ciftler = b.kk_birlestir([rg("rg-a", "Karayolları Genel Müdürlüğünden", "MÜFETTİŞ YARDIMCILIĞI GİRİŞ SINAVI", "2026-12-18")],
                                  [kkk("kk-a", "KARAYOLLARI GENEL MÜDÜRLÜĞÜ", "SÖZLEŞMELİ PİLOT ALIMI", "2026-12-18")], log=logs.append)
    assert ciftler == [] and len(out) == 2 and logs


def test_tarih_celiskisi_ayri_birakilir():
    logs = []
    out, ciftler = b.kk_birlestir([rg("rg-a", "Rekabet Kurumu Başkanlığından", "REKABET UZMAN YARDIMCILIĞI GİRİŞ SINAVI", "2026-12-21")],
                                  [kkk("kk-a", "REKABET KURUMU BAŞKANLIĞI", "REKABET UZMAN YARDIMCILIĞI GİRİŞ SINAVI", "2026-12-28")],
                                  log=logs.append)
    assert ciftler == [] and len(out) == 2 and any(l.startswith("TARİH ÇELİŞKİSİ") for l in logs)


def test_celiski_uyarisi():
    logs = []
    (s,) = b.kk_birlestir([rg("rg-a", "Mersin Üniversitesi Rektörlüğünden", "SÖZLEŞMELİ BİLİŞİM PERSONELİ ALIM İLANI", "2026-12-10",
                              durum="uygun", ogrenim=["lisans"])],
                          [kkk("kk-a", "MERSİN ÜNİVERSİTESİ REKTÖRLÜĞÜ", "SÖZLEŞMELİ BİLİŞİM PERSONELİ ALIM İLANI", "2026-12-10",
                               durum="uygun_degil", ogrenim=["onlisans"])], log=logs.append)[0]
    assert len(s["uyarilar"]) == 2 and all("Kaynaklar çelişiyor" in u and "ilana bakın" in u for u in s["uyarilar"])
    assert s["durum"] == "uygun"          # RG durumu esas kalır
    assert sum(l.startswith("ÇELİŞKİ") for l in logs) == 2


def test_incelenmeli_celiski_sayilmaz():
    (s,) = b.kk_birlestir([rg("rg-a", "Dışişleri Bakanlığı Avrupa Birliği Başkanlığından", "4/B SÖZLEŞMELİ DESTEK PERSONELİ (ŞOFÖR) ALIM İLANI",
                              "2026-12-14", durum="uygun", ogrenim=["ortaogretim"])],
                          [kkk("kk-a", "AVRUPA BİRLİĞİ BAŞKANLIĞI", "SÖZLEŞMELİ DESTEK PERSONELİ (ŞOFÖR) İLANI", "2026-12-14",
                               durum="incelenmeli")], log=lambda s: None)[0]
    assert s["durum"] == "uygun" and "uyarilar" not in s and s["id"] == "rg-a"


def test_tarim_birim_ayirir():
    rgs = [rg("rg-dkmp", "Tarım ve Orman Bakanlığı Doğa Koruma ve Millî Parklar Genel Müdürlüğünden", "SÖZLEŞMELİ PERSONEL ALIM İLANI", "2026-12-13")]
    out, c = b.kk_birlestir(rgs, [kkk("kk-uy", "TARIM VE ORMAN BAKANLIĞI", "SÖZLEŞMELİ PERSONEL ALIM İLANI", "2026-12-13",
                                       birim="PERSONEL GENEL MÜDÜRLÜĞÜ")], log=lambda s: None)
    assert c == []
    out, c = b.kk_birlestir(rgs, [kkk("kk-dk", "TARIM VE ORMAN BAKANLIĞI", "SÖZLEŞMELİ PERSONEL ALIM İLANI", "2026-12-13",
                                       birim="DOĞA KORUMA VE MİLLİ PARKLAR GENEL MÜDÜRLÜĞÜ")], log=lambda s: None)
    assert c == [("rg-dkmp", "kk-dk")]


def test_belediye_adi_sadelesir():
    assert b.kurum_sozcukleri("Bolu İli Mudurnu Belediye Başkanlığından", rg=True) == ["mudurnu", "belediye", "başkanlığı"]


def test_kk_sartlar_ekte_incelenmeli():
    metin = "Ek-1 listede unvanı, sayısı ve özel şartları belirtilen sözleşmeli personel alınacaktır."
    assert kk.sartlar_ekte(metin)
    assert kk.sartlar_ekte("Ekli tabloda belirtilen şartları taşımak") and kk.sartlar_ekte("ilan ekinde yer alan liste")
    assert not kk.sartlar_ekte("4/B Esaslarının Ek 2 nci maddesinin (b) fıkrası uyarınca")
    assert not kk.sartlar_ekte("Ek süre tanınabilir. Ek Dosya sekmesi")
    d = {"kurumAdi": "AVRUPA BİRLİĞİ BAŞKANLIĞI", "birimAdi": "X", "basTarih": "2026-12-01T00:00:00", "bitTarih": "2026-12-14T23:59:00",
         "ilanMetni": "AVRUPA BİRLİĞİ BAŞKANLIĞI sözleşmeli destek personeli. " + metin}
    k, _ = kk.kayit_olustur({"guid": "add4bb83-a310-4b00-9f8b-6771300863f5", "ilanBaslik": "ŞOFÖR", "ilanTuru": "Kamu"}, d)
    assert k["durum"] != "uygun_degil"      # ek atfı varsa kanıtsız "uygun değil" yayımlanmaz


def _su(rg_yayin="2026-11-26", kk_yayin="2026-11-26"):
    r = rg("rg-su", "Tarım ve Orman Bakanlığı Türkiye Su Enstitüsü Başkanlığından", "SÖZLEŞMELİ PERSONEL ALIM İLANI", None,
           durum="uygun_degil", yayin_tarihi=rg_yayin, nedenler=[])
    k = kkk("kk-su", "TÜRKİYE SU ENSTİTÜSÜ BAŞKANLIĞI", "SÖZLEŞMELİ PERSONEL ALIM İLANI - BİLGİSAYAR MÜHENDİSİ (İSTANBUL)",
            "2026-12-25", durum="uygun_degil")
    k["yayin_tarihi"] = kk_yayin
    return r, k


def test_tarihsiz_rg_kk_ile_birlesir():
    r, k = _su()
    out, ciftler = b.kk_birlestir([r], [k], log=lambda s: None)
    assert ciftler == [("rg-su", "kk-su")] and len(out) == 1
    assert out[0]["son_basvuru"] == "2026-12-25" and out[0]["son_basvuru_saat"] == "17:00"
    assert "Son başvuru tarihi Kariyer Kapısı'ndan alındı" in out[0]["nedenler"]


def test_tarihsiz_rg_pencere_disinda_birlesmez():
    r, k = _su(rg_yayin="2026-10-01")
    out, ciftler = b.kk_birlestir([r], [k], log=lambda s: None)
    assert ciftler == [] and len(out) == 2


def test_tarihsiz_rg_ayni_kurumda_birden_cok_aday_belirsiz():
    r, k = _su()
    k2 = dict(k, id="kk-su2", baslik="TÜRKİYE SU ENSTİTÜSÜ BAŞKANLIĞI - SÖZLEŞMELİ PERSONEL ALIM İLANI - AVUKAT")
    logs = []
    out, ciftler = b.kk_birlestir([r], [k, k2], log=logs.append)
    assert ciftler == [] and len(out) == 3 and any("BELİRSİZ" in l for l in logs)
    r2 = dict(r, id="rg-su2")
    out, ciftler = b.kk_birlestir([r, r2], [k], log=logs.append)
    assert ciftler == [] and len(out) == 3


def _celiskili(**ek):
    return ([rg("rg-a", "Mersin Üniversitesi Rektörlüğünden", "SÖZLEŞMELİ BİLİŞİM PERSONELİ ALIM İLANI", "2026-12-10",
                durum="uygun_degil", **ek)],
            [kkk("kk-a", "MERSİN ÜNİVERSİTESİ REKTÖRLÜĞÜ", "SÖZLEŞMELİ BİLİŞİM PERSONELİ ALIM İLANI", "2026-12-10", durum="uygun")])


def test_elle_dogrulanmis_celiski_uyari_gostermez():
    logs = []
    rl, kl = _celiskili()
    (s,) = b.kk_birlestir(rl, kl, log=logs.append, elle_idler={"rg-a"})[0]
    assert "uyarilar" not in s and s["durum"] == "uygun_degil"
    assert any(l.startswith("ÇELİŞKİ (elle doğrulanmış, RG esas)") for l in logs)


def test_elle_olmayan_celiski_uyari_verir():
    logs = []
    rl, kl = _celiskili()
    (s,) = b.kk_birlestir(rl, kl, log=logs.append)[0]
    assert len(s["uyarilar"]) == 1 and any(l.startswith("ÇELİŞKİ:") for l in logs)
