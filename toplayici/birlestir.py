"""Tüm kaynakların çıktılarını web/veri/ilanlar.json dosyasında birleştirir."""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
KAYNAKLAR = [KOK / "data" / "rg_ilanlar.json", KOK / "data" / "osym_kadrolar.json", KOK / "data" / "kk_ilanlar.json"]
HEDEF = KOK / "web" / "veri" / "ilanlar.json"


# ------------------------------------------------------------------ Resmî Gazete <-> Kariyer Kapısı tekilleştirme
KESIN = {"uygun", "olasi", "uygun_degil"}
ESIK = 0.5      # başlık Jaccard alt sınırı
FARK = 0.2      # en iyi ile ikinci aday arasındaki en az puan farkı
_GENEL = set("""ve ile ilan ilani ilanı alim alimi alım alımı giris giriş sinavi sınavı sinav sınav sozlesmeli sözleşmeli
personel personeli uzman uzmanı duyuru ocak şubat mart nisan mayıs haziran temmuz ağustos eylül ekim kasım aralık duyuru duyurusu adet tarihli ilk defa atanmak uzere üzere yili yılı b ünden unden den dan nden ndan""".split())
_TR = str.maketrans({"I": "ı", "İ": "i", "Â": "a", "Î": "i", "Û": "u", "â": "a", "î": "i", "û": "u"})


def _kucuk(s: str) -> str:
    return (s or "").translate(_TR).lower().replace("i̇", "i")


def _sozcukler(s: str) -> list[str]:
    return re.findall(r"[a-zçğıöşü0-9]+", _kucuk(s))


def _ayrilma(t: str) -> str:
    """Son sözcükteki ayrılma eki: başkanlığından -> başkanlığı, kurulundan -> kurulu."""
    return re.sub(r"(?:ndan|nden|dan|den|tan|ten)$", "", t) if len(t) > 6 else t


def kurum_sozcukleri(kurum: str, rg: bool = False) -> list[str]:
    s = re.sub(r"\([^)]*\)", " ", kurum or "")
    t = _sozcukler(s)
    if rg and t:
        t[-1] = _ayrilma(t[-1])
    if "belediye" in t and "ili" in t[:3]:       # "Bolu İli Mudurnu Belediye Başkanlığı" -> "mudurnu belediye başkanlığı"
        t = t[t.index("ili") + 1:]
    return t


def _dizi_icinde(a: list[str], b: list[str]) -> int | None:
    """a, b içinde ardışık alt dizi olarak geçiyorsa başlangıç indeksi."""
    if not a or len(a) > len(b):
        return None
    for i in range(len(b) - len(a) + 1):
        if b[i:i + len(a)] == a:
            return i
    return None


def kurum_eslesir(kk: dict, rg: dict) -> bool:
    a, b = kurum_sozcukleri(kk.get("kurum")), kurum_sozcukleri(rg.get("kurum"), rg=True)
    i = _dizi_icinde(a, b)
    if i is not None:
        ek = b[i + len(a):] if i == 0 else []      # RG'de KK adından sonra alt birim varsa KK birimi onu taşımalı
        ek = [x for x in ek if x not in ("ve", "ile")]
        if ek:
            birim = set(kurum_sozcukleri(kk.get("birim"))) | set(_sozcukler(kk.get("baslik")))
            return sum(x in birim for x in ek) >= max(1, len(ek) * 0.6)
        return True
    return _dizi_icinde(b, a) is not None


def baslik_sozcukleri(i: dict, rg: bool) -> set[str]:
    b = i.get("baslik") or ""
    if not rg and " - " in b:
        b = b.split(" - ", 1)[1]
    kurum = set(kurum_sozcukleri(i.get("kurum"), rg=rg)) | set(kurum_sozcukleri(i.get("birim")))
    return {t for t in _sozcukler(b) if t not in _GENEL and t not in kurum and not t.isdigit() and len(t) > 1}


def baslik_benzerlik(kk: dict, rg: dict) -> float:
    x, y = baslik_sozcukleri(kk, False), baslik_sozcukleri(rg, True)
    if not x and not y:
        return 1.0      # ikisi de yalnız genel sözcük ("sözleşmeli personel alım ilanı"): ayrımı grup boyutu yapar
    if not x or not y:
        return 0.0
    return len(x & y) / len(x | y)


def _ogrenimler(i: dict) -> set | None:
    s = set()
    for p in i.get("pozisyonlar") or []:
        s |= set(p.get("ogrenim") or [])
    return s or None


def _celiski(rg: dict, kk: dict) -> list[str]:
    nedenler = []
    if rg.get("durum") in KESIN and kk.get("durum") in KESIN and rg["durum"] != kk["durum"]:
        nedenler.append(f"durum): Resmî Gazete {rg['durum']}, Kariyer Kapısı {kk['durum']}")
    a, b = _ogrenimler(rg), _ogrenimler(kk)
    if a and b and a != b:
        nedenler.append(f"öğrenim): Resmî Gazete {', '.join(sorted(a))}, Kariyer Kapısı {', '.join(sorted(b))}")
    return nedenler


def _kayit_birlestir(rg: dict, kk: dict, log, elle: bool = False, tarih_kk: bool = False) -> dict:
    s = dict(rg)
    s["kaynaklar"] = ["Resmî Gazete", "Kariyer Kapısı"]
    s["kk_url"] = kk.get("url")
    if kk.get("son_basvuru_saat"):
        s["son_basvuru_saat"] = kk["son_basvuru_saat"]
    if tarih_kk:      # RG'de son başvuru tarihi okunamamıştı: Kariyer Kapısı'ndan alınır
        s["son_basvuru"] = kk.get("son_basvuru")
        s["nedenler"] = list(s.get("nedenler") or []) + ["Son başvuru tarihi Kariyer Kapısı'ndan alındı"]
    yollar = [dict(y) for y in (s.get("basvuru_yolu") or [])]
    ekle = [{"tur": "kariyer_kapisi", "url": kk.get("url"), "not": "Kariyer Kapısı ilan sayfası"}]
    ekle += [dict(y) for y in (kk.get("basvuru_yolu") or [])]
    for y in ekle:
        if not any(m.get("tur") == y.get("tur") and m.get("url") == y.get("url") for m in yollar):
            yollar.append(y)
    s["basvuru_yolu"] = yollar or None
    s["uyarilar"] = list(s.get("uyarilar") or [])
    for n in _celiski(rg, kk):
        alan, _, ayrinti = n.partition("): ")
        if elle and alan == "durum":      # insan doğruladı: RG esas, kullanıcıya uyarı gösterilmez
            log(f"ÇELİŞKİ (elle doğrulanmış, RG esas): {rg['id']} ↔ {kk['id']} ({rg.get('kurum')}): {alan} — {ayrinti}")
            continue
        u = f"Kaynaklar çelişiyor ({alan.replace('durum', 'durum').strip()}): {ayrinti} — ilana bakın"
        u = u.replace("Kaynaklar çelişiyor (durum", "Kaynaklar çelişiyor (durum").replace("(öğrenim", "(öğrenim")
        s["uyarilar"].append(u)
        log(f"ÇELİŞKİ: {rg['id']} ↔ {kk['id']} ({rg.get('kurum')}): {alan} — {ayrinti}")
    if not s["uyarilar"]:
        del s["uyarilar"]
    return s


def _gun(t):
    try:
        return dt.date.fromisoformat(t)
    except (TypeError, ValueError):
        return None


def _pencere(k: dict, r: dict) -> bool:
    """Tarihsiz RG kaydı ile KK kaydı için zaman penceresi: yayın farkı ≤ 10 gün (KK yayını yoksa RG yayını ≤ KK son başvuru)."""
    ry, ky, ks = _gun(r.get("yayin_tarihi")), _gun(k.get("yayin_tarihi")), _gun(k.get("son_basvuru"))
    if ry and ky:
        return abs((ry - ky).days) <= 10
    return bool(ry and ks and ry <= ks)


def _tarihsiz_puan(k: dict, r: dict) -> float:
    """RG başlığında ayırt edici sözcük yoksa (genel sözcükler) 1.0; ikisi de bilgi taşıyorsa Jaccard."""
    y = baslik_sozcukleri(r, True)
    if not y:
        return 1.0
    x = baslik_sozcukleri(k, False)
    return len(x & y) / len(x | y) if x else 0.0


def kk_birlestir(rg_liste: list[dict], kk_liste: list[dict], log=print, elle_idler=()) -> tuple[list[dict], list[tuple[str, str]]]:
    """RG kayıtları esas; KK kayıtları eşleşirse RG kaydına eklenir, eşleşmezse tek başına yayımlanır.
    Döner: (liste, eşleşen (rg_id, kk_id) çiftleri). Belirsizse birleştirilmez, günlüğe yazılır."""
    adaylar: dict[str, list[dict]] = {}
    for k in kk_liste:
        adaylar[k["id"]] = [r for r in rg_liste if k.get("son_basvuru") and r.get("son_basvuru") == k["son_basvuru"]
                            and kurum_eslesir(k, r)]
    puan = {(k["id"], r["id"]): baslik_benzerlik(k, r) for k in kk_liste for r in adaylar[k["id"]]}
    eslesen: dict[str, str] = {}      # kk_id -> rg_id
    kk_by = {k["id"]: k for k in kk_liste}
    for k in kk_liste:
        ad = adaylar[k["id"]]
        if not ad:
            continue
        sirali = sorted(ad, key=lambda r: -puan[(k["id"], r["id"])])
        en = sirali[0]
        p1 = puan[(k["id"], en["id"])]
        p2 = puan[(k["id"], sirali[1]["id"])] if len(sirali) > 1 else -1.0
        # karşı yönden de tek açık en iyi olmalı (aynı RG'ye iki KK yakın puanlı ise belirsiz)
        rakip = sorted((puan[(k2["id"], en["id"])] for k2 in kk_liste if (k2["id"], en["id"]) in puan and k2["id"] != k["id"]),
                       reverse=True)
        r2 = rakip[0] if rakip else -1.0
        if p1 >= ESIK and p1 - p2 >= FARK and p1 - r2 >= FARK:
            eslesen[k["id"]] = en["id"]
        else:
            log(f"BELİRSİZ EŞLEŞME: KK {k['id']} '{k.get('baslik')}' ({k.get('son_basvuru')}) — "
                f"aday RG: {[(r['id'], round(puan[(k['id'], r['id'])], 2)) for r in sirali]}; ayrı bırakıldı")
    rg_kullanilan = list(eslesen.values())
    if len(set(rg_kullanilan)) != len(rg_kullanilan):      # güvenlik: bir RG'ye iki KK -> hiçbiri birleşmesin
        for rid in {x for x in rg_kullanilan if rg_kullanilan.count(x) > 1}:
            for kid in [kk_ for kk_, r_ in eslesen.items() if r_ == rid]:
                log(f"BELİRSİZ EŞLEŞME: {rid} birden çok KK kaydına eşleşti; {kid} ayrı bırakıldı")
                del eslesen[kid]
    # Ek yol: RG'de son başvuru tarihi yok -> kurum + yayın tarihi penceresi + başlık benzerliği (tek açık aday)
    tarihle: set[str] = set()      # son_basvuru KK'dan alınacak RG id'leri
    kullanilan_rg = set(eslesen.values())
    ser_kk = [k for k in kk_liste if k["id"] not in eslesen and k.get("son_basvuru")]
    ser_rg = [r for r in rg_liste if r["id"] not in kullanilan_rg and not r.get("son_basvuru")]
    p2_puan = {}
    for k in ser_kk:
        for r in ser_rg:
            if kurum_eslesir(k, r) and _pencere(k, r):
                p2_puan[(k["id"], r["id"])] = _tarihsiz_puan(k, r)
    yeni: dict[str, str] = {}
    for k in ser_kk:
        ad = sorted(((p, r) for r in ser_rg for p in [p2_puan.get((k["id"], r["id"]))] if p is not None), key=lambda x: -x[0])
        if not ad:
            continue
        p1, en = ad[0]
        pb = ad[1][0] if len(ad) > 1 else -1.0
        rakip = sorted((p2_puan[(k2["id"], en["id"])] for k2 in ser_kk if k2["id"] != k["id"] and (k2["id"], en["id"]) in p2_puan),
                       reverse=True)
        r2 = rakip[0] if rakip else -1.0
        if p1 >= ESIK and p1 - pb >= FARK and p1 - r2 >= FARK:
            yeni[k["id"]] = en["id"]
        else:
            log(f"BELİRSİZ EŞLEŞME (tarihsiz RG): KK {k['id']} '{k.get('baslik')}' — aday RG: "
                f"{[(r['id'], round(p, 2)) for p, r in ad]}; ayrı bırakıldı")
    sayac = {}
    for rid in yeni.values():
        sayac[rid] = sayac.get(rid, 0) + 1
    for kid, rid in yeni.items():
        if sayac[rid] > 1:
            log(f"BELİRSİZ EŞLEŞME (tarihsiz RG): {rid} birden çok KK kaydına eşleşti; {kid} ayrı bırakıldı")
        else:
            eslesen[kid] = rid
            tarihle.add(rid)
    # Eşleşmeyenler arasında aynı kurum + benzer (bilgi taşıyan) başlık + farklı tarih
    bos_kk = [k for k in kk_liste if k["id"] not in eslesen]
    bos_rg = [r for r in rg_liste if r["id"] not in eslesen.values()]
    for k in bos_kk:
        for r in bos_rg:
            if k.get("son_basvuru") != r.get("son_basvuru") and kurum_eslesir(k, r):
                x, y = baslik_sozcukleri(k, False), baslik_sozcukleri(r, True)
                if x and y and len(x & y) / len(x | y) >= ESIK:
                    log(f"TARİH ÇELİŞKİSİ: RG {r['id']} ({r.get('son_basvuru')}) ↔ KK {k['id']} ({k.get('son_basvuru')}) "
                        f"— {k.get('kurum')}: ayrı bırakıldı")
    kk_idler = {r: k for k, r in eslesen.items()}
    cikti, ciftler = [], []
    for r in rg_liste:
        if r["id"] in kk_idler:
            k = kk_by[kk_idler[r["id"]]]
            cikti.append(_kayit_birlestir(r, k, log, elle=r['id'] in elle_idler, tarih_kk=r['id'] in tarihle))
            ciftler.append((r["id"], k["id"]))
        else:
            cikti.append(r)
    for k in kk_liste:
        if k["id"] not in eslesen:
            k = dict(k)
            k["kaynaklar"] = ["Kariyer Kapısı"]
            cikti.append(k)
    return cikti, ciftler


def pozisyon_illeri_birlestir(ilan: dict) -> bool:
    """Pozisyon bazlı ilanda ilan `iller`'i = pozisyonlar[].iller birleşimi (docs/sema-v2.md, "İlan iller").

    - Yalnız `pozisyon_bazli is True` ve en az bir pozisyonda `iller` listesi doluysa uygulanır; aksi halde kayda dokunulmaz.
    - İl adı birebir (büyük/küçük harf dönüşümü yok) tekilleştirilir, ilk görülme sırası korunur; `merkez` herhangi birinde
      varsa korunur.
    - `adet` = o ile katkı veren pozisyon adetlerinin toplamı; herhangi biri sayı değilse `None` (bilinmeyen 1 sayılmaz).
    - `pozisyon` = o ile tek pozisyon katkı veriyorsa onun adı, yoksa `None`; `uygun_pozisyon` yazılmaz (il düzeyinde
      pozisyona özgü uygunluk bilinmez). `kaynak` = katkı veren pozisyonların ortak kaynağı, değilse `None`.
    - Bazı pozisyonlarda `iller` yoksa (onlar için ilanın `iller`'i geçerli) mevcut ilan illeri düşürülmez, birleşime
      eklenir; bu durumda tüm kalemlerde `adet`/`pozisyon`/`kaynak` `None` olur (il başına toplam bilinmiyor).
    Aynı kayda ikinci kez uygulamak sonucu değiştirmez.
    Döner: kayıt değişti mi."""
    if ilan.get("pozisyon_bazli") is not True:
        return False
    pozlar = [p for p in (ilan.get("pozisyonlar") or []) if isinstance(p, dict)]
    dolu = [p for p in pozlar if isinstance(p.get("iller"), list) and p["iller"]]
    if not dolu:
        return False
    eksik_var = len(dolu) < len(pozlar)
    sira: list[str] = []
    kalem: dict[str, dict] = {}
    for p in dolu:
        for x in p["iller"]:
            il = x.get("il") if isinstance(x, dict) else None
            if not il:
                continue
            if il not in kalem:
                sira.append(il)
                kalem[il] = {"adetler": [], "pozisyonlar": [], "kaynaklar": set(), "merkez": False}
            k = kalem[il]
            k["adetler"].append(x.get("adet"))
            if p.get("ad") not in k["pozisyonlar"]:
                k["pozisyonlar"].append(p.get("ad"))
            k["kaynaklar"].add(p.get("kaynak"))
            k["merkez"] = k["merkez"] or bool(x.get("merkez"))
    if eksik_var:      # ili yazılmayan pozisyonlar için ilanın mevcut illeri geçerli: düşürme
        for x in ilan.get("iller") or []:
            il = x.get("il") if isinstance(x, dict) else None
            if not il:
                continue
            if il not in kalem:
                sira.append(il)
                kalem[il] = {"adetler": [], "pozisyonlar": [], "kaynaklar": set(), "merkez": False}
            kalem[il]["merkez"] = kalem[il]["merkez"] or bool(x.get("merkez"))
    yeni = []
    for il in sira:
        k = kalem[il]
        if eksik_var:      # hangi pozisyonun hangi ilde kaç kadrosu olduğu tam bilinmiyor: adet/pozisyon/kaynak yazılmaz
            e = {"il": il, "adet": None, "pozisyon": None, "kaynak": None}
        else:
            adet = (sum(k["adetler"]) if all(isinstance(a, int) and not isinstance(a, bool) and a > 0 for a in k["adetler"])
                    else None)
            e = {"il": il, "adet": adet,
                 "pozisyon": k["pozisyonlar"][0] if len(k["pozisyonlar"]) == 1 else None,
                 "kaynak": next(iter(k["kaynaklar"])) if len(k["kaynaklar"]) == 1 else None}
        if k["merkez"]:
            e["merkez"] = True
        yeni.append(e)
    if not yeni or yeni == ilan.get("iller"):
        return False
    ilan["iller"] = yeni
    ilan["il"] = yeni[0]["il"] if len(yeni) == 1 else None
    return True


def main():
    ilanlar, gorulen, kk = [], set(), []
    for k in KAYNAKLAR:
        if not k.exists():
            continue
        try:
            veri = json.loads(k.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:  # bozuk/yarım KK dosyası RG yayınını engellemez
            print(f"UYARI: {k.name} okunamadı, atlandı: {e}")
            continue
        for i in veri:
            if i["id"] not in gorulen:
                gorulen.add(i["id"])
                (kk if k.name == "kk_ilanlar.json" else ilanlar).append(i)
    # Elle doğrulanmış kayıtlar (ör. OCR olmadan görüntüden okunan ilan) otomatik sonucu ezer
    elle = KOK / "data" / "elle_dogrulanan.json"
    duzeltmeler = []
    elle_ids: set[str] = set()      # elle düzeltme uygulanmış RG kayıtları
    if elle.exists():
        duzeltmeler = json.loads(elle.read_text(encoding="utf-8"))
        for d in duzeltmeler:  # eşleşmeyen düzeltme sessizce atlanmasın (sayfa aralığı kayarsa)
            if not any(i.get("url") == d.get("url") and (d.get("sayfa") is None or i.get("sayfa") == d["sayfa"])
                       for i in ilanlar):
                print(f"UYARI: elle düzeltme hiçbir kayda eşleşmedi: {d.get('url')} sayfa={d.get('sayfa')}")
        for i in ilanlar:
            for d in duzeltmeler:
                # url + sayfa ile eşle: birleşik PDF'in yalnız ilgili parçası düzeltilir
                # (düzeltmede sayfa yoksa PDF'in tüm kayıtları; kayıtta sayfa yoksa tek ilanlı PDF)
                if i.get("url") != d.get("url"):
                    continue
                if d.get("sayfa") is not None and i.get("sayfa") != d["sayfa"]:
                    continue
                i.update({k: v for k, v in d.items() if not k.startswith("_")})
                elle_ids.add(i["id"])
                if "iller" in d:  # il: tek il varsa o, yoksa null
                    farkli = {x["il"] for x in d["iller"]}
                    i["il"] = next(iter(farkli)) if len(farkli) == 1 else None
    # elle düzeltmeler uygulandıktan sonra (RG kaydı esas) KK ile tekilleştir
    for i in kk:
        for d in (duzeltmeler if elle.exists() else []):
            if i.get("url") == d.get("url") and (d.get("sayfa") is None or i.get("sayfa") == d["sayfa"]):
                i.update({k: v for k, v in d.items() if not k.startswith("_")})
    # "elendi" (eski ad) = BP profili için uygun değil; v2'de yayımlanır (çelişki denetiminden ÖNCE)
    for i in ilanlar + kk:
        if i.get("durum") == "elendi":
            i["durum"] = "uygun_degil"
    elle_idler = set(elle_ids)
    ilanlar, ciftler = kk_birlestir(ilanlar, kk, elle_idler=elle_idler)
    for r, k in ciftler:
        print(f"BİRLEŞTİ: {r} ↔ {k}")
    print(f"KK: {len(kk)} kayıt, {len(ciftler)} birleşti, {len(kk) - len(ciftler)} yalnız-KK")
    # Pozisyon bazlı ilanda ilan iller'i = pozisyon illerinin birleşimi (elle düzeltme ve KK birleşiminden SONRA)
    for i in ilanlar:
        once = len(i.get("iller") or [])
        if pozisyon_illeri_birlestir(i):
            print(f"İLLER (pozisyon birleşimi): {i['id']} {once} -> {len(i['iller'])} il")
    # Son başvuru tarihi okunamayan ilan 30 günden eskiyse büyük olasılıkla kapanmıştır: açık gibi gösterme
    bugun = dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).date()
    sinir = (bugun - dt.timedelta(days=30)).isoformat()
    eski = [i for i in ilanlar if not i.get("son_basvuru") and (i.get("yayin_tarihi") or "9999") < sinir]
    for i in eski:
        print(f"Tarihsiz ve 30 günden eski, yayımlanmıyor: {i['kurum']} ({i.get('yayin_tarihi')})")
    ilanlar = [i for i in ilanlar if i not in eski]
    sira = {"uygun": 0, "olasi": 1, "incelenmeli": 2, "uygun_degil": 3}
    ilanlar.sort(key=lambda i: (sira.get(i["durum"], 9), i.get("son_basvuru") or "9999"))
    simdi = dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).isoformat(timespec="minutes")
    HEDEF.write_text(json.dumps({"guncelleme": simdi, "surum": 2, "ilanlar": ilanlar}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(ilanlar)} kayıt -> {HEDEF}")


if __name__ == "__main__":
    main()
