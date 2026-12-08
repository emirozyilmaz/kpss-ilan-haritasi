"""data/rg_ilanlar.onceki.json ile data/rg_ilanlar.json arasındaki farkları listeler.

Kayıtlar url ile eşlenir (bölünen PDF'ler birden çok yeni kayda karşılık gelir).
Kullanım: python -I -X utf8 tests/regresyon_karsilastir.py"""
import json
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
eski = json.loads((KOK / "data" / "rg_ilanlar.onceki.json").read_text(encoding="utf-8"))
yeni = json.loads((KOK / "data" / "rg_ilanlar.json").read_text(encoding="utf-8"))
y_url: dict[str, list] = {}
for k in yeni:
    y_url.setdefault(k["url"], []).append(k)
sorun = 0
for e in eski:
    ad = e["url"].rsplit("/", 1)[-1]
    kars = y_url.pop(e["url"], [])
    if not kars:
        print(f"KAYIP   {ad}: eski {e['durum']} {e['son_basvuru']} -> yeni kayıt yok"); sorun += 1
    elif len(kars) == 1 and "sayfa" not in kars[0]:
        k = kars[0]
        if (k["durum"], k["son_basvuru"]) != (e["durum"], e["son_basvuru"]):
            print(f"DEGISTI {ad}: {e['durum']} {e['son_basvuru']} -> {k['durum']} {k['son_basvuru']}"); sorun += 1
        else:
            print(f"AYNI    {ad}: {k['durum']} {k['son_basvuru']} il_durumu={k['il_durumu']}")
    else:
        print(f"BOLUNDU {ad}: eski {e['durum']} {e['son_basvuru']} -> {len(kars)} parça")
        for k in kars:
            print(f"          sayfa {k['sayfa']} {k['durum']} {k['son_basvuru']} il_durumu={k['il_durumu']} | {k['baslik'][:50]}")
for url, ks in y_url.items():
    print(f"YENI    {url.rsplit('/', 1)[-1]}: " + ", ".join(f"{k['durum']} {k['son_basvuru']}" for k in ks))
print(f"toplam eski {len(eski)} yeni {len(yeni)}; beklenmeyen fark/kayıp: {sorun}")
