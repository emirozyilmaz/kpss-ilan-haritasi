"""İlan PDF'inden pozisyon başına başvuru şartları (şema v2: docs/sema-v2.md).

İlke: yanlış değer, eksik değerden çok daha kötüdür; emin değilsek null.
  * metinli PDF  -> pdfplumber extract_tables (başlıklı tablo ya da "Nitelik ve Özel Şartlar" blokları)
  * tablo yoksa  -> tek "ilan geneli" pozisyonu (ad=None), yalnız ilanın TAMAMINDA tek anlamlı okunan değerler
  * taranmış PDF -> OCR metninde "X pozisyonu için" blokları; sartlar_okundu her zaman False
Kurala/kuruma özel kod yoktur; kurallar genel kalıplara dayanır.
"""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

try:
    import pdfplumber
except ImportError:  # pragma: no cover
    pdfplumber = None

from ortak import normalize

SIRA = ["ortaogretim", "onlisans", "lisans", "yukseklisans"]


# ------------------------------------------------------------------ yardımcılar
def _bosluk(s: str | None) -> str:
    s = (s or "").replace("\r", "")
    s = re.sub(r"-\s*\n\s*", "-", s)  # satır sonu tire: "Arka-\nYüz"
    return re.sub(r"\s+", " ", s).strip()


def _tr_lower(s: str) -> str:
    return s.replace("İ", "i").replace("I", "ı").lower()


def _tr_ilk_buyuk(s: str) -> str:
    return ("İ" if s[0] == "i" else "I" if s[0] == "ı" else s[0].upper()) + s[1:]


def _baslik(s: str) -> str:
    """BÜYÜK HARFLİ ünvanı 'Büyük Harfli' biçimine çevirir (yalnız tamamı büyükse)."""
    s = _bosluk(s)
    if not s or s != s.upper() or s.upper() == s.lower():
        return s

    def f(m):
        w = _tr_lower(m.group(0))
        return w if w in {"ve", "veya", "ile"} else _tr_ilk_buyuk(w)

    return re.sub(r"[^\W\d_]+", f, s)


def _ayir(s: str, ayiracalar: str = r",|;|\s+veya\s+|\s+ya da\s+|\s+ile\s+") -> list[str]:
    """Parantez içindeki virgülleri bölmeden ayırır. 've' ile ASLA bölmez."""
    parcalar, derin, bas = [], 0, 0
    ay = re.compile(ayiracalar, re.I)
    i = 0
    while i < len(s):
        c = s[i]
        if c == "(":
            derin += 1
        elif c == ")":
            derin = max(0, derin - 1)
        elif derin == 0:
            m = ay.match(s, i)
            if m and m.end() > m.start():
                parcalar.append(s[bas:i])
                bas = i = m.end()
                continue
        i += 1
    parcalar.append(s[bas:])
    return [p.strip(" .,;:-–") for p in parcalar if p.strip(" .,;:-–")]


_MADDE_BAS = re.compile(r"\s*(?:[-•–]|\d{1,2}\s*[-.)]|[a-zçöüğş©]\s*[.)])")


def _maddeler(ham: str) -> list[str]:
    """Hücre/blok metnini madde listesine böler (madde işaretleri: -, 1-, a), •)."""
    maddeler: list[str] = []
    for satir in (ham or "").replace("\r", "").split("\n"):
        if not satir.strip():
            continue
        if not maddeler or _MADDE_BAS.match(satir):
            maddeler.append(satir.strip())
        else:
            maddeler[-1] += " " + satir.strip()
    return [_bosluk(m) for m in maddeler]


def _cumleler(metin: str) -> list[str]:
    t = _bosluk(metin)
    return [c.strip() for c in re.split(r"(?<=[.;!?])\s+(?=[^\s])", t) if c.strip()]


def _madde_bas_temizle(s: str) -> str:
    return re.sub(r"^\s*(?:[-•–]\s*|\d{1,2}\s*[-.)]\s*|[a-zçöüğş©]\s*[.)]\s*)+", "", s).strip()


# ------------------------------------------------------------------ alan çıkarıcılar (n = normalize edilmiş metin)
def ogrenim_coz(metin: str) -> list[str] | None:
    n = normalize(metin or "")
    s: set[str] = set()
    if re.search(r"ortaöğretim|\blise\b|ortaokul", n):
        s.add("ortaogretim")
    if re.search(r"ön ?lisans|önlisans", n):
        s.add("onlisans")
        n = re.sub(r"ön ?lisans|önlisans", " ", n)
    if re.search(r"yüksek ?lisans", n):
        s.add("yukseklisans")
        n = re.sub(r"yüksek ?lisans", " ", n)
    if re.search(r"lisans", n):
        s.add("lisans")
    return [x for x in SIRA if x in s] or None


def puan_turleri(metin: str) -> list[str]:
    n = normalize(metin or "")
    bulunan: list[tuple[int, str]] = []
    for m in re.finditer(r"(?<![a-zçğıöşü0-9])(?:kpss\s*\(?\s*)?p\s?(3|9\d|1\d|2\d)(?!\d)", n):
        bulunan.append((m.start(), "P" + m.group(1)))
    for m in re.finditer(r"ekpss", n):
        bulunan.append((m.start(), "EKPSS"))
    sonuc: list[str] = []
    for _, p in sorted(bulunan):
        if p not in sonuc:
            sonuc.append(p)
    return sonuc


def taban_puanlari(metin: str) -> list[int]:
    n = normalize(metin or "")
    s = set()
    for m in re.finditer(r"(?:ekpss|p\s?(?:3|9\d|1\d|2\d))(?!\d)[^.]{0,50}?(?:en az|asgari)\s*(\d{2,3})(?!\d)", n):
        s.add(int(m.group(1)))
    return sorted(x for x in s if 30 <= x <= 100)


def _yas_degerleri(metin: str) -> tuple[set[int], bool]:
    """(değerler, okunamayan yaş kısıtı var mı). 'N yaşını doldurmamış' -> N-1, 'N yaşından gün almamış' -> N-1 (sıkı okuma: dogum_alt yoksa en iyi yaklaşım; referans tarih ilanda ocak 1 olabilir; yas_ust = en büyük tamamlanmış yaş, dahil; docs/sema-v2.md)."""
    n = normalize(metin or "")
    deg: set[int] = set()
    for m in re.finditer(r"(\d{2})\s*(?:\([^)]{0,25}\)\s*)?yaşını\s+doldurmamış", n):
        deg.add(int(m.group(1)) - 1)
    for m in re.finditer(r"(\d{2})\s*(?:\([^)]{0,25}\)\s*)?yaşından\s+gün\s+almamış", n):
        deg.add(int(m.group(1)) - 1)  # sıkı okuma: yanlış 'uyar' vermemek için N-1
    for m in re.finditer(r"(\d{2})\s*(?:\([^)]{0,25}\)\s*)?yaşından\s+büyük\s+olma", n):
        deg.add(int(m.group(1)))
    for m in re.finditer(r"(\d{2})\s*(?:\([^)]{0,25}\)\s*)?yaşını\s+geçmemiş", n):
        deg.add(int(m.group(1)))
    deg = {d for d in deg if 17 <= d <= 60}
    belirsiz = False
    if not deg:
        belirsiz = bool(re.search(r"\d{2}\s*(?:\([^)]{0,25}\)\s*)?yaş(?!ını doldurmuş|ını bitirmiş|ını tamamlamış|ında)", n)) \
            or bool(re.search(r"azami yaş|yaş sınır|yaş şart", n))
    return deg, belirsiz


_GUN_ALMAMIS = r"(\d{2})\s*(?:\([^)]{0,25}\)\s*)?yaşından\s+gün\s+almamış"


def _yas_notu(metin: str, yas: int | None) -> str | None:
    """'N yaşından gün almamış' kalıbından gelen yaş için pozisyon `diger` notu (≤60 karakter)."""
    if yas is None:
        return None
    for m in re.finditer(_GUN_ALMAMIS, normalize(metin or "")):
        if int(m.group(1)) - 1 == yas:
            return "Yaş sınırı ilandaki referans tarihine göre; ilana bakın"
    return None


_AYLAR = {"ocak": 1, "şubat": 2, "subat": 2, "mart": 3, "nisan": 4, "mayıs": 5, "mayis": 5, "haziran": 6, "temmuz": 7,
          "ağustos": 8, "agustos": 8, "eylül": 9, "eylul": 9, "ekim": 10, "kasım": 11, "kasim": 11, "aralık": 12, "aralik": 12}
_AY_RE = "|".join(sorted(_AYLAR, key=len, reverse=True))
# doğum bağlamı şart: "… ve sonra(sı/ki tarihlerde) doğan/doğmuş/doğumlu" ("mezun", "doğrudan", "doğal" eşleşmez)
_DOG = r"do[gğ](?:um|an|mu[sş]|du)"
_SONRA = r"(?:ve|veya)\s+(?:daha\s+)?(?:sonra\w*)(?=[^.;:]{0,40}?" + _DOG + r")"
_DOGUM_SAYISAL = re.compile(r"(\d{1,2})\s*[./]\s*(\d{1,2})\s*[./]\s*(\d{4})\s*(?:tarih(?:i|li)?\s*)?" + _SONRA)
_DOGUM_AYLI = re.compile(r"(\d{1,2})\s*(" + _AY_RE + r")\s*(\d{4})\s*(?:tarih(?:i|li)?\s*)?" + _SONRA)
# "… tarihinden itibaren doğan" tarihi kapsar; "… tarihinden sonra doğmuş" kapsamaz (bkz. docs/sema-v2.md)
_TARIHTEN = r"\s*tarihinden\s+(itibaren|sonra)\s+" + _DOG
_DOGUM_AYLI2 = re.compile(r"(\d{1,2})\s*(" + _AY_RE + r")\s*(\d{4})" + _TARIHTEN)
_DOGUM_SAYISAL2 = re.compile(r"(\d{1,2})\s*[./]\s*(\d{1,2})\s*[./]\s*(\d{4})" + _TARIHTEN)


def _dogum_alt(metin: str) -> set[str]:
    n = normalize(metin or "")
    s = set()
    # (gün, ay, yıl, hariç?) — "tarihinden sonra doğmuş" lafzen tarihi kapsamaz: bir gün sonrası alınır (yanlış "uyar" olmasın)
    adaylar = [(m.group(1), m.group(2), m.group(3), False) for m in _DOGUM_SAYISAL.finditer(n)]
    adaylar += [(m.group(1), str(_AYLAR[m.group(2)]), m.group(3), False) for m in _DOGUM_AYLI.finditer(n)]
    adaylar += [(m.group(1), str(_AYLAR[m.group(2)]), m.group(3), m.group(4) == "sonra") for m in _DOGUM_AYLI2.finditer(n)]
    adaylar += [(m.group(1), m.group(2), m.group(3), m.group(4) == "sonra") for m in _DOGUM_SAYISAL2.finditer(n)]
    for g, a, y, haric in adaylar:
        if 1950 <= int(y) <= 2015:
            try:  # takvimde olmayan tarih (31 Şubat, OCR hatası) alınmaz
                d = dt.date(int(y), int(a), int(g))
            except ValueError:
                continue
            s.add((d + dt.timedelta(days=1) if haric else d).isoformat())
    return s


def _boy(metin: str) -> tuple[set[tuple[str, int]], bool]:
    """({('erkek',167),('kadin',160)}, okunamayan boy kısıtı var mı)."""
    n = normalize(metin or "")
    deg: set[tuple[str, int]] = set()
    for cins, anahtar in (("erkek", r"erkek\w*"), ("kadin", r"kadın\w*")):
        for m in re.finditer(anahtar + r"\s*(?:için\s+)?(?:da\s+)?en az\s+(\d)\s*[.,]\s*(\d{2})\s*(?:m\b|metre)", n):
            deg.add((cins, int(m.group(1)) * 100 + int(m.group(2))))
        for m in re.finditer(anahtar + r"\s*(?:için\s+)?en az\s+(\d{3})\s*(?:cm|santim)", n):
            deg.add((cins, int(m.group(1))))
    belirsiz = False
    if not deg:
        belirsiz = bool(re.search(r"boy[^.]{0,60}(?:metre|\bcm\b|santim)|(?:metre|\bcm\b|santim)[^.]{0,30}boy", n))
    return deg, belirsiz


def ehliyet_coz(metin: str) -> list[str] | None:
    n = normalize(metin or "")
    s = []
    for m in re.finditer(r"(?<![a-zçğıöşü0-9])\(?([a-g][12]?)\)?\s+sınıf[ıi]?\s+sürücü", n):
        x = m.group(1).upper()
        if x not in s:
            s.append(x)
    return s or None


def _cinsiyet(hucre: str | None) -> str | None:
    n = normalize(hucre or "")
    k, e = "kadın" in n, "erkek" in n
    if k and e:
        return "hepsi"
    if e:
        return "erkek"
    if k:
        return "kadin"
    return None


def _ozel_kontenjan(ad: str | None) -> str | None:
    n = normalize(ad or "")
    if "engelli" in n:
        return "engelli"
    if re.search(r"eski hükümlü|\btmy\b|terörle mücadele", n):
        return "eski hükümlü/TMY"
    if "şehit" in n:
        return "şehit yakını"
    return None


# ilan düzeyi özel kontenjan (eski hükümlü/TMY, engelli, şehit yakını/gazi)
# a) başlık/ilk paragraf ilanın tamamını bir gruba ayırıyorsa -> tüm pozisyonlara `ozel_kontenjan`
_OZEL_BASLIK = (
    ("eski hükümlü/TMY", re.compile(
        r"eski\s+hükümlü[^.]{0,220}?(?:yaralananların\s+işçi\s+olarak\s+alınmasında|işçi\s+alım|personel\s+alım|alım\s+ilan)", re.I)),
    ("engelli", re.compile(r"engelli\s+(?:işçi|personel|memur|kadro|sözleşmeli)[^.]{0,40}?(?:alım|alınacak)|engelli\s+kontenjan|\bekpss\b", re.I)),
    ("şehit yakını/gazi", re.compile(r"(?:şehit|gazi)\s+(?:yakın|eş|çocuk|ve\s+gazi)\w*[^.]{0,60}?(?:alım|alınacak|kontenjan)", re.I)),
)
# b) metinde gruba ayrılmış kontenjan/şart var ama pozisyona bağlanamıyor -> `ozel_kontenjan_ipucu`
_OZEL_IPUCU = (
    ("eski hükümlü/TMY", re.compile(
        r"eski\s+hükümlü\s+belge|hükümlü\s*/\s*tmy|terör\s+olaylarının\s+sebep\s+ve\s+tesiri\s+sonucu\s+malul\s+sayılmayacak"
        r"|eski\s+hükümlü[^.]{0,200}?yaralananların\s+işçi\s+olarak\s+alınmasında[^.]{0,200}?(?:kapsamında|alınacak)", re.I)),
    ("engelli", re.compile(
        r"(?:yüzde|%)\s*\d{2}\s*(?:ve\s+(?:üzeri|üstü)\s+)?engelli\s+(?:sağlık\s+kurulu\s+)?raporu"
        r"|engelli\s+(?:kadro|kontenjan|işçi\s+alım|personel\s+alım)\w*(?![^.]{0,40}(?:bulunmamakta|yoktur))|\(engelli\)|\bekpss\b", re.I)),
    ("şehit yakını/gazi", re.compile(
        r"şehit\s+(?:ve|veya)\s+(?:vazife|gazi)|(?:şehit|gazi)\s+(?:yakın|eş|çocuk)\w*\s+(?:kontenjan|kadro)|(?:şehit|gazi)\s+(?:yakın|eş|çocuk)\w*\s+için", re.I)),
)


def ilan_ozel_grup(metin: str) -> str | None:
    """Başlık/ilk paragraf (ilk ~800 karakter) ilanı tek bir gruba ayırıyorsa o grup, yoksa None."""
    n = normalize(_bosluk(metin or ""))[:800]
    # tablo başlığı başladıktan sonraki (satır içi) ifadeler ilanı bölmez: yalnız ondan önceki başlık/giriş bölümüne bak
    kes = re.search(r"talep\s+edilen|öğrenim|mezun|kpss\s+puan|ünvan\s|unvan\s|nitelikler", n)
    if kes:
        n = n[: kes.start()]
    bulunan = [ad for ad, d in _OZEL_BASLIK if d.search(n)]
    return bulunan[0] if len(bulunan) == 1 else None


def ozel_kontenjan_ipucu(metin: str) -> str | None:
    """Metinde gruba ayrılmış kontenjan ifadesi var mı: 'eski hükümlü/TMY', 'engelli', ... (virgülle). Standart
    cümleler ('engelli adaylar sınav salonu', 'engelli bulunmamak', 657/48) tetiklemez."""
    n = normalize(_bosluk(metin or ""))
    bulunan = [ad for ad, d in _OZEL_IPUCU if d.search(n)]
    return ", ".join(bulunan) or None


def _ozel_uygula(pozlar: list[dict], metin: str) -> str | None:
    """a) ilan tek gruba ayrılmışsa adı olmayan pozisyonlara yaz; b) hâlâ grupsuz pozisyon varsa ipucu döndür."""
    grup = ilan_ozel_grup(metin)
    if grup:
        for p in pozlar:
            if not p.get("ozel_kontenjan"):
                p["ozel_kontenjan"] = grup
        return None
    if all(p.get("ozel_kontenjan") for p in pozlar):
        return None
    return ozel_kontenjan_ipucu(metin)


# ------------------------------------------------------------------ bölüm
_ASIRI = re.compile(r"kpss|puan|başvuru|sürücü|tarih|\d{3,}")
_BAS_TEMIZ = re.compile(
    r"^(?:.{0,100}?\b(?:fakültelerin|fakültelerinin|üniversitelerin|yüksekokulların|yüksekokullarının|"
    r"yükseköğretim kurumlarının|yükseköğretim kurumlarında|kurumlarının)\s+)", re.I)


_KIRPIK = re.compile(r"\bvb\b|\bvs\b|v\.s|gibi|…|\.\.\.|\bve\s+benzeri|\bbenzeri", re.I)
_COP = re.compile(r"herhangi|mezun|eğitim\s+ver|\bolmak\b|sahip|\bkpss\b|başvur|\bkurum", re.I)
_HERHANGI_KURUM = re.compile(
    r"^(?:[a-zçğıöşüâîû\-]+\s+){0,3}(?:kurumlarının|programlarının|okullarının)\s+herhangi\s+birinden\s+mezun")
_EGITIM_VEREN = re.compile(r"^.{0,60}?eğitim\s+veren\s+(?:kurumların(?:ın)?|okulların(?:ın)?)\s+", re.I)


def bolum_coz(maddeler: list[str]) -> tuple[list[str] | None, bool | None]:
    """(bolumler, herhangi_bolum). 'mezun' geçen ilk maddeden. Emin değilse (None, None)."""
    b, h, _ = bolum_coz_tam(maddeler)
    return b, h


def bolum_coz_tam(maddeler: list[str]) -> tuple[list[str] | None, bool | None, bool]:
    """(bolumler, herhangi_bolum, liste_tam). liste_tam=False: öğe atıldı ya da liste kırpık ('vb.', 'gibi', '…')."""
    for md in maddeler:
        md = _madde_bas_temizle(md)
        n = normalize(md)
        if "mezun" not in n or "öğrenci" in n:
            continue
        if re.search(r"herhangi\s+bir\s+(?:ön\s?lisans\s+|önlisans\s+|lisans\s+|yüksek\s?lisans\s+)?(?:program|bölüm|alan|fakülte)", n) \
                or _HERHANGI_KURUM.search(n):
            return None, True, True
        m = re.search(r"\b(?:ön\s?lisans|önlisans|yüksek\s?lisans|lisans)\s+program|\bprogram(?:ı|ları|larının|lardan|ından|ın)\b", n)
        if m:
            seg = md[: m.start()].strip()
        else:
            m2 = re.search(r"kurumlarının\s+(.+?)\s+(?:alanından|mezun)", n)
            if not m2:
                return None, None, True
            seg = md[m2.start(1): m2.end(1)]
        seg = _BAS_TEMIZ.sub("", seg) if _BAS_TEMIZ.match(seg) else seg
        if not seg or len(seg) > 600 or _ASIRI.search(normalize(seg)):
            return None, None, True
        tam = not _KIRPIK.search(seg)
        ogeler = []
        for o in _ayir(seg):
            o = re.sub(r"\s+(?:ön\s?lisans|önlisans|lisans)$", "", o, flags=re.I).strip(" ,.;")
            o = re.sub(r"(Dalları)ndan$", r"\1", o)
            o = _EGITIM_VEREN.sub("", o).strip(" ,.;")  # 'Lisans düzeyinde eğitim veren kurumların kamu yönetimi' -> 'kamu yönetimi'
            if not o:
                continue
            if _KIRPIK.search(o) or _COP.search(o) or not 1 <= len(o.split()) <= 9 or len(o) > 90:
                tam = False  # cümle parçası/çöp/kırpık: listeye alma, liste eksik sayılır
                continue
            if o not in ogeler:
                ogeler.append(o)
        if ogeler:
            return ogeler, False, tam
        return None, None, True
    return None, None, True


# ------------------------------------------------------------------ genel metin bağlamı
class _Genel:
    """İlanın tümünden, yalnız TEK anlamlı okunan değerler."""

    def __init__(self, metin: str):
        self.metin = metin
        self.yas, self.yas_belirsiz = _yas_degerleri(metin)
        self.dogum = _dogum_alt(metin)
        self.boy, self.boy_belirsiz = _boy(metin)
        self.puan = puan_turleri(metin)
        self.taban = taban_puanlari(metin)
        n = normalize(metin)
        self.seviye_puan: dict[str, str] = {}
        for m in re.finditer(r"(ortaöğretim|ön ?lisans|önlisans|lisans)\s+mezun\w*\s+için[^.]{0,60}?kpss\s*\(?\s*(p\d+|ekpss)", n):
            sv = ogrenim_coz(m.group(1))
            if sv:
                self.seviye_puan.setdefault(sv[0], m.group(2).upper())

    def yas_ust(self) -> int | None:
        return next(iter(self.yas)) if len(self.yas) == 1 else None

    def dogum_alt(self) -> str | None:
        return next(iter(self.dogum)) if len(self.dogum) == 1 else None

    def puan_icin(self, ogrenim: list[str] | None) -> list[str] | None:
        if ogrenim and all(o in self.seviye_puan for o in ogrenim):
            return [self.seviye_puan[o] for o in dict.fromkeys(ogrenim)]
        if len(set(self.puan)) == 1:
            return list(self.puan)
        return None

    def taban_tek(self) -> int | None:
        return self.taban[0] if len(self.taban) == 1 else None


# ------------------------------------------------------------------ pozisyon kurma
def _poz(ad, adet, ogrenim, bolumler, herhangi, puan, taban, yas, dogum, cins, ehliyet, boy, ozel, okundu, kaynak,
         bolumler_tam=True):
    poz = {
        "ad": ad, "adet": adet, "ogrenim": ogrenim, "bolumler": bolumler, "herhangi_bolum": herhangi,
        "puan_turu": puan, "taban_puan": taban, "yas_ust": yas, "dogum_alt": dogum, "cinsiyet": cins,
        "ehliyet": ehliyet, "boy_min": boy, "ozel_kontenjan": ozel, "diger": [], "iller": None,
        "kaynak": kaynak, "sartlar_okundu": okundu,
    }
    if bolumler and bolumler_tam is False:
        poz["bolumler_tam"] = False  # arayüz: bölüm 'listede yok' ise uymaz değil bilinmiyor
    return poz


def _boy_dict(boy: set[tuple[str, int]], cins: str | None) -> dict | None:
    d = {k: v for k, v in boy}
    if not d:
        return None
    if len({k for k, _ in boy}) != len(boy):  # aynı cinsiyet için çelişen değerler
        return None
    if cins in ("erkek", "kadin"):
        d = {k: v for k, v in d.items() if k == cins}
    return d or None


def _poz_kur(ad, adet, nitelik_maddeler, ogrenim_hucre, puan_hucre, taban_hucre, cins_hucre, genel: _Genel,
             kaynak: str, okundu_izinli: bool, nitelik_var: bool, ek_nitelik: str = ""):
    nitelik = " ".join(nitelik_maddeler)
    tum = nitelik + " " + ek_nitelik
    ogrenim = ogrenim_coz(ogrenim_hucre) if ogrenim_hucre else None
    bolumler, herhangi, bol_tam = bolum_coz_tam(nitelik_maddeler)
    if ogrenim is None:
        for md in nitelik_maddeler:
            if "mezun" in normalize(md) and "öğrenci" not in normalize(md):
                ogrenim = ogrenim_coz(md)
                break
    # puan türü: önce hücre, sonra pozisyon metni, sonra ilan geneli (öğrenime göre / tek tür)
    puan = puan_turleri(puan_hucre) if puan_hucre else []
    if not puan:
        puan = puan_turleri(tum)
    puan = puan or genel.puan_icin(ogrenim)
    # taban puan
    taban = None
    if taban_hucre:
        m = re.search(r"(?<!\d)(\d{2,3})(?!\d)", taban_hucre)
        if m and 30 <= int(m.group(1)) <= 100:
            taban = int(m.group(1))
    if taban is None:
        t = set(taban_puanlari(tum))
        if len(t) == 1:
            taban = next(iter(t))
        elif not t:
            taban = genel.taban_tek()
    # kısıtlar: önce pozisyonun kendi metni, yoksa ilan geneli (tek değer)
    y, y_bel = _yas_degerleri(tum)
    yas = next(iter(y)) if len(y) == 1 else (None if y else genel.yas_ust())
    dg = _dogum_alt(tum)
    dogum = next(iter(dg)) if len(dg) == 1 else (None if dg else genel.dogum_alt())
    cins = _cinsiyet(cins_hucre) if cins_hucre else None
    b, _ = _boy(tum)
    boy = _boy_dict(b if b else genel.boy, cins)
    eh = ehliyet_coz(tum)
    eh_belirsiz = bool(eh and len(eh) > 1)  # birden çok sınıf: ayrı birimler olabilir, tek değere indirgenmez
    if eh_belirsiz:
        eh = None
    ozel = _ozel_kontenjan(ad)
    okundu = bool(okundu_izinli and nitelik_var and not eh_belirsiz)
    if okundu:
        # ilanda yaş/boy kısıtı var ama pozisyon için tek anlamlı okunamadıysa "şart yok" denemez
        if (yas is None and dogum is None) and (len(genel.yas) > 1 or genel.yas_belirsiz or y_bel):
            okundu = False
        if boy is None and (len(genel.boy) > 1 or genel.boy_belirsiz):
            okundu = False
    poz = _poz(ad, adet, ogrenim, bolumler, herhangi, puan or None, taban, yas, dogum, cins, eh, boy, ozel, okundu, kaynak, bol_tam)
    yas_not = _yas_notu(tum if y else genel.metin, yas)
    if yas_not:
        poz["diger"].append(yas_not)
    return poz


# ------------------------------------------------------------------ tablolar
def _rol(h: str) -> str | None:
    n = normalize(_bosluk(h))
    if "taban" in n:
        return "taban"
    if "puan" in n:
        return "puan"
    if re.search(r"adet|aded|kontenjan|sayı", n):
        return "adet"
    if "öğrenim" in n:
        return "ogrenim"
    if "cinsiyet" in n:
        return "cinsiyet"
    if re.search(r"nitelik|niteliğ|şart", n):
        return "nitelik"
    if re.search(r"bölüm|program", n):
        return "bolum"
    if re.search(r"pozisyon|ünvan|unvan|görev adı", n):
        return "ad"
    if re.fullmatch(r"kod|sıra no|no", n):
        return "kod"
    return None


def _baslik_satiri(satir) -> dict[int, str] | None:
    roller = {i: _rol(c or "") for i, c in enumerate(satir)}
    roller = {i: r for i, r in roller.items() if r}
    if "ad" in roller.values() and len(set(roller.values())) >= 3 and (set(roller.values()) & {"adet", "nitelik", "ogrenim", "puan", "bolum"}):
        return roller
    return None


def _int(s: str | None) -> int | None:
    m = re.search(r"\d+", s or "")
    return int(m.group(0)) if m else None


def _baslikli_tablo(tablo, roller, genel: _Genel) -> list[dict]:
    sonuc = []
    for satir in tablo:
        if not any((c or "").strip() for c in satir):
            continue
        if _baslik_satiri(satir):
            continue
        h = {r: (satir[i] if i < len(satir) else None) for i, r in roller.items()}
        ad = _bosluk(h.get("ad"))
        if not ad or re.match(r"toplam", normalize(ad)):
            continue
        kod = _bosluk(h.get("kod"))
        ad = _baslik(ad)
        if kod and re.fullmatch(r"[A-ZÇĞİÖŞÜ]{1,3}\s?\d{1,3}", kod):
            ad = f"{ad} ({kod})"
        adet = _int(_bosluk(h.get("adet"))) if h.get("adet") else None
        nit_ham = (h.get("nitelik") or "") + ("\n- " + h["bolum"] if h.get("bolum") else "")
        maddeler = _maddeler(nit_ham)
        sonuc.append(_poz_kur(ad, adet, maddeler, _bosluk(h.get("ogrenim")) or None, _bosluk(h.get("puan")) or None,
                              _bosluk(h.get("taban")) or None, _bosluk(h.get("cinsiyet")) or None, genel,
                              "tablo", True, bool(maddeler)))
    return sonuc


def _blok_tablosu(tablo, genel: _Genel) -> dict | None:
    """Başlık satırı = pozisyon adı, ikinci satır 'Nitelik ve Özel Şartlar:', 'Birimi | Kişi' sonrası birimler."""
    if len(tablo) < 3 or not tablo[1] or not re.match(r"nitelik", normalize(tablo[1][0] or "")):
        return None
    ad = _baslik(tablo[0][0] or "")
    if not ad:
        return None
    maddeler, adet, birim_basladi, adet_ok = [], 0, False, True
    for satir in tablo[2:]:
        h0 = _bosluk(satir[0] if satir else "")
        if re.match(r"birim", normalize(h0)):
            birim_basladi = True
            continue
        if birim_basladi:
            sayi = _int(satir[1]) if len(satir) > 1 else None
            if sayi is None:
                adet_ok = False
            else:
                adet += sayi
        elif h0:
            maddeler.append(h0)
    p = _poz_kur(ad, adet if (birim_basladi and adet_ok and adet > 0) else None, maddeler, None, None, None, None,
                 genel, "tablo", True, bool(maddeler))
    return p


def _tablo_pozisyonlari(pdf_yolu: Path, sayfa_idx: list[int], genel: _Genel) -> list[dict]:
    if pdfplumber is None:
        return []
    sonuc: list[dict] = []
    son_roller: dict[int, str] | None = None
    try:
        with pdfplumber.open(pdf_yolu) as pdf:
            for i in sayfa_idx:
                if i < 0 or i >= len(pdf.pages):
                    continue
                try:
                    tablolar = pdf.pages[i].extract_tables()
                except Exception:  # noqa: BLE001
                    continue
                for tb in tablolar:
                    tb = [r for r in tb if r]
                    if not tb:
                        continue
                    blok = _blok_tablosu(tb, genel)
                    if blok:
                        sonuc.append(blok)
                        continue
                    roller = _baslik_satiri(tb[0])
                    if roller:
                        son_roller = roller
                        sonuc += _baslikli_tablo(tb, roller, genel)
                    elif son_roller and len(tb[0]) > max(son_roller):  # devam eden sayfa: başlık tekrarlanmamış
                        sonuc += _baslikli_tablo(tb, son_roller, genel)
    except Exception:  # noqa: BLE001
        return []
    return sonuc


# ------------------------------------------------------------------ taranmış (OCR) bloklar
_BASLIK_RE = re.compile(r"^[ \t]*(?P<ad>[^\n]{3,70}?)\s+pozisyon(?:u|unda)?\s+i[çc]i?n?\s*[:;]?[ \t]*$", re.I | re.M)
_BLOK_SON = re.compile(r"\n\s*(?:[IVX]+\s*[-–]\s*[A-ZÇĞİÖŞÜ]|\d+\s*[-–.]\s*[A-ZÇĞİÖŞÜ]{3})")


def _ocr_bloklari(metin: str, genel: _Genel) -> list[dict]:
    basliklar = list(_BASLIK_RE.finditer(metin))
    sonuc = []
    for k, m in enumerate(basliklar):
        ad = _bosluk(m.group("ad"))
        if len(ad.split()) > 7 or re.search(r"\d", ad):
            continue
        son = basliklar[k + 1].start() if k + 1 < len(basliklar) else len(metin)
        blok = metin[m.end(): min(son, m.end() + 1800)]
        kes = _BLOK_SON.search(blok)
        if kes:
            blok = blok[: kes.start()]
        maddeler = _maddeler(blok)
        # OCR başlığı kaçırılmışsa sonraki pozisyonun maddeleri bu bloğa sızar: ikinci 'mezun' maddesinde
        # ya da madde harfi başa döndüğünde (a) kes
        kesim, mezun_say = len(maddeler), 0
        for j, md in enumerate(maddeler):
            if "mezun" in normalize(md):
                mezun_say += 1
                if mezun_say == 2:
                    kesim = j
                    break
            if j > 0 and re.match(r"\s*a\s*[.)]", md):
                kesim = j
                break
        maddeler = maddeler[:kesim]
        if not maddeler:
            continue
        # OCR gürültüsü: yalnız bu bloğun KENDİ cümlelerinden; sartlar_okundu her zaman False
        p = _poz_kur(_baslik(ad), None, maddeler, None, None, None, None, genel, "metin", False, True)
        # dipnotta aynı pozisyon için başka ehliyet sınıfı geçiyorsa (birime göre değişen şart) tek değere indirgenmez
        ad_n = normalize(ad)
        sinif = set(p["ehliyet"] or [])
        for c in _cumleler(metin):
            cn = normalize(c)
            if ad_n in cn and "sürücü belgesi" in cn:
                sinif |= set(ehliyet_coz(c) or [])
        if len(sinif) > 1:
            p["ehliyet"] = None
            p["diger"].append("Birime göre farklı ehliyet sınıfı: ilana bakın")
        sonuc.append(p)
    return sonuc


def _ocr_bolum_suz(pozlar: list[dict], metin: str) -> None:
    """OCR bölüm adı güvenlik süzgeci: sözcüklerin her biri ilanda (≥2 kez) ya da yaygın bir ek-sözcük olmalı."""
    n = normalize(metin)
    for p in pozlar:
        if not p.get("bolumler"):
            continue
        iyi = []
        for b in p["bolumler"]:
            kelimeler = re.findall(r"[a-zçğıöşüâîû]{4,}", normalize(b))
            if kelimeler and all(k in {"alanı", "dalları", "dallar", "alanı"} or len(re.findall(rf"(?<![a-zçğıöşü]){re.escape(k)}(?![a-zçğıöşü])", n)) >= 2 for k in kelimeler):
                iyi.append(b)
        if iyi and len(iyi) < len(p["bolumler"]):
            p["bolumler_tam"] = False
        p["bolumler"] = iyi or None
        if not iyi:
            p["herhangi_bolum"] = None


# ------------------------------------------------------------------ ilan düzeyi
def _kurum_turu(kurum: str) -> str:
    n = normalize(kurum or "")
    if "belediye" in n:
        return "belediye"
    if re.search(r"üniversite|rektörlüğ", n):
        return "universite"
    if re.search(r"mahkeme|adli|adalet|hâkimler|hakimler|savcılığ|ceza infaz", n):
        return "yargi"
    if re.search(r"bakanlığ", n):
        return "bakanlik"
    if re.search(r"ajans|kurulu|kurumu başkanlığı|düzenleme", n):
        return "ajans_kurul"
    return "diger"


def _kadro_turu(metin: str) -> str | None:
    n = normalize(_bosluk(metin))[:3000]
    if "daimi işçi" in n or "sürekli işçi" in n:
        return "daimi işçi"
    if "geçici işçi" in n:
        return "geçici işçi"
    if re.search(r"4\s*/\s*b|4['’]?\s*(?:üncü|uncu)?\s*maddesinin\s*\(b\)|sözleşmeli personel alım", n):
        return "4/B sözleşmeli"
    if re.search(r"memur alım|memur alınacak|ilk defa atanmak", n):
        return "657 memur"
    return None


_NEG = re.compile(r"kabul edilmeyecek|kabul edilmez|geçersiz say|dikkate alınmayacak|değerlendirmeye alınmayacak|yapılmayacak|alınmayacak")
_URL = re.compile(r"https?://[^\s)\]]+|(?<![@\w.])(?:www\.)[\w.\-]+\.[a-z]{2,}(?:/[^\s)]*)?", re.I)


def basvuru_yolu_coz(metin: str) -> list[dict] | None:
    yollar: list[dict] = []

    def ekle(tur, url=None, not_=None):
        if not any(y["tur"] == tur for y in yollar):
            d = {"tur": tur}
            if url:
                d["url"] = url
            if not_:
                d["not"] = not_
            yollar.append(d)

    cumleler = _cumleler(metin)
    tum_url = [u.rstrip(".,;") for u in _URL.findall(_bosluk(metin))]
    for c in cumleler:
        n = normalize(c)
        if _NEG.search(n) or not re.search(r"başvuru|müracaat|başvur", n):
            continue
        if re.search(r"\bform(?:u|un|a)?\b|temin|indir|ilan edilecek|duyurul|sonuç|itiraz|tebligat|belgelerin aslı", n) \
                and not re.search(r"yapılacak|yapılır|yapabilir|alınacak", n):
            continue
        kk = re.search(r"kariyerkapisi\.gov\.tr|isealim|kariyer kapısı", n)
        isk = re.search(r"iş kurumu|işkur|iskur", n)
        if kk and not isk:
            if re.search(r"yapılacak|yapılır|yapabilir|alınacak|yapılması|üzerinden|aracılığıyla|elektronik ortamda", n):
                u = next((x for x in _URL.findall(c) if "kariyerkapisi" in x.lower()), None)
                if u:
                    u = u.rstrip(".,;)")
                    u = u if u.lower().startswith("http") else "https://" + u
                ekle("kariyer_kapisi", u)
            continue
        if isk:
            u = next((x.rstrip(".,;") for x in tum_url if "iskur" in x.lower()), None)
            ekle("iskur", u)
            continue
        if re.search(r"e-?devlet", n):
            if "belge" not in n and "barkod" not in n and re.search(r"yapılacak|yapılır|yapabilir|alınacak|üzerinden", n):
                ekle("edevlet")
            continue
        em = re.search(r"[\w.\-]+@[\w.\-]+\.[a-z]{2,}", c)
        if em and re.search(r"başvuru", n) and re.search(r"mail|e-?posta|elektronik", n):
            ekle("eposta", None, em.group(0))
        if re.search(r"şahsen|elden", n):
            ekle("sahsen")
        if re.search(r"posta yolu|posta ile|postayla|taahhütlü", n):
            ekle("posta", None, "iadeli taahhütlü" if "taahhütlü" in n else None)
        u = next((x.rstrip(".,;)") for x in _URL.findall(c) if not re.search(r"kariyerkapisi|iskur|osym|ilan\.gov", x.lower())), None)
        if u and not em and re.search(r"yapılacak|yapılır|yapabilir|alınacak", n)                 and not re.search(r"duyur|ilan edil|yayım|yerleş|yedek|inceleyebil|sonuç|asil", n):
            ekle("kurum_sitesi", u if u.lower().startswith("http") else "https://" + u)
    return yollar or None


# ------------------------------------------------------------------ ilan geneli
def _ilan_geneli(metin: str, genel: _Genel, taranmis: bool) -> dict:
    """Tablo/blok yoksa: yalnız ilanın tamamında tek anlamlı okunan değerler. sartlar_okundu=False."""
    maddeler = [c for c in _cumleler(metin) if "mezun" in normalize(c) and "öğrenci" not in normalize(c)
                and re.search(r"mezun\s+olmak|mezun\s+olup", normalize(c))]
    farkli = {normalize(re.sub(r"\s+", " ", _madde_bas_temizle(c))) for c in maddeler}
    ogrenim = bolumler = herhangi = None
    bol_tam = True
    # metin katmanı çok sütunlu tablolarda karışık sırada olabilir: ilanın tamamında TEK 'mezun' geçmeli
    if len(farkli) == 1 and len(re.findall(r"mezun", normalize(metin))) == 1:
        ogrenim = ogrenim_coz(maddeler[0])
        bolumler, herhangi, bol_tam = bolum_coz_tam([maddeler[0]])
    cins = None
    boy = _boy_dict(genel.boy, None) if len(genel.boy) <= 2 and len({k for k, _ in genel.boy}) == len(genel.boy) else None
    poz = _poz(None, None, ogrenim, bolumler, herhangi, genel.puan_icin(ogrenim) if (ogrenim or len(set(genel.puan)) == 1) else None,
               genel.taban_tek(), genel.yas_ust(), genel.dogum_alt(), cins, None, boy, None, False, "metin", bol_tam)
    yas_not = _yas_notu(genel.metin, poz["yas_ust"])
    if yas_not:
        poz["diger"].append(yas_not)
    return poz


def _toplam_tutarli(pozlar: list[dict], metin: str) -> bool:
    n = normalize(_bosluk(metin))
    tops = {int(m.group(1)) for m in re.finditer(
        r"toplam\s+(\d{1,4})\s*(?:\([^)]*\)\s*)?(?:adet\s+)?(?:sözleşmeli|personel|işçi|memur|kadro|pozisyon|kişi)", n)}
    adetler = [p["adet"] for p in pozlar]
    if not tops or any(a is None for a in adetler):
        return True
    return sum(adetler) in tops


# ------------------------------------------------------------------ ana giriş
def cikar(pdf_yolu: Path, sayfa_idx: list[int], metin: str, ocr_sayfalari: dict[int, str], kurum: str) -> dict:
    metin = metin or ""
    genel = _Genel(metin)
    taranmis = bool(ocr_sayfalari) and len(ocr_sayfalari) * 2 >= max(1, len(sayfa_idx))
    pozlar: list[dict] = []
    if taranmis:
        ocr_metin = "\n".join(ocr_sayfalari[k] for k in sorted(ocr_sayfalari))
        pozlar = _ocr_bloklari(ocr_metin, genel)
        _ocr_bolum_suz(pozlar, ocr_metin)
        # OCR'da herhangi alt-pozisyon tablosu okunamaz; adet bilinmez
    else:
        pozlar = _tablo_pozisyonlari(Path(pdf_yolu), list(sayfa_idx), genel)
        if pozlar and not _toplam_tutarli(pozlar, metin):
            pozlar = []
    pozisyon_bazli = bool(pozlar)
    if not pozlar:
        pozlar = [_ilan_geneli(metin, genel, taranmis)]
    ipucu = _ozel_uygula(pozlar, metin)
    return {
        "kurum_turu": _kurum_turu(kurum),
        "kadro_turu": _kadro_turu(metin),
        "basvuru_yolu": basvuru_yolu_coz(metin),
        "pozisyon_bazli": pozisyon_bazli,
        "pozisyonlar": pozlar,
        "ozel_kontenjan_ipucu": ipucu,
    }


def cikar_metin(metin: str, kurum: str) -> dict:
    """PDF'siz giriş (ör. Kariyer Kapısı): tablo adımı yok, yalnız ilan-geneli metin mantığı.
    Sonuç biçimi `cikar` ile aynıdır; pozisyon_bazli her zaman False."""
    metin = metin or ""
    genel = _Genel(metin)
    pozlar = [_ilan_geneli(metin, genel, False)]
    ipucu = _ozel_uygula(pozlar, metin)
    return {
        "kurum_turu": _kurum_turu(kurum),
        "kadro_turu": _kadro_turu(metin),
        "basvuru_yolu": basvuru_yolu_coz(metin),
        "pozisyon_bazli": False,
        "pozisyonlar": pozlar,
        "ozel_kontenjan_ipucu": ipucu,
    }
