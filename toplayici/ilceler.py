"""geoBoundaries TUR ADM2 (OSM, ODbL 1.0) ilçe sınırlarını il başına web/veri/ilceler/<slug>.json olarak böler.

Kaynakta il alanı yok ve ilçe adları iller arasında tekrar eder (Kale, Yenipazar...): her ilçe, sınır
iç noktalarının çoğunluğunun düştüğü il çokgenine atanır. İl sınırları da aynı kaynaktan (geoBoundaries ADM1,
aynı OSM anlık görüntüsü) alınır, kenarlar örtüşsün. Tek seferlik/elle çalıştırılır:
  python -I -X utf8 toplayici/ilceler.py <TUR-ADM2_simplified.geojson> <TUR-ADM1_simplified.geojson>
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
HEDEF = KOK / "web" / "veri" / "ilceler"
_TR = str.maketrans({"ı": "i", "İ": "i", "ğ": "g", "Ğ": "g", "ü": "u", "Ü": "u", "ş": "s", "Ş": "s",
                     "ö": "o", "Ö": "o", "ç": "c", "Ç": "c", "â": "a", "Â": "a", "î": "i", "û": "u"})


def slug(ad: str) -> str:
    return ad.translate(_TR).lower().replace(" ", "-")


def _halkalar(geom):
    if geom["type"] == "Polygon":
        return [geom["coordinates"]]
    return geom["coordinates"]  # MultiPolygon


def _icinde(x, y, halka) -> bool:
    ic = False
    j = len(halka) - 1
    for i in range(len(halka)):
        xi, yi = halka[i][:2]
        xj, yj = halka[j][:2]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            ic = not ic
        j = i
    return ic


def _poligonda(x, y, geom) -> bool:
    for poli in _halkalar(geom):
        if _icinde(x, y, poli[0]) and not any(_icinde(x, y, delik) for delik in poli[1:]):
            return True
    return False


def il_ad(ozellik: dict) -> str:
    """geoBoundaries il adını projedeki ada (tr-iller.json / ortak.ILLER) çevirir."""
    sys.path.insert(0, str(KOK / "toplayici"))
    from ortak import ILLER, _VARYANT, normalize
    n = normalize(ozellik["shapeName"])
    return _VARYANT.get(n) or next(x for x in ILLER if normalize(x) == n)


def main(kaynak: str, il_kaynak: str) -> None:
    iller = json.loads(Path(il_kaynak).read_text(encoding="utf-8"))["features"]
    for il in iller:
        il["properties"]["_ad"] = il_ad(il["properties"])
    ilceler = json.loads(Path(kaynak).read_text(encoding="utf-8"))["features"]
    gruplar: dict[str, list] = collections.defaultdict(list)
    sorunlu = []
    for f in ilceler:
        # Köşe örneklemi (en çok 40), merkeze doğru 3/4 çekilmiş: sınır köşeleri komşu ile düşmesin
        dis = _halkalar(f["geometry"])[0][0]
        cx = sum(p[0] for p in dis) / len(dis)
        cy = sum(p[1] for p in dis) / len(dis)
        adim = max(1, len(dis) // 40)
        noktalar = [((p[0] + cx * 3) / 4, (p[1] + cy * 3) / 4) for p in dis[::adim]] + [(cx, cy)]
        oy = collections.Counter()
        for x, y in noktalar:
            for il in iller:
                if _poligonda(x, y, il["geometry"]):
                    oy[il["properties"]["_ad"]] += 1
                    break
        if not oy:
            sorunlu.append(f["properties"]["shapeName"])
            continue
        (kazanan, n), = oy.most_common(1)
        if n < 0.6 * sum(oy.values()):
            sorunlu.append(f"{f['properties']['shapeName']} {dict(oy)}")
        gruplar[kazanan].append({"type": "Feature",
                                 "properties": {"il": kazanan, "ilce": f["properties"]["shapeName"]},
                                 "geometry": f["geometry"]})
    HEDEF.mkdir(parents=True, exist_ok=True)
    for il, fs in gruplar.items():
        (HEDEF / f"{slug(il)}.json").write_text(
            json.dumps({"type": "FeatureCollection", "kaynak": "geoBoundaries TUR ADM2 2021 (OpenStreetMap, ODbL 1.0)",
                        "features": fs}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{sum(len(v) for v in gruplar.values())} ilçe, {len(gruplar)} il dosyası -> {HEDEF}")
    print("Belirsiz/atanamayan:", len(sorunlu), sorunlu[:20])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
