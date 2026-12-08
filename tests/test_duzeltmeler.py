"""D2 denetim düzeltmeleri: akademik ilan, belge iptali, 'N yaşından gün almamış', özel kontenjan, bölüm listesi."""
import resmigazete as R
import sartlar as S

KURUM = "Örnek Üniversitesi Rektörlüğünden"


# ---------------------------------------------------------------- 1. akademik
def test_akademik_ilk_400_disinda():
    metin = (KURUM + ":\nBaşvuru Tarihi : 06.11.2026\n" + "Üniversitemize 2547 sayılı Kanun uyarınca tam zamanlı kadrolara " * 6
             + "\n“Öğretim Elemanı” alınacaktır. Doktor Öğretim Üyesi, Öğretim Görevlisi ve Araştırma Görevlisi kadrolarına KPSS aranmaz.")
    assert R.siniflandir(KURUM, metin) == {"personel": False}


def test_akademik_unvan_pozisyon_adlari():
    for ad in ("Prof. Dr.", "Doç. Dr.", "Dr. Öğr. Üyesi", "Öğretim Görevlisi", "Araştırma Görevlisi", "Doktor Öğretim Üyesi"):
        assert R.AKADEMIK_UNVAN.search(ad), ad
    for ad in ("Tekniker (Bilgisayar)", "Zabıta Memuru", "Destek Personeli (Şoför)", "Mühendis (Gıda)"):
        assert not R.AKADEMIK_UNVAN.search(ad), ad


def test_tek_ogretim_elemani_gecisi_personel_ilanini_dusurmez():
    metin = KURUM + ":\nSÖZLEŞMELİ PERSONEL ALIM İLANI\nKPSS P93 ile önlisans Bilgisayar Programcılığı mezunu tekniker alınacaktır. " \
            "Başvuru şartları aşağıdadır. " * 20 + "Öğretim elemanı kadroları bu ilana dahil değildir."
    assert R.siniflandir(KURUM, metin).get("personel") is True


# ---------------------------------------------------------------- 2. belge iptali
def test_laboratuvar_izin_belgesi_iptali_personel_degil():
    metin = ("Çevre Bakanlığı Yapı İşleri Genel Müdürlüğünden:\nİstanbul ilinde faaliyet gösteren 708 no.lu laboratuvar izin belgesine sahip "
             "Momentum Laboratuvar Ltd. Şti.’nin laboratuvar izin belgesinin 4708 sayılı Kanunun (e) bendinin (2) no.lu alt bendi uyarınca "
             "iptal edilerek ... deney yapan elemanı X (Deney Yapan Eleman, Tekniker) üç yıl süreyle görev alamayacağı uygun görülmüştür.\nİlgililere duyurulur.")
    assert R.siniflandir("Çevre Bakanlığı", metin) == {"personel": False}


def test_belge_iptali_kurali_alim_ilanini_dusurmez():
    metin = ("Örnek Belediye Başkanlığından:\nSÖZLEŞMELİ PERSONEL ALIM İLANI\nTekniker alınacaktır. Başvuru için faaliyet belgesi ibraz edilir; "
             "belgesi iptal edilenler başvuru yapamaz. KPSS P93 aranır, önlisans Bilgisayar Programcılığı.")
    assert R.siniflandir("Örnek Belediye", metin).get("personel") is True


# ---------------------------------------------------------------- 3. yaş
def test_gun_almamis_n_eksi_1():
    deg, _ = S._yas_degerleri("başvuru tarihi itibariyle 36 yaşından gün almamış olmak.")
    assert deg == {35}
    deg, _ = S._yas_degerleri("35 yaşını doldurmamış olmak")
    assert deg == {34}


def test_gun_almamis_pozisyon_ve_not():
    metin = "Örnek Kurum:\nPERSONEL ALIM İLANI\nKPSS P93 ile Tekniker alınacaktır. Son başvuru tarihi itibariyle 36 (otuz altı) yaşından gün almamış olmak."
    poz = S.cikar_metin(metin, "Örnek Kurum")["pozisyonlar"][0]
    assert poz["yas_ust"] == 35
    assert len(poz["diger"]) == 1 and len(poz["diger"][0]) <= 60 and "referans tarihine göre" in poz["diger"][0] and "başvurulamaz" not in poz["diger"][0]
    # 'doldurmamış' kalıbında not yok
    poz2 = S.cikar_metin("Kurum:\nPERSONEL ALIM İLANI\n35 yaşını doldurmamış olmak.", "Kurum")["pozisyonlar"][0]
    assert poz2["yas_ust"] == 34 and poz2["diger"] == []


# ---------------------------------------------------------------- 4. özel kontenjan
def test_ozel_kontenjan_baslik_tum_pozisyonlar():
    metin = ("Aydın Adnan Menderes Üniversitesi Rektörlüğünden:\nESKİ HÜKÜMLÜ / TERÖRLE MÜCADELEDE MALUL SAYILMAYACAK\nŞEKİLDE YARALANAN İŞÇİ ALIM İLANI\n"
             "657 sayılı Kanun kapsamında İŞKUR aracılığıyla Tarım İşçisi alınacaktır.")
    s = S.cikar_metin(metin, "Aydın Adnan Menderes Üniversitesi")
    assert s["pozisyonlar"][0]["ozel_kontenjan"] == "eski hükümlü/TMY"
    assert s["ozel_kontenjan_ipucu"] is None


def test_ozel_kontenjan_ilk_paragraf_yonetmelik():
    metin = ("Ondokuz Mayıs Üniversitesi Rektörlüğünden\nSÜREKLİ İŞÇİ ALIM İLANI\nÜniversitemiz birimlerinde 4857 sayılı İş Kanunu ve Kamu Kurum ve "
             "Kuruluşlarında Eski Hükümlü veya Terörle Mücadelede Malul Sayılmayacak Şekilde Yaralananların İşçi Olarak Alınmasında Uygulanacak "
             "Usul ve Esaslar Hakkında Yönetmelik hükümleri kapsamında 21 adet Sürekli İşçi alınacaktır.\nPozisyon Unvanı Mezuniyet")
    assert S.ilan_ozel_grup(metin) == "eski hükümlü/TMY"


def test_ozel_kontenjan_ipucu_tablo_ici():
    metin = ("Kıyı Emniyeti Genel Müdürlüğünden:\n9 KİŞİLİK DAİMİ İŞÇİ STATÜSÜNDE PERSONEL ALIM İLANI\nTALEP EDİLEN İŞÇİ ÖĞRENİM MEZUN OLUNAN KPSS PUAN\n"
             "ÜNVAN DİĞER NİTELİKLER VE ŞARTLAR\n• Kamu Kurum ve Kuruluşlarına Eski Hükümlü veya Terörle Mücadelede Malul Sayılmayacak Şekilde "
             "Yaralananların İşçi Olarak Alınmasında Uygulanacak Usul ve Esaslar Hakkında Yönetmeliğin 4 üncü maddesinde belirtilen eski\n"
             "hükümlü belgesine sahip olmak.\n• Geçerliliği devam eden en az yüzde 40 engelli sağlık kurulu raporuna sahip olmak.")
    assert S.ilan_ozel_grup(metin) is None  # tablo içi: ilanın tamamını bölmez
    s = S.cikar_metin(metin, "Kıyı Emniyeti Genel Müdürlüğü")
    assert s["pozisyonlar"][0]["ozel_kontenjan"] is None
    assert s["ozel_kontenjan_ipucu"] == "eski hükümlü/TMY, engelli"


def test_ozel_kontenjan_standart_kaliplar_tetiklemez():
    for t in (
        "Engelli adaylar ÖSYM'ye başvurmak kaydıyla engel/sağlık durumlarına uygun olarak “Engelli Salonu”nda sınava alınacaklardır.",
        "Görevin yapılmasına engel olabilecek vücut ve akıl hastalığı ile engelli bulunmamak.",
        "Engelli personel istihdamına ilişkin hükümler saklı kalmak kaydıyla görevini yapabilecek olmak.",
        "Engelli olduğunu belgeleyen adaylar başvuru sırasında sağlık raporunu yükler.",
        "Herhangi bir sosyal güvenlik kurumundan emeklilik, yaşlılık veya malullük aylığı almıyor olmak.",
        "Şehit Mehmet Bayraktar Caddesi No:3 Çankaya/ANKARA adresinde sözlü sınav yapılacaktır.",
        "Engelli, eski hükümlü ve terörle mücadelede malul sayılmayanlar için ayrı kontenjan ayrılmamıştır.",
    ):
        metin = "Örnek Kurum:\nPERSONEL ALIM İLANI\n" + t
        assert S.ozel_kontenjan_ipucu(metin) is None, t
        assert S.ilan_ozel_grup(metin) is None, t


def test_ozel_kontenjan_ipucu_alani_her_cikista_var():
    s = S.cikar_metin("Kurum:\nPERSONEL ALIM İLANI\nTekniker alınacaktır.", "Kurum")
    assert "ozel_kontenjan_ipucu" in s and s["ozel_kontenjan_ipucu"] is None


# ---------------------------------------------------------------- 5. bölüm
def test_ortaogretim_herhangi_birinden():
    b, h, tam = S.bolum_coz_tam(["Ortaöğretim kurumlarının herhangi birinden mezun olmak."])
    assert (b, h) == (None, True)
    assert S.bolum_coz(["-Ortaöğretim kurumlarının herhangi birinden mezun olmak."]) == (None, True)


def test_bolum_cumle_parcasi_temizlenir():
    b, h, tam = S.bolum_coz_tam(["Lisans düzeyinde eğitim veren kurumların kamu yönetimi, yerel yönetimler, işletme programlarının birinden mezun olmak."])
    assert b == ["kamu yönetimi", "yerel yönetimler", "işletme"] and h is False
    assert all("eğitim veren" not in x for x in b)


def test_bolum_kirpik_liste_tam_degil():
    b, h, tam = S.bolum_coz_tam(["Elektrik, Elektronik, vb. önlisans programlarından mezun olmak."])
    assert tam is False
    assert b and all("vb" not in x.lower() for x in b)
    b2, h2, tam2 = S.bolum_coz_tam(["Elektrik, Elektronik önlisans programlarından mezun olmak."])
    assert b2 == ["Elektrik", "Elektronik"] and tam2 is True


def test_bolumler_tam_yalniz_false_yazilir():
    assert "bolumler_tam" not in S._poz("x", 1, None, ["a"], False, None, None, None, None, None, None, None, None, True, "tablo", True)
    assert S._poz("x", 1, None, ["a"], False, None, None, None, None, None, None, None, None, True, "tablo", False)["bolumler_tam"] is False


def test_dogum_alt_ay_adli():
    from sartlar import _dogum_alt
    for t in ("ocak ayının birinci günü itibarıyla 36 yaşından gün almamış olmak (1 Ocak 1991 ve sonrası doğumlu olanlar)",
              "1 Ocak 1991 tarihinden itibaren doğanlar", "1 Ocak 1991 ve daha sonra doğanlar", "01.01.1991 ve sonrası doğumlu"):
        assert _dogum_alt(t) == {"1991-01-01"}, t
    # "tarihinden sonra doğmuş" tarihi kapsamaz -> ertesi gün
    assert _dogum_alt("01 OCAK 1991 tarihinden sonra doğmuş olmak") == {"1991-01-02"}
    assert _dogum_alt("01.01.1992 tarihinden sonra doğmuş olmak") == {"1992-01-02"}
    assert _dogum_alt("15 AĞUSTOS 1988 ve sonrası doğanlar") == {"1988-08-15"}
    # doğum bağlamı yoksa / takvimde olmayan tarih: alınmaz
    assert _dogum_alt("15 Mart 2012 ve sonrası mezun olanlar") == set()
    assert _dogum_alt("1 Ocak 1991 tarihinden sonra doğrudan atanmış") == set()
    assert _dogum_alt("31.02.1990 ve sonrası doğanlar") == set()
    assert _dogum_alt("1 Ocak 1991 tarihinde göreve başlamış olmak") == set()


def test_gun_almamis_notu_referans_tarihli():
    from sartlar import _yas_notu
    n = _yas_notu("36 yaşından gün almamış olmak", 35)
    assert n and "referans" in n and "başvurulamaz" not in n and len(n) <= 60
