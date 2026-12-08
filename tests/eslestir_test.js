// node tests/eslestir_test.js  — index.html içindeki eşleştirme bloğunu (ESLESTIR_BASLA..ESLESTIR_BITIS) test eder.
"use strict";
var fs=require("fs"), vm=require("vm"), path=require("path");
var html=fs.readFileSync(path.join(__dirname,"..","web","index.html"),"utf8");
var a=html.indexOf("// ==ESLESTIR_BASLA=="), b=html.indexOf("// ==ESLESTIR_BITIS==");
if(a<0||b<a){console.error("Eşleştirme işaretleri bulunamadı");process.exit(1);}
var kod=html.slice(a,b);
var m0=/var PROFIL0=(\{[^}]*\});/.exec(html), m1=/var HAZIR_BP=(\{[^}]*\});/.exec(html);
if(!m0||!m1){console.error("PROFIL0/HAZIR_BP bulunamadı");process.exit(1);}
var ctx={Intl:Intl,Date:Date,Math:Math,Object:Object,Array:Array,String:String,Number:Number,isNaN:isNaN};
vm.createContext(ctx);
vm.runInContext(kod+"\nvar PROFIL0="+m0[1]+";var HAZIR_BP="+m1[1]+";",ctx);
var E=ctx;

var hata=0, say=0;
function esit(ad,got,exp){say++;if(JSON.stringify(got)!==JSON.stringify(exp)){hata++;console.log("HATA: "+ad+" -> "+JSON.stringify(got)+" (beklenen "+JSON.stringify(exp)+")");}}
var BUGUN="2026-12-08";
function prof(o){var p=JSON.parse(JSON.stringify(E.PROFIL0));Object.keys(o||{}).forEach(function(k){p[k]=o[k];});return p;}
function poz(o){var p={ad:"T",ogrenim:null,bolumler:null,herhangi_bolum:null,puan_turu:null,taban_puan:null,yas_ust:null,dogum_alt:null,cinsiyet:null,ehliyet:null,boy_min:null,ozel_kontenjan:null,sartlar_okundu:true};Object.keys(o||{}).forEach(function(k){p[k]=o[k];});return p;}
function kont(po,pr,alan){return E.sartKontrol(po,pr,BUGUN)[alan];}

// 1) Yaş: yas_ust dahil
esit("yas tam N (35)",kont(poz({yas_ust:35}),prof({dogum:"1991-12-08"}),"yas"),"uyar");      // bugün 35 yaşını tamamladı
esit("yas N+1 (36)",kont(poz({yas_ust:35}),prof({dogum:"1990-12-08"}),"yas"),"uymaz");
esit("yas N-1",kont(poz({yas_ust:35}),prof({dogum:"1992-06-01"}),"yas"),"uyar");
esit("dogum_alt sınır dahil",kont(poz({dogum_alt:"1991-01-01",yas_ust:20}),prof({dogum:"1991-01-01"}),"yas"),"uyar");
esit("dogum_alt öncesi (yas_ust yok sayılır)",kont(poz({dogum_alt:"1991-01-01",yas_ust:99}),prof({dogum:"1990-12-31"}),"yas"),"uymaz");
esit("dogum_alt esas, yas_ust uymazı ezer",kont(poz({dogum_alt:"1980-01-01",yas_ust:20}),prof({dogum:"1985-05-05"}),"yas"),"uyar");
// 2) puan türü listesi
esit("liste eşleşir",kont(poz({puan_turu:["P94","P93"]}),prof({puanTuru:"P93"}),"puan"),"uyar");
esit("liste eşleşmez",kont(poz({puan_turu:["P94","P93"]}),prof({puanTuru:"P3"}),"puan"),"uymaz");
esit("string geriye uyum eşleşir",kont(poz({puan_turu:"P93"}),prof({puanTuru:"P93"}),"puan"),"uyar");
esit("string geriye uyum eşleşmez",kont(poz({puan_turu:"KPSSP94"}),prof({puanTuru:"P93"}),"puan"),"uymaz");
esit("KPSSP93 profil normalize",kont(poz({puan_turu:["P93"]}),prof({puanTuru:"kpssp93"}),"puan"),"uyar");
esit("puan_turu null -> bilinmiyor",kont(poz({puan_turu:null}),prof({puanTuru:"P93"}),"puan"),"bilinmiyor");
esit("taban puan altı",kont(poz({puan_turu:["P93"],taban_puan:70}),prof({puanTuru:"P93",puan:"65"}),"puan"),"uymaz");
esit("turListe",E.turListe(["P94"," kpss p93","P94"]),["P94","P93"]);
esit("turNorm çip",E.turNorm(["P94","P93"]),"P94 / P93");
esit("turNorm string",E.turNorm("KPSSP3"),"P3");
// 3) sartlar_okundu × null kısıt
["yas","ehliyet","boy","ozel"].forEach(function(al){
  var pr={yas:{dogum:"1995-01-01"},ehliyet:{ehliyet:"B"},boy:{boy:"175"},ozel:{ozel:"engelli"}}[al];
  esit("okundu=true null "+al+" -> uyar",kont(poz({sartlar_okundu:true}),prof(pr),al),"uyar");
  esit("okundu=false null "+al+" -> bilinmiyor",kont(poz({sartlar_okundu:false}),prof(pr),al),"bilinmiyor");
  var pz=poz({});delete pz.sartlar_okundu;
  esit("okundu yok null "+al+" -> bilinmiyor",kont(pz,prof(pr),al),"bilinmiyor");
});
["ogrenim","bolum","puan"].forEach(function(al){
  var pr={ogrenim:{ogrenim:"onlisans"},bolum:{bolum:"Elektrik"},puan:{puanTuru:"P93"}}[al];
  esit("okundu=true null "+al+" -> yine bilinmiyor",kont(poz({sartlar_okundu:true}),prof(pr),al),"bilinmiyor");
});
esit("ehliyet profil yok + poz ehliyet var -> uymaz",kont(poz({ehliyet:["B"]}),prof({ehliyet:"yok"}),"ehliyet"),"uymaz");
esit("ehliyet profil yok + şart yok(okundu) -> uyar",kont(poz({ehliyet:null}),prof({ehliyet:"yok"}),"ehliyet"),"uyar");
esit("ehliyet B uyar",kont(poz({ehliyet:["B"]}),prof({ehliyet:"B"}),"ehliyet"),"uyar");
esit("ehliyet C, ilan B -> bilinmiyor (sınıf denkliği kodlanmaz)",kont(poz({ehliyet:["B"]}),prof({ehliyet:"C"}),"ehliyet"),"bilinmiyor");
// 5) özel kontenjan
esit("özel: profil boş -> uymaz",kont(poz({ozel_kontenjan:"engelli"}),prof({ogrenim:"onlisans"}),"ozel"),"uymaz");
esit("özel: profil yok -> uymaz",kont(poz({ozel_kontenjan:"engelli"}),prof({ozel:"yok"}),"ozel"),"uymaz");
esit("özel: eşleşen -> uyar",kont(poz({ozel_kontenjan:"Engelli"}),prof({ozel:"engelli"}),"ozel"),"uyar");
esit("özel: TMY eşleşen",kont(poz({ozel_kontenjan:"eski hükümlü/TMY"}),prof({ozel:"hukumlu"}),"ozel"),"uyar");
esit("özel: şehit yakını eşleşen",kont(poz({ozel_kontenjan:"şehit yakını"}),prof({ozel:"sehit"}),"ozel"),"uyar");
esit("özel: farklı grup -> uymaz",kont(poz({ozel_kontenjan:"engelli"}),prof({ozel:"sehit"}),"ozel"),"uymaz");
esit("özel: tanınmayan -> bilinmiyor",kont(poz({ozel_kontenjan:"spor başarısı olanlar"}),prof({ozel:"engelli"}),"ozel"),"bilinmiyor");
esit("özel: null okundu -> uyar",kont(poz({}),prof({ozel:"engelli"}),"ozel"),"uyar");
// 6) boy
var BM={erkek:170,kadin:160};
esit("boy erkek eşik üstü",kont(poz({boy_min:BM}),prof({boy:"175",cinsiyet:"erkek"}),"boy"),"uyar");
esit("boy erkek eşik tam",kont(poz({boy_min:BM}),prof({boy:"170",cinsiyet:"erkek"}),"boy"),"uyar");
esit("boy erkek eşik altı",kont(poz({boy_min:BM}),prof({boy:"165",cinsiyet:"erkek"}),"boy"),"uymaz");
esit("boy kadın 165 (eşik 160)",kont(poz({boy_min:BM}),prof({boy:"165",cinsiyet:"kadin"}),"boy"),"uyar");
esit("boy cinsiyetsiz iki eşik altı",kont(poz({boy_min:BM}),prof({boy:"150"}),"boy"),"uymaz");
esit("boy cinsiyetsiz iki eşik üstü",kont(poz({boy_min:BM}),prof({boy:"175"}),"boy"),"uyar");
esit("boy cinsiyetsiz arada",kont(poz({boy_min:BM}),prof({boy:"165"}),"boy"),"bilinmiyor");
esit("boy profil boş -> kontrol yok",kont(poz({boy_min:BM}),prof({ogrenim:"onlisans"}),"boy"),undefined);
esit("boy_min null okundu profil boylu -> uyar",kont(poz({}),prof({boy:"170"}),"boy"),"uyar");
esit("boy_min null okunmadı profil boylu -> bilinmiyor",kont(poz({sartlar_okundu:false}),prof({boy:"170"}),"boy"),"bilinmiyor");
esit("bölüm listede yok, okundu -> uymaz",kont(poz({bolumler:["Elektrik"]}),prof({bolum:"Bilgisayar Programcılığı"}),"bolum"),"uymaz");
esit("bölüm listede yok, okunmadı -> bilinmiyor",kont(poz({bolumler:["Elektrik"],sartlar_okundu:false}),prof({bolum:"Bilgisayar Programcılığı"}),"bolum"),"bilinmiyor");
esit("bölüm listede yok, liste eksik -> bilinmiyor",kont(poz({bolumler:["Elektrik"],bolumler_tam:false}),prof({bolum:"Bilgisayar Programcılığı"}),"bolum"),"bilinmiyor");
// 7) birleşim
function pS(po,pr){return E.pozSonuc(po,pr,BUGUN);}
var tam=poz({ogrenim:["onlisans"],herhangi_bolum:true,puan_turu:["P93"]});
esit("hepsi uyar -> uygun",pS(tam,prof({ogrenim:"onlisans",bolum:"X",puanTuru:"P93"})),"uygun");
esit("biri uymaz -> uymaz",pS(tam,prof({ogrenim:"lisans",bolum:"X",puanTuru:"P93"})),"uymaz");
esit("biri bilinmiyor -> bil",pS(poz({ogrenim:["onlisans"],bolumler:null,puan_turu:["P93"]}),prof({ogrenim:"onlisans",bolum:"X",puanTuru:"P93"})),"bil");
esit("uymaz bilinmiyoru ezer",pS(poz({ogrenim:["lisans"],bolumler:null}),prof({ogrenim:"onlisans",bolum:"X"})),"uymaz");
var il={pozisyonlar:[poz({ogrenim:["lisans"]}),poz({ogrenim:["onlisans"],herhangi_bolum:true})]};
esit("ilan en iyi pozisyon",E.ilanSonuc(il,prof({ogrenim:"onlisans",bolum:"X"}),BUGUN),{s:"uygun",bp:1});
// 8) neden
var nd=E.sonucNedenleri(poz({ogrenim:["lisans"],ozel_kontenjan:"engelli"}),prof({ogrenim:"onlisans"}),BUGUN);
esit("neden uymaz listesi",nd.uymaz.length,2);
// tamamen boş profil
esit("profilBosMu PROFIL0",E.profilBosMu(E.PROFIL0),true);
esit("profilBosMu boy dolu",E.profilBosMu(prof({boy:"170"})),false);
esit("profilBosMu ozel dolu",E.profilBosMu(prof({ozel:"engelli"})),false);
esit("profilBosMu HAZIR_BP",E.profilBosMu(E.HAZIR_BP),false);
// Not: tamamen boş profilde index.html sonuclariHesapla eşleştirme çağırmaz (profilBosMu -> _s=null).
var snippet=/if\(profilBosMu\(profil\)\)\{i\._s=null;i\._bp=0;\}/.test(html);
esit("sonuclariHesapla boş profilde eşleştirmez",snippet,true);
// boş profil sartKontrol'ü yine de çağrılırsa: ozel yüzünden uymaz çıkmasın diye UI atlıyor; yine de profil alanları boşken
// yalnız kısıt alanları (boy/ozel) üretir, öğrenim/bölüm/puan/yaş/cinsiyet/ehliyet üretmez:
esit("boş profil anahtarları (özel dahil hiçbiri)",Object.keys(E.sartKontrol(poz({}),E.PROFIL0,BUGUN)).sort(),[]);
esit("boş profil + ozel_kontenjan dolu poz -> uymaz yok",E.sartKontrol(poz({ozel_kontenjan:"engelli"}),E.PROFIL0,BUGUN).ozel,undefined);
esit("boş profil + ipucu -> özel yok",E.sartKontrol(poz({}),E.PROFIL0,BUGUN,{ozel_kontenjan_ipucu:"eski hükümlü/TMY"}).ozel,undefined);
esit("boş profil pozSonuc uygun",E.pozSonuc(poz({ozel_kontenjan:"engelli"}),E.PROFIL0,BUGUN),"uygun");
esit("profil dolu ama özel boş + özel kontenjanlı poz -> uymaz (kalır)",kont(poz({ozel_kontenjan:"engelli"}),prof({ogrenim:"onlisans"}),"ozel"),"uymaz");
// ehliyet
esit("ehliyet yok profil, poz ister -> uymaz",kont(poz({ehliyet:["B"]}),prof({ehliyet:"yok"}),"ehliyet"),"uymaz");
esit("ehliyet sınıfı listede -> uyar",kont(poz({ehliyet:["B","C"]}),prof({ehliyet:"B"}),"ehliyet"),"uyar");
esit("ehliyet D, ilan B -> bilinmiyor",kont(poz({ehliyet:["B"]}),prof({ehliyet:"D"}),"ehliyet"),"bilinmiyor");
esit("ehliyet poz null okundu -> uyar",kont(poz({}),prof({ehliyet:"D"}),"ehliyet"),"uyar");
esit("ehliyet poz null okunmadı -> bilinmiyor",kont(poz({sartlar_okundu:false}),prof({ehliyet:"B"}),"ehliyet"),"bilinmiyor");
// bölüm alt dize
esit("bölüm eşit (aksan/büyük harf)",kont(poz({bolumler:["BİLGİSAYAR PROGRAMCILIĞI"]}),prof({bolum:"Bilgisayar Programcılığı"}),"bolum"),"uyar");
esit("bölüm poz genel, profil özel -> uyar",kont(poz({bolumler:["Bilgisayar"]}),prof({bolum:"Bilgisayar Programcılığı"}),"bolum"),"uyar");
esit("bölüm profil genel -> bilinmiyor",kont(poz({bolumler:["Bilgisayar Mühendisliği"]}),prof({bolum:"Bilgisayar"}),"bolum"),"bilinmiyor");
esit("bölüm profil genel + başka tam eşleşme -> uyar",kont(poz({bolumler:["Bilgisayar Mühendisliği","Bilgisayar"]}),prof({bolum:"Bilgisayar"}),"bolum"),"uyar");
esit("bölüm hiç eşleşme okundu -> uymaz",kont(poz({bolumler:["Bilgisayar Mühendisliği"]}),prof({bolum:"Elektrik"}),"bolum"),"uymaz");
// özel kontenjan ipucu
var IP={ozel_kontenjan_ipucu:"eski hükümlü/TMY"};
esit("ipucu + özel null okundu -> bilinmiyor",E.sartKontrol(poz({}),prof({ozel:"hukumlu"}),BUGUN,IP).ozel,"bilinmiyor");
esit("ipucu + profil özel yok -> bilinmiyor",E.sartKontrol(poz({}),prof({ogrenim:"onlisans"}),BUGUN,IP).ozel,"bilinmiyor");
esit("ipucu null -> uyar",E.sartKontrol(poz({}),prof({ogrenim:"onlisans"}),BUGUN,{ozel_kontenjan_ipucu:null}).ozel,"uyar");
esit("ipucu ilan verilmedi -> uyar (geri uyum)",kont(poz({}),prof({ogrenim:"onlisans"}),"ozel"),"uyar");
esit("pozisyonda ozel_kontenjan varsa ipucu ezmez",E.sartKontrol(poz({ozel_kontenjan:"engelli"}),prof({ozel:"engelli"}),BUGUN,IP).ozel,"uyar");
esit("ilanSonuc ipucu -> bil",E.ilanSonuc({ozel_kontenjan_ipucu:"engelli",pozisyonlar:[poz({ogrenim:["onlisans"]})]},prof({ogrenim:"onlisans"}),BUGUN).s,"bil");
esit("pozSonuc ipucu -> bil",E.pozSonuc(poz({}),prof({ogrenim:"onlisans"}),BUGUN,IP),"bil");
var ndi=E.sonucNedenleri(poz({ogrenim:["onlisans"]}),prof({ogrenim:"onlisans"}),BUGUN,IP);
esit("neden metni ipucu",ndi.bil,["özel kontenjan (ilanda belirli gruba ayrılmış kadro var)"]);
// HAZIR_BP anahtar sırası
esit("HAZIR_BP anahtar sırası = PROFIL0",Object.keys(E.HAZIR_BP),Object.keys(E.PROFIL0));
esit("PROFIL0 anahtarları",Object.keys(E.PROFIL0),["ogrenim","bolum","puanTuru","puan","dogum","cinsiyet","ehliyet","boy","ozel"]);

console.log((hata?"BAŞARISIZ":"GEÇTİ")+": "+say+" kontrol, "+hata+" hata");
process.exit(hata?1:0);
