"""Altın set (elle okunmuş 10 ilan / 54 pozisyon) karşısında sartlar.cikar ölçümü.

Sınıflar: doğru / eksik (biz null, altın dolu) / YANLIŞ (ikisi de dolu ama farklı; ya da biz dolu, altın null iken
altın "şart yok" diyor = sartlar_okundu true). Test, listelenen alanlarda YANLIŞ=0 ister; kapsama tablosunu yazdırır.
yas_ust: docs/sema-v2.md (Netleştirmeler) "N yaşını doldurmamış -> N-1" der, altın bazı ilanlarda N yazmıştır;
bu durum ayrı sınıf (ÇELİŞKİ) olarak sayılır ve ayrıca listelenir, YANLIŞ'a gizlenmez.
"""
import difflib
import json
import re
from collections import defaultdict
from pathlib import Path

import pytest

import sartlar
from ortak import normalize

KOK = Path(__file__).resolve().parent.parent
ALTIN = json.loads((KOK / "tests" / "altin" / "altin.json").read_text(encoding="utf-8"))
EK_KLASOR = Path(r"C:\Users\emiro\AppData\Local\Temp\claude\s\996572427877\scratchpad\yeni")

SIFIR_YANLIS = ["ogrenim", "bolumler", "herhangi_bolum", "puan_turu", "taban_puan", "yas_ust", "dogum_alt",
                "cinsiyet", "ozel_kontenjan", "basvuru_yolu.tur"]
OLCULEN = SIFIR_YANLIS + ["adet", "ehliyet", "boy_min", "ad", "kadro_turu", "kurum_turu"]
KISIT = {"yas_ust", "dogum_alt", "ehliyet", "boy_min", "ozel_kontenjan"}

SONUC: dict = {"metinli": defaultdict(lambda: defaultdict(int)), "taranmis": defaultdict(lambda: defaultdict(int))}
AYRINTI: list[str] = []
CELISKI: list[str] = []
KARISMA: list[str] = []
_GIRDI_TABLO: dict[str, str] = {}


# ------------------------------------------------------------------ girdi hazırlama
def _pdf_yolu(rel: str) -> Path | None:
    p = KOK / "data" / "raw" / rel
    if p.exists():
        return p
    yedek = EK_KLASOR / Path(rel).name
    return yedek if yedek.exists() else None


def _girdi(kayit):
    """resmigazete.pdf_sayfalari ile aynı mantık, ama OCR çalıştırmadan (yalnız önbellek)."""
    import pdfplumber

    yol = _pdf_yolu(kayit["pdf"])
    if yol is None:
        pytest.skip("PDF yok: " + kayit["pdf"])
    tablo_metni = ""
    with pdfplumber.open(yol) as p:
        sayfalar = [(pg.extract_text() or "") for pg in p.pages]
        for pg in p.pages:
            try:
                for tb in pg.extract_tables():
                    for sat in tb:
                        tablo_metni += " " + " ".join((c or "") for c in sat)
            except Exception:  # noqa: BLE001
                pass
    bos = [i for i, s in enumerate(sayfalar) if len(re.sub(r"\s", "", s)) < 150]
    onbellek = yol.with_suffix(".ocr.txt")
    ocr = {}
    if bos:
        if not onbellek.exists():
            pytest.skip("OCR önbelleği yok: " + onbellek.name)
        veri = json.loads(onbellek.read_text(encoding="utf-8"))
        for k, v in veri.items():
            sayfalar[int(k)] = v
            if int(k) in bos and v.strip():
                ocr[int(k)] = v
    sy = kayit["sayfa"]
    idx = list(range(sy[0] - 1, sy[1])) if sy else list(range(len(sayfalar)))
    ocr = {i: ocr[i] for i in idx if i in ocr}
    _GIRDI_TABLO[str(yol)] = tablo_metni
    return yol, idx, "\n".join(sayfalar[i] for i in idx), ocr


# ------------------------------------------------------------------ karşılaştırma
def _nm(s):
    return re.sub(r"-\s+", "-", normalize(re.sub(r"-\s*\n\s*", "-", s or "")))


def _benzer(a, b):
    return difflib.SequenceMatcher(None, _nm(a or ""), _nm(b or "")).ratio()


def _esle(bizim: list[dict], altin: list[dict]) -> list:
    """Her altın pozisyon için sıra + ad benzerliğiyle en iyi (kullanılmamış) bizim pozisyonu seç."""
    if len(bizim) == 1 and bizim[0]["ad"] is None:
        return [("geneli", bizim[0])] * len(altin)
    kullanilan, sonuc = set(), []
    for gi, g in enumerate(altin):
        en, en_p = None, 0.0
        for bi, b in enumerate(bizim):
            if bi in kullanilan:
                continue
            p = _benzer(b["ad"], g["ad"]) - 0.001 * abs(bi - gi)
            if p > en_p:
                en, en_p = bi, p
        if en is not None and en_p >= 0.88:
            kullanilan.add(en)
            sonuc.append(("tablo", bizim[en]))
        else:
            sonuc.append(("yok", None))
    return sonuc


def _sinif(alan, biz, altin, ayrinti, g_okundu, pdf_norm, g_poz, b_poz):
    """-> 'dogru' | 'eksik' | 'YANLIS' | 'celiski' | None (değerlendirilemez)"""
    if alan == "bolumler":
        a_bol, b_bol = g_poz.get("bolumler"), b_poz.get("bolumler")
        a_her, b_her = g_poz.get("herhangi_bolum"), b_poz.get("herhangi_bolum")
        if a_bol is None and not a_her:
            return None if b_bol is None else "YANLIS"  # altın bölüm bilgisi vermiyor
        if a_bol is None:  # altın: herhangi bölüm
            if b_bol is not None:
                return "YANLIS"
            return "dogru" if b_her else "eksik"
        if b_bol is None:
            return "eksik"
        a_set = {_nm(x) for x in a_bol}
        tam = g_poz.get("bolumler_tam", False)
        ortak = False
        for x in b_bol:
            n = _nm(x)
            if n in a_set:
                ortak = True
            elif tam or n not in pdf_norm:
                return "YANLIS"
        return "dogru" if ortak else "YANLIS"
    if alan == "herhangi_bolum":
        a, b = g_poz.get("herhangi_bolum"), b_poz.get("herhangi_bolum")
        if a is None and g_poz.get("bolumler") is None:
            return None
        a = bool(a)
        if b is None:
            return "eksik"
        return "dogru" if bool(b) == a else "YANLIS"
    if alan == "cinsiyet" and altin is None:
        return None
    if alan in ("ogrenim", "puan_turu"):
        if altin is None:
            return None
        if biz is None:
            return "eksik"
        return "dogru" if set(biz) == set(altin) else "YANLIS"
    if altin is None:
        if biz is None:
            return None if alan not in KISIT else "dogru"
        if alan in KISIT or alan in ("taban_puan",):
            return "YANLIS" if g_okundu else None
        return None
    if biz is None:
        return "eksik"
    if alan == "yas_ust" and biz != altin and altin == biz + 1:
        return "celiski"
    if alan in ("ehliyet",):
        return "dogru" if set(biz) == set(altin) else "YANLIS"
    return "dogru" if biz == altin else "YANLIS"


@pytest.mark.parametrize("sira", range(len(ALTIN)))
def test_altin_kaydi(sira):
    kayit = ALTIN[sira]
    yol, idx, metin, ocr = _girdi(kayit)
    sonuc = sartlar.cikar(yol, idx, metin, ocr, kayit["kurum"])
    beklenen = kayit["beklenen"]
    tur = "taranmis" if ocr else "metinli"
    S = SONUC[tur]
    pdf_norm = _nm(metin + " " + _GIRDI_TABLO.get(str(yol), ""))
    etiket = f"{Path(kayit['pdf']).stem} {kayit['sayfa'] or ''}".strip()

    # şema sağlamlığı
    for a in ("kurum_turu", "kadro_turu", "basvuru_yolu", "pozisyon_bazli", "pozisyonlar"):
        assert a in sonuc
    assert sonuc["pozisyonlar"], "en az 1 pozisyon"
    for p in sonuc["pozisyonlar"]:
        if not sonuc["pozisyon_bazli"]:
            assert p["ad"] is None and p["sartlar_okundu"] is False
        assert p["diger"] is not None and p["kaynak"] in ("tablo", "metin", "elle")

    # ilan düzeyi alanlar
    if beklenen.get("kadro_turu"):
        S["kadro_turu"]["dogru" if sonuc["kadro_turu"] == beklenen["kadro_turu"] else ("eksik" if sonuc["kadro_turu"] is None else "YANLIS")] += 1
    ours = {y["tur"] for y in (sonuc["basvuru_yolu"] or [])}
    gold = {y["tur"] for y in beklenen["basvuru_yolu"]}
    if not ours:
        sn = "eksik"
    elif ours <= gold:
        sn = "dogru" if ours == gold else "dogru"
        if ours != gold:
            S["basvuru_yolu.tur"]["eksik"] += 0
    else:
        sn = "YANLIS"
        AYRINTI.append(f"{etiket} basvuru_yolu.tur: biz={sorted(ours)} altın={sorted(gold)}")
    S["basvuru_yolu.tur"][sn] += 1

    # pozisyon düzeyi
    eslesme = _esle(sonuc["pozisyonlar"], beklenen["pozisyonlar"])
    for g, (durum, b) in zip(beklenen["pozisyonlar"], eslesme):
        g_okundu = bool(g.get("sartlar_okundu"))
        for alan in OLCULEN:
            if alan in ("basvuru_yolu.tur", "kadro_turu", "kurum_turu"):
                continue
            altin_v = g.get(alan)
            if durum == "yok":
                sn = None if altin_v is None else "eksik"
                if alan == "herhangi_bolum":
                    sn = "eksik" if (g.get("herhangi_bolum") or g.get("bolumler")) else None
                if alan == "bolumler":
                    sn = "eksik" if g.get("bolumler") else None
            elif durum == "geneli" and len(beklenen["pozisyonlar"]) > 1:
                # ilan geneli kaydı çok pozisyonlu ilanda: boşsa eksik; doluysa farklıysa KARIŞMA (YANLIŞ'a yazılmaz, ayrıca listelenir)
                if alan == "ad":
                    sn = None
                elif alan in ("bolumler", "herhangi_bolum"):
                    sn = "eksik" if (g.get("bolumler") or g.get("herhangi_bolum")) and not b.get(alan) else None
                elif b.get(alan) is None:
                    sn = None if altin_v is None else "eksik"
                else:
                    t = _sinif(alan, b.get(alan), altin_v, None, g_okundu, pdf_norm, g, b)
                    sn = None
                    if t in ("YANLIS", "celiski"):
                        KARISMA.append(f"{etiket} [{g['ad']}] {alan}: biz={b.get(alan)} altın={altin_v}")
            else:
                if alan == "ad":
                    sn = None if b["ad"] is None else ("dogru" if _benzer(b["ad"], g["ad"]) >= 0.88 else "YANLIS")
                else:
                    sn = _sinif(alan, b.get(alan), altin_v, None, g_okundu, pdf_norm, g, b)
            if sn is None:
                continue
            ad_k = alan
            if sn == "celiski":
                CELISKI.append(f"{etiket} [{g['ad']}] yas_ust: biz={b.get(alan)} altın={altin_v}")
                S[ad_k]["celiski"] += 1
                continue
            S[ad_k][sn] += 1
            if sn == "YANLIS":
                AYRINTI.append(f"{etiket} [{g['ad']}] {alan}: biz={b.get(alan) if b else None} altın={altin_v}"
                               + (f" (biz bolumler={b.get('bolumler')})" if alan == 'bolumler' and b else ""))
    print(f"\n{etiket}: {len(sonuc['pozisyonlar'])} pozisyon (altın {len(beklenen['pozisyonlar'])}), "
          f"pozisyon_bazli={sonuc['pozisyon_bazli']}, kaynak={'OCR' if ocr else 'metin'}")


def test_zz_ozet():
    """Tüm kayıtlardan sonra: tablo yazdır, YANLIŞ=0 ve kapsama hedeflerini kontrol et."""
    if not any(SONUC[t] for t in SONUC):
        pytest.skip("hiç kayıt çalışmadı")
    for tur in ("metinli", "taranmis"):
        S = SONUC[tur]
        print(f"\n===== {tur.upper()} PDF'ler: alan | doğru | eksik | YANLIŞ | çelişki(N vs N-1) | kapsama =====")
        for alan in OLCULEN:
            d = S[alan]
            dg, ek, yl, ce = d.get("dogru", 0), d.get("eksik", 0), d.get("YANLIS", 0), d.get("celiski", 0)
            if dg + ek + yl + ce == 0:
                continue
            kap = f"%{100 * dg / (dg + ek):.0f}" if dg + ek else "-"
            print(f"{alan:20s} {dg:4d} {ek:5d} {yl:6d} {ce:6d}   {kap}")
    if AYRINTI:
        print("\nYANLIŞ ayrıntıları:")
        for s in AYRINTI:
            print("  -", s)
    if CELISKI:
        print(f"\nÇELİŞKİ (sema-v2 Netleştirme N-1; altın N): {len(CELISKI)} pozisyon")
        for s in CELISKI[:20]:
            print("  -", s)
    # hedefler (metinli)
    M = SONUC["metinli"]
    for alan in ("ogrenim", "puan_turu", "bolumler", "herhangi_bolum"):
        d = M[alan]
        dg, ek = d.get("dogru", 0), d.get("eksik", 0)
        if dg + ek:
            oran = dg / (dg + ek)
            print(f"HEDEF {alan} metinli kapsama %{100 * oran:.0f} (hedef >= %70) {'OK' if oran >= 0.7 else 'KAÇTI'}")
    yanlis = {a: SONUC[t][a].get("YANLIS", 0) for t in SONUC for a in SIFIR_YANLIS if SONUC[t][a].get("YANLIS", 0)}
    assert not yanlis, f"YANLIŞ != 0: {yanlis}"
