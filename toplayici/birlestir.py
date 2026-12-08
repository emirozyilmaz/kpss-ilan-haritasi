"""Tüm kaynakların çıktılarını web/veri/ilanlar.json dosyasında birleştirir."""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
KAYNAKLAR = [KOK / "data" / "rg_ilanlar.json", KOK / "data" / "osym_kadrolar.json"]
HEDEF = KOK / "web" / "veri" / "ilanlar.json"


def main():
    ilanlar, gorulen = [], set()
    for k in KAYNAKLAR:
        if not k.exists():
            continue
        for i in json.loads(k.read_text(encoding="utf-8")):
            if i["id"] not in gorulen:
                gorulen.add(i["id"])
                ilanlar.append(i)
    # Elle doğrulanmış kayıtlar (ör. OCR olmadan görüntüden okunan ilan) otomatik sonucu ezer
    elle = KOK / "data" / "elle_dogrulanan.json"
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
                if "iller" in d:  # il: tek il varsa o, yoksa null
                    farkli = {x["il"] for x in d["iller"]}
                    i["il"] = next(iter(farkli)) if len(farkli) == 1 else None
    # "elendi" (eski ad) = BP profili için uygun değil; v2'de yayımlanır
    for i in ilanlar:
        if i.get("durum") == "elendi":
            i["durum"] = "uygun_degil"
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
