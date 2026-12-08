"""Resmî Gazete "Çeşitli İlanlar" bölümünden kamu personel alım ilanlarını toplar.

Her gün için https://www.resmigazete.gov.tr/ilanlar/eskiilanlar/YYYY/MM/YYYYMMDD-4.htm
sayfası okunur, oradaki her ilan PDF'i indirilir (önbelleğe alınır), metni çıkarılır ve
önlisans / Bilgisayar Programcılığı uygunluğuna göre sınıflandırılır.

Kullanım:  python toplayici/resmigazete.py --gun 30
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import json
import re
import sys
import time
from pathlib import Path

import pdfplumber
import requests

KOK = Path(__file__).resolve().parent.parent
HAM = KOK / "data" / "raw" / "rg"
CIKTI = KOK / "data" / "rg_ilanlar.json"
TABAN = "https://www.resmigazete.gov.tr/ilanlar/eskiilanlar"
BEKLE = 1.5  # istekler arası saniye; siteyi yormamak için

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ortak import il_bul, il_bul_metin, ilce_bul, normalize  # noqa: E402
import tablo  # noqa: E402
import sartlar  # noqa: E402

oturum = requests.Session()
oturum.headers["User-Agent"] = "kpss-ilan-takip/0.1 (kisisel kullanim)"


def getir(url: str, hedef: Path) -> Path | None:
    """URL'yi önbelleğe indirir. Önbellekte varsa tekrar istemez."""
    if hedef.exists() and hedef.stat().st_size > 0:
        return hedef
    time.sleep(BEKLE)
    try:
        r = oturum.get(url, timeout=60)
    except requests.RequestException as e:
        print(f"  ! ağ hatası: {url}: {e}", file=sys.stderr)
        return None
    if r.status_code != 200:
        return None
    # 200 dönen HTML hata sayfası önbelleğe PDF diye yazılmasın
    if hedef.suffix == ".pdf" and not r.content.startswith(b"%PDF"):
        print(f"  ! PDF değil: {url}", file=sys.stderr)
        return None
    hedef.parent.mkdir(parents=True, exist_ok=True)
    hedef.write_bytes(r.content)
    return hedef


def gun_indeksi(gun: dt.date) -> list[dict]:
    ad = gun.strftime("%Y%m%d")
    url = f"{TABAN}/{gun:%Y/%m}/{ad}-4.htm"
    onbellek = HAM / ad / "indeks.htm"
    # Saatlik çalıştırma: bugünün ve dünün indeksi her seferinde yeniden çekilir (sonradan eklenen ilan kaçmasın)
    if gun >= dt.date.today() - dt.timedelta(days=1) and onbellek.exists():
        onbellek.unlink()
    yol = getir(url, onbellek)
    if not yol:
        return []
    h = yol.read_bytes().decode("cp1254", errors="replace")
    sonuc = []
    for href, metin in re.findall(r'href="([^"]+\.pdf)"[^>]*>(.*?)</a>', h, re.S | re.I):
        kurum = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", metin))).strip(" :")
        sonuc.append({"kurum": kurum, "pdf": f"{TABAN}/{gun:%Y/%m}/{href}", "dosya": href, "tarih": gun.isoformat()})
    return sonuc


GORUNTU_ORANI: dict[str, float] = {}  # dosya -> OCR sonrası hâlâ okunamayan sayfa oranı
OCR_KULLANILDI: set[str] = set()
OCR_SAYFALARI: dict[str, set[int]] = {}  # dosya -> OCR ile okunmuş (metinsiz) sayfa numaraları (0 tabanlı)
OCR_MAKS_SAYFA = 40
OCR_IPUCU = re.compile(r"al[ıi]m|personel|s[ıi]nav|istihdam|kpss|memur|i[şs]çi|tekniker|s[öo]zle[şs]meli", re.I)


def _ocr(sayfa) -> str:
    from ocr import sayfa_oku  # Tesseract yoksa ImportError/RuntimeError
    return sayfa_oku(sayfa)


def pdf_metni(yol: Path) -> str:
    return "\n".join(pdf_sayfalari(yol))


def pdf_sayfalari(yol: Path) -> list[str]:
    """PDF sayfa metinlerini çıkarır; metni olmayan (taranmış) sayfaları Tesseract ile okur.

    OCR sonucu yol.ocr.txt dosyasına önbelleğe alınır. Önce ilk görüntü sayfası okunur;
    personel ilanı ipucu yoksa (imar planı, ihale vb.) kalan sayfalar okunmaz."""
    onbellek = yol.with_suffix(".ocr.txt")
    try:
        with pdfplumber.open(yol) as p:
            sayfalar = [(pg.extract_text() or "") for pg in p.pages]
            bos = [i for i, s in enumerate(sayfalar) if len(re.sub(r"\s", "", s)) < 150]
            OCR_SAYFALARI[str(yol)] = set(bos)
            if bos and onbellek.exists():
                ocr_metin = json.loads(onbellek.read_text(encoding="utf-8"))
                for k, v in ocr_metin.items():
                    sayfalar[int(k)] = v
                OCR_KULLANILDI.add(str(yol))
            elif bos:
                ocr_metin = {}
                try:
                    ilk = bos[0]
                    ocr_metin[ilk] = _ocr(p.pages[ilk])
                    ipucu = OCR_IPUCU.search(ocr_metin[ilk]) or OCR_IPUCU.search("\n".join(sayfalar))
                    if ipucu and not AKADEMIK.search(ocr_metin[ilk][:600]):
                        for i in bos[1:OCR_MAKS_SAYFA]:
                            ocr_metin[i] = _ocr(p.pages[i])
                    onbellek.write_text(json.dumps(ocr_metin, ensure_ascii=False), encoding="utf-8")
                    for k, v in ocr_metin.items():
                        sayfalar[int(k)] = v
                    OCR_KULLANILDI.add(str(yol))
                except (ImportError, RuntimeError, OSError) as e:
                    print(f"  ! OCR yapılamadı ({yol.name}): {e}", file=sys.stderr)
    except Exception as e:
        print(f"  ! PDF okunamadı: {yol.name}: {e}", file=sys.stderr)
        GORUNTU_ORANI[str(yol)] = 1.0
        return []
    hala_bos = sum(1 for s in sayfalar if len(re.sub(r"\s", "", s)) < 150)
    GORUNTU_ORANI[str(yol)] = hala_bos / max(1, len(sayfalar))
    return sayfalar


PERSONEL = re.compile(
    r"personel\s+al[ıi]m|memur\s+al[ıi]m|i[şs]çi\s+al[ıi]m|s[öo]zle[şs]meli\s+personel|"
    r"ilk\s+defa\s+atan|kpss|istihdam\s+edilmek|al[ıi]m\s+ilan[ıi]|s[ıi]nav[ıi]\s+ilan[ıi]|tekniker|memur\s+temin",
    re.I,
)
ONLISANS = re.compile(r"[öo]n\s*lisans", re.I)
BILGISAYAR = re.compile(r"bilgisayar\s+programc[ıi]l[ıi][ğg][ıi]|bilgisayar\s+teknolojisi|bilgisayar\s+programc", re.I)
HERHANGI_ONLISANS = re.compile(r"herhangi\s+bir\s+[öo]n\s*lisans|[öo]n\s*lisans\s+programlar[ıi]n[ıi]n\s+herhangi", re.I)
IPTAL = re.compile(r"[İI]PTAL", re.I)
AYLAR = {"ocak": 1, "şubat": 2, "mart": 3, "nisan": 4, "mayıs": 5, "haziran": 6, "temmuz": 7,
         "ağustos": 8, "eylül": 9, "ekim": 10, "kasım": 11, "aralık": 12}
TARIH = re.compile(r"(\d{1,2})\s*(?:[./]\s*(\d{1,2})\s*[./]|\s+(" + "|".join(AYLAR) + r")\s+)\s*(20\d\d)", re.I)
BASVURU_BAGLAM = re.compile(r"ba[şs]vuru|m[üu]racaat", re.I)
ORTA_VEYA_ONLISANS = re.compile(r"(?:orta[öo]ğretim|lise)[^.\n]{0,40}(?:veya|ya\s+da|ve\s*/\s*veya)\s+[öo]n\s*lisans\s+mezun", re.I)
_TARIH_SADE = r"\d{1,2}\s*[./]\s*\d{1,2}\s*[./]\s*20\d\d|\d{1,2}\s+(?:" + "|".join(AYLAR) + r")\s+20\d\d"


def onlisans_kadro(metin: str) -> bool:
    """'önlisans' geçiyor ama yasak cümlesinde değil ('... önlisans ... mezunu olmamak')."""
    for m in ONLISANS.finditer(metin):
        if not re.search(r"olmamak|kay[ıi]tl[ıi]\s+[öo]ğrenci", metin[m.end() : m.end() + 120], re.I):
            return True
    return False


def herhangi_onlisans(metin: str) -> bool:
    """'herhangi bir önlisans' -> evet. '... ön lisans programlarının herhangi birinden' ancak
    önünde belirli bölüm adları (virgüllü liste, 'veya') yoksa evet sayılır."""
    for m in HERHANGI_ONLISANS.finditer(metin):
        # '... herhangi bir önlisans veya lisans programında kayıtlı ... olmamak' bir yasaktır
        sonra = metin[m.end() : m.end() + 120]
        if re.search(r"olmamak|kay[ıi]tl[ıi]\s+[öo]ğrenci", sonra, re.I):
            continue
        if m.group(0).lower().startswith("herhangi"):
            return True
        once = metin[max(0, m.start() - 80) : m.start()]
        once = once.splitlines()[-1] if once.splitlines() else once
        if "," not in once and not re.search(r"\bveya\b|\bya da\b", once, re.I) and len(once.strip()) < 25:
            return True
    return False


def yakin(metin: str, a: re.Pattern, b: re.Pattern, mesafe: int = 400) -> bool:
    """a ve b desenleri metinde birbirine yakın geçiyor mu (aynı kadro satırı/şartı)."""
    bler = [m.start() for m in b.finditer(metin)]
    return any(abs(m.start() - x) <= mesafe for m in a.finditer(metin) for x in bler)
AKADEMIK = re.compile(r"[öÖ]ĞRET[İI]M\s+(?:[üÜ]YES[İI]|ELEMANI|G[öÖ]REVL[İI]S[İI])|ARA[ŞS]TIRMA\s+G[öÖ]REVL|öğretim\s+(?:üyesi|elemanı)", re.I)
# Akademik unvan pozisyon adı ('Prof. Dr.', 'Doç. Dr.', 'Dr. Öğr. Üyesi', 'Öğretim Görevlisi', 'Araştırma Görevlisi')
AKADEMIK_UNVAN = re.compile(
    r"^\s*(?:prof(?:es[öo]r)?\b|do[çc](?:ent|\.)|dr\.?\s*[öo][ğg]r|doktor\s+[öo][ğg]retim|[öo][ğg]r(?:etim|\.)\s*(?:g[öo]rev|[üu]ye|eleman)|ara[şs]t[ıi]rma\s+g[öo]rev)", re.I)
# Alım değil, belge/izin iptali duyurusu: 'izin/yetki belgesi ... iptal' ve alım/istihdam/sınav ifadesi yok
BELGE_IPTAL = re.compile(r"(?:izin|yetki|faaliyet|ruhsat)\s+belge\w*[\s\S]{0,400}?\b[İIi]ptal", re.I | re.S)
ALIM_IFADE = re.compile(
    r"al[ıi]m\s+ilan|personel\s+al[ıi]m|memur\s+al[ıi]m|i[şs]çi\s+al[ıi]m|al[ıi]nacak|istihdam\s+edil|s[ıi]nav|kpss|"
    r"ba[şs]vuru|ilk\s+defa\s+atan|s[öo]zle[şs]meli\s+personel|kadro", re.I)
P93 = re.compile(r"P\s*93|KPSSP\s*93", re.I)
def _tarihler(parca: str) -> list[dt.date]:
    sonuc = []
    for g, a, ay_adi, y in TARIH.findall(parca):
        ay = int(a) if a else AYLAR.get(ay_adi.replace("I", "ı").replace("İ", "i").lower())
        try:
            sonuc.append(dt.date(int(y), ay, int(g)))
        except (ValueError, TypeError):
            pass
    return sonuc


def son_basvuru(metin: str) -> str | None:
    """'başvuru' geçen yerlerin hemen ardındaki tarihlerden en geç olanı.

    '23.11.2026 ve 07.12.2026 tarihleri arasında', '23 Kasım – 07 Aralık 2026',
    'Son Başvuru Tarihi : 05 Aralık 2026' gibi biçimleri kapsar."""
    # 0) '22.12.2026 (Bitiş)' / 'bitiş tarihi: 22.12.2026'
    m = re.search(rf"({_TARIH_SADE})\s*\(?\s*biti[şs]", metin, re.I) or re.search(
        rf"biti[şs]\s+tarihi\s*[:\-]?\s*({_TARIH_SADE})", metin, re.I)
    if m:
        t = _tarihler(m.group(1))
        if t:
            return t[0].isoformat()
    # 0b) 'Müracaatlar / Başvurular 04.12.2026 ile 21.12.2026 ...', 'Başvuru Tarihleri: 06.11.2026- 20.11.2026'
    for m in re.finditer(rf"(?:ba[şs]vurular|m[üu]racaatlar|ba[şs]vuru\s+tarihleri)[^.]{{0,60}}?({_TARIH_SADE})\s*(?:ile|[-–])\s*({_TARIH_SADE})", metin, re.I):
        t = _tarihler(m.group(2))
        if t:
            return t[0].isoformat()
    # 1) Açık 'son başvuru (tarihi)' ifadesinden sonraki ilk tarih
    for m in re.finditer(r"son\s+ba[şs]vuru", metin, re.I):
        t = _tarihler(metin[m.end() : m.end() + 90])
        if t:
            return t[0].isoformat()
    # 2) '... 17/12/2026 tarihinde saat 23:59'da sona erecektir'
    for m in re.finditer(r"sona\s+erecek", metin, re.I):
        t = _tarihler(metin[max(0, m.start() - 70) : m.start()])
        if t and BASVURU_BAGLAM.search(metin[max(0, m.start() - 300) : m.start()]):
            return t[-1].isoformat()
    # 3) '4 Aralık 2026 tarihi saat 10:00'dan 13 Aralık 2026 tarihi saat 23:59'a kadar'
    for m in re.finditer(r"['’]?[ae]\s+kadar", metin, re.I):
        t = _tarihler(metin[max(0, m.start() - 70) : m.start()])
        if t and BASVURU_BAGLAM.search(metin[max(0, m.start() - 400) : m.start()]):
            return t[-1].isoformat()
    # 4) 'başvurular X ve Y / X – Y tarihleri arasında': aralığın bitişi
    for m in re.finditer(r"tarihleri\s+aras[ıi]nda", metin, re.I):
        t = _tarihler(metin[max(0, m.start() - 70) : m.start()])
        if t and BASVURU_BAGLAM.search(metin[max(0, m.start() - 300) : m.start()]):
            return t[-1].isoformat()
    return None


def siniflandir(kurum: str, metin: str, goruntu_orani: float = 0.0) -> dict:
    """Bir ilanın önlisans / Bilgisayar Programcılığı mezunu için uygunluğunu belirler.

    goruntu_orani: PDF sayfalarının metni okunamayan (taranmış) oranı."""
    # Görüntü PDF'lerde yalnız RG damga satırları (tarih, sayı, "FİLM", "ÇEŞİTLİ İLANLAR") metin olur
    anlamli = [s for s in metin.splitlines() if s.strip() and not re.search(r"FİLM|ÇEŞİTLİ İLANLAR|^\s*[\d/.\-“”\"A-ZÇĞİÖŞÜ ]{0,30}$", s)]
    taranmis = len("".join(anlamli)) < 120 or goruntu_orani >= 0.5
    kismi_goruntu = not taranmis and goruntu_orani > 0
    tum = f"{kurum}\n{metin}"
    nedenler = []
    # Akademik kadrolar (öğretim üyesi/elemanı, araştırma görevlisi) lisans üstü ister: ele
    if AKADEMIK.search(baslik(metin)) or AKADEMIK.search(metin[:400]):
        return {"personel": False}
    # Başlık/ilk satırlarda akademik kadro yoksa da ilk ~1500 karakterde birden çok kez geçiyorsa akademik ilan
    if len(AKADEMIK.findall(metin[:1500])) >= 2:
        return {"personel": False}
    # Laboratuvar/yapı denetim izin belgesi iptali gibi alım olmayan duyurular ('Tekniker' unvanı geçse de)
    if BELGE_IPTAL.search(metin) and not ALIM_IFADE.search(metin):
        return {"personel": False}
    # İptal ilanları alım değildir
    if IPTAL.search(baslik(metin)) or re.search(r"ilan[ıi]\s+iptal\s+edilmi", metin[:800], re.I):
        return {"personel": False}
    if taranmis:
        # Metin yoksa ne olduğunu bilemeyiz: akademik/iptal değilse elle bakılmak üzere listede kalır
        durum = "incelenmeli"
        nedenler.append("PDF taranmış görüntü; metin okunamadı (OCR gerekli)")
    else:
        if not PERSONEL.search(tum):
            return {"personel": False}
        onl = onlisans_kadro(metin)
        bil = bool(BILGISAYAR.search(metin))
        p93 = bool(P93.search(metin))
        if yakin(metin, ONLISANS, BILGISAYAR):
            durum = "uygun"
            nedenler.append("Önlisans + Bilgisayar Programcılığı aynı kadro şartında geçiyor")
        elif herhangi_onlisans(metin):
            durum = "uygun"
            nedenler.append("Herhangi bir önlisans programı mezunu alınıyor")
        elif ORTA_VEYA_ONLISANS.search(metin):
            durum = "uygun"
            nedenler.append("Ortaöğretim veya önlisans mezunu alınıyor (bölüm şartı yok)")
        elif onl:
            durum = "olasi"
            nedenler.append("Önlisans kadrosu var; bölüm şartı kontrol edilmeli")
        elif bil:
            durum = "olasi"
            nedenler.append("Bilgisayar bölümü geçiyor; öğrenim düzeyi kontrol edilmeli")
        elif p93:
            durum = "olasi"
            nedenler.append("KPSS P93 (önlisans puanı) isteniyor; kadro tablosu kontrol edilmeli")
        else:
            return {"personel": True, "durum": "uygun_degil", "nedenler": [], "taranmis": False}
        if p93 and durum != "olasi" or (p93 and (onl or bil)):
            nedenler.append("KPSS P93 puanı isteniyor")
        if kismi_goruntu:
            nedenler.append("Bazı sayfalar (kadro tablosu olabilir) görüntü; okunamadı")
    return {"personel": True, "durum": durum, "nedenler": nedenler, "taranmis": taranmis}


def ozet(metin: str, n: int = 600) -> str:
    """Önlisans / bilgisayar geçen ilk yerin çevresinden kısa alıntı."""
    for desen in (BILGISAYAR, HERHANGI_ONLISANS, ONLISANS):
        m = desen.search(metin)
        if m:
            s = max(0, m.start() - n // 3)
            return re.sub(r"\s+", " ", metin[s : s + n]).strip()
    return re.sub(r"\s+", " ", metin[:n]).strip()


def baslik(metin: str) -> str:
    """Kurum satırından sonraki ilk anlamlı satır (ör. 'SÖZLEŞMELİ PERSONEL ALIM İLANI')."""
    satirlar = [s.strip() for s in metin.splitlines() if s.strip()]
    return satirlar[1][:120] if len(satirlar) > 1 else ""


KURUM_BASLANGIC = re.compile(
    r"^[^\n]{3,140}?(?:dan|den|tan|ten|ndan|nden)\s*:\s*$", re.I)


def bol(sayfalar: list[str]) -> list[tuple[int, int]]:
    """Birleşik PDF'i ilanlara böler: sayfanın ilk anlamlı satırı '<Kurum>dan/den:' ise yeni ilan başlar.
    (başlangıç, bitiş) 0 tabanlı, bitiş dahil. İlk sayfa her zaman ilk ilanın başıdır."""
    basla = [0]
    for i, t in enumerate(sayfalar[1:], start=1):
        satirlar = [x.strip() for x in t.splitlines() if x.strip()]
        if satirlar and KURUM_BASLANGIC.match(satirlar[0]) and re.search(r"[A-ZÇĞİÖŞÜ][a-zçğıöşü]", satirlar[0]):
            # satır sonu ':' ve kurum adı kalıbı; sonraki satır ilan başlığıdır (devam sayfalarında olmaz)
            basla.append(i)
    return [(b, (basla[k + 1] - 1) if k + 1 < len(basla) else len(sayfalar) - 1) for k, b in enumerate(basla)]


def _bos_oran(sayfalar: list[str]) -> float:
    return sum(1 for s in sayfalar if len(re.sub(r"\s", "", s)) < 150) / max(1, len(sayfalar))


def topla(gun_sayisi: int, bitis: dt.date) -> list[dict]:
    ilanlar = []
    for i in range(gun_sayisi):
        gun = bitis - dt.timedelta(days=i)
        kayitlar = gun_indeksi(gun)
        print(f"{gun}: {len(kayitlar)} ilan", file=sys.stderr)
        for k in kayitlar:
            ad = gun.strftime("%Y%m%d")
            yol = getir(k["pdf"], HAM / ad / k["dosya"])
            if not yol:
                continue
            sayfalar = pdf_sayfalari(yol)
            parcalar = bol(sayfalar) if sayfalar else [(0, 0)]
            for n, (b0, b1) in enumerate(parcalar, start=1):
                bolundu = len(parcalar) > 1
                kayit = _kayit(k, yol, sayfalar, b0, b1, n if bolundu else None)
                if kayit:
                    ilanlar.append(kayit)
    return ilanlar


def _kayit(k: dict, yol: Path, sayfalar: list[str], b0: int, b1: int, parca: int | None) -> dict | None:
    """Tek ilanı (PDF'in tamamı ya da bölünmüş bir parçası) sınıflandırıp kayda çevirir."""
    if parca is None:
        metin = "\n".join(sayfalar)
        goruntu = GORUNTU_ORANI.get(str(yol), 0.0)
    else:
        metin = "\n".join(sayfalar[b0 : b1 + 1])
        goruntu = _bos_oran(sayfalar[b0 : b1 + 1])
    s = siniflandir(k["kurum"], metin, goruntu)
    if not s.get("personel"):
        return None
    # OCR ilk sayfada personel ipucu bulamadıysa geri kalanı okunmadı: personel ilanı değil
    if s["taranmis"] and str(yol) in OCR_KULLANILDI:
        return None
    if str(yol) in OCR_KULLANILDI and not s["taranmis"]:
        s["nedenler"].append("Metin taranmış PDF'ten OCR ile okundu; okuma hatası olabilir")
    son = None if s["taranmis"] else son_basvuru(metin)
    if son and son < k["tarih"] and str(yol) in OCR_KULLANILDI:
        # OCR yıl hatası (ör. 2026 -> 2025): yayından önce bitemez, bir yıl ileri al
        duz = str(int(son[:4]) + 1) + son[4:]
        if duz >= k["tarih"]:
            son = duz
            s["nedenler"].append("Son başvuru yılı OCR'da hatalı okundu, düzeltildi")
    ocr = str(yol) in OCR_KULLANILDI
    # OCR metni gürültülü (tablolardaki il listeleri, bozuk sözcükler): yalnız kurum adından il al
    il = il_bul(k["kurum"]) or (None if ocr else il_bul_metin(metin))
    ilce = ilce_bul(k["kurum"], il) or ilce_bul(metin[:1500], il)
    kimlik = "rg-" + hashlib.sha1(k["pdf"].encode()).hexdigest()[:10]
    kayit = {
        "id": kimlik if parca is None else f"{kimlik}-{parca}",
        "kaynak": "Resmî Gazete",
        "kurum": k["kurum"],
        "baslik": baslik(metin),
        "il": il,
        "ilce": ilce,
        "yayin_tarihi": k["tarih"],
        "son_basvuru": son,
        "durum": s["durum"],
        "nedenler": s["nedenler"],
        "ozet": "" if s["taranmis"] else ozet(metin),
        "url": k["pdf"],
    }
    if parca is not None:
        kayit["sayfa"] = [b0 + 1, b1 + 1]  # 1 tabanlı, uç dahil
    # il x pozisyon tablosu (tablo.py): kesin / aday / yok
    sidx = list(range(b0, b1 + 1))
    ocr_sayfa = {i: sayfalar[i] for i in sidx if i in OCR_SAYFALARI.get(str(yol), set()) and sayfalar[i].strip()}
    try:
        t = tablo.iller_cikar(yol, sidx, metin, ocr_sayfa)
    except Exception as e:  # noqa: BLE001  tablo hatası ilanı düşürmemeli
        print(f"  ! tablo çıkarılamadı ({yol.name}): {e}", file=sys.stderr)
        t = {"iller": [], "il_durumu": "yok", "sorunlar": [str(e)]}
    if ocr and t["il_durumu"] == "aday":
        # OCR metninden il tahmini yapılmaz (Tesseract sürümüne göre değişen gürültü); yalnız tablodan "kesin" kabul
        t = {"iller": [], "il_durumu": "yok", "sorunlar": t["sorunlar"] + ["OCR metninden aday il alınmadı"]}
    kayit["iller"] = t["iller"]
    kayit["il_durumu"] = t["il_durumu"]
    if t["sorunlar"]:
        kayit["tablo_sorunlari"] = t["sorunlar"]
    farkli = {x["il"] for x in t["iller"]}
    if len(farkli) > 1:
        kayit["il"] = None
    elif len(farkli) == 1 and kayit["il"] is None and t["il_durumu"] == "kesin":
        kayit["il"] = next(iter(farkli))
    # v2: şartlar (docs/sema-v2.md); hata ilanı düşürmemeli
    kayit["kapsam"] = "genel"
    try:
        kayit.update(sartlar.cikar(yol, sidx, metin, ocr_sayfa, k["kurum"]))
        # Tüm pozisyon adları akademik unvansa (Prof./Doç./Dr. Öğr. Üyesi/Öğretim-Araştırma Görevlisi) akademik ilandır: ele
        adlar = [p.get("ad") for p in kayit["pozisyonlar"] if p.get("ad")]
        if adlar and all(AKADEMIK_UNVAN.search(a) for a in adlar):
            return None
    except Exception as e:  # noqa: BLE001
        print(f"  ! şartlar çıkarılamadı ({yol.name}): {e}", file=sys.stderr)
        kayit.update({
            "kurum_turu": None, "kadro_turu": None, "basvuru_yolu": None, "pozisyon_bazli": False, "ozel_kontenjan_ipucu": None,
            "pozisyonlar": [{
                "ad": None, "adet": None, "ogrenim": None, "bolumler": None, "herhangi_bolum": None,
                "puan_turu": None, "taban_puan": None, "yas_ust": None, "dogum_alt": None, "cinsiyet": None,
                "ehliyet": None, "boy_min": None, "ozel_kontenjan": None, "diger": [], "iller": None,
                "kaynak": "metin", "sartlar_okundu": False,
            }],
        })
    return kayit


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gun", type=int, default=30, help="kaç gün geriye bakılacak")
    ap.add_argument("--bitis", type=str, default=None, help="YYYY-MM-DD (varsayılan bugün)")
    a = ap.parse_args()
    bitis = dt.date.fromisoformat(a.bitis) if a.bitis else dt.date.today()
    ilanlar = topla(a.gun, bitis)
    CIKTI.parent.mkdir(parents=True, exist_ok=True)
    CIKTI.write_text(json.dumps(ilanlar, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(ilanlar)} ilan -> {CIKTI}", file=sys.stderr)


if __name__ == "__main__":
    main()
