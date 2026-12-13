# Ders üretim araçları (dersten bağımsız araç kutusu)

Bu klasör, bir üniversite dersinin haftalık sunumlarını (TR-EN), anlatım notlarını, sınav kitapçıklarını ve çalışma özetlerini tek kaynaktan üreten ve denetleyen betikleri içerir. DİY 402 Yatçılık ve Marina Yönetimi dersinin iki aylık üretiminden damıtılmıştır; ders adı, kurum ve dosya adları `ders.json` dosyasından okunur. Yöntem ve kurallar üç skill'dedir: `ders-haftalik-sunum` (sunum, not, özet), `ders-sinav-hazirlama` (vize ve final), `ders-kurulum-ve-teslim` (yeni ders kurulumu, oturum, teslim, yedek). Bu klasör yalnız araçtır; dersin olguları projedeki ders profilindedir.

## Sürüm notu
- v10 (12.12.2026, DİY 406 ve LOJ 400 ayrı dersleri): ders rengi ve ortak konu rengi. `ders.json` "theme" {"accent": dersin rengi, "shared": iki derste çakışan konunun rengi (varsayılan C00000), "courses": birleştirilmiş sunumda öteki dersin rengi}; "shared_weeks" {"07": "DİY 406 W10"} bütün sayfaları ortak olan haftalar. Sayfada `shared: DİY 406 W11` (ya da haftayı kapatmak için `shared: no`) ve birleştirilmiş sunumda `course: DİY 406`. render2 sayfanın başlığını, çizgisini, madde imlerini, tablo başlığını ve grafiğini bu renkle çizer; notes2 slayt etiketini renklendirir ve ortak sayfaya "[ortak konu: …]" yazar; exam_paper başlıkları ders rengiyle, ortak konudaki sorunun numarasını kırmızıyla basar (sınav öğesinde "shared" alanı ya da "shared_weeks"; cevaplı nüshada "Ortak konu: …"); check2 iki dilde alanların aynı olmasını denetler. Tema yazılmayan derste (DİY 402) renkler değişmez. Resmî sınav kapağının renkleri değişmez.
- v9 (12.12.2026, DİY 406 / LOJ 400 kurulumu): anlatım notunun konu alanı dersin adını yazar (v8'de her derste "DİY 402"); `_v2` eki `ders.json` "v2_weeks" ile; resmî kapağın bölüm satırı `ders.json` "form_dept_en" ile (ortak ders); `calc_check.py` DİY 402'nin satır içi denetimlerini taşımaz; `clarity_scan.py` taşıma zincirinin rollerini özne sayar.

## Yeni derse başlarken
1. Bu klasörü (zip'i açıp) çalışma dizini yapın: `cd ders-uretim-araclari`.
2. `ders.json.sablon` dosyasını `ders.json` adıyla kopyalayıp doldurun (ders kodu, adı, fakülte, bölüm, öğretim elemanı, dosya ön eki, sınav takvimi).
3. `sablon/ders-profili.md` formunu doldurup dersin projesine koyun ya da sohbette anlatın; skill'ler bunu okur. Hakem turları için `sablon/hakem-brifi-hafta.md` ve `sablon/hakem-brifi-sinav.md`, sınavdan önceki kör çözüm testi için `sablon/kor-cozum-brifi.md`.
4. Haftaları `src2/weeks_tr/Wnn.md` (TR) ve `src2/weeks/Wnn.md` (EN) olarak yazın; biçim `sablon/ornek_hafta_TR.md` ve `_EN.md`'dedir. Sınav öğeleri `src/exam/items/Wnn.json` (biçim `sablon/ornek_sinav_ogeleri_W03.json`).

## Gereksinimler
Python 3 ile `python-pptx`, `python-docx`, `matplotlib`, `Pillow`; LibreOffice (`soffice`, QA PDF'i için); poppler (`pdftoppm`, `pdftotext`); Carlito ve Georgia yazı tipleri (yoksa render2 Calibri/Georgia yedeklerini kullanır).

## Komutlar
| İş | Komut |
|---|---|
| Bir haftayı derle (sunum + not + QA PDF/PNG + check2) | `bash build2/build_week.sh 03` (`ders.json` "v2_weeks" listesindeki haftaların dosya adına `_v2` eklenir; DİY 402'de 01 ve 02, yeni derste `[]`; başka kök adı için ikinci argüman: `bash build2/build_week.sh V W01-05_Ozeti`) |
| TR-EN yapı, sayı, yasak sözcük, cümle uzunluğu, not uzunluğu, kapsam etiketi denetimi | `python3 build2/check2.py src2/weeks_tr/W03.md src2/weeks/W03.md` → "check2: 0 findings" |
| Netlik taraması: tek başına okununca eksik kalabilecek cümle adayları (tabansız yüzde, karşılaştırması eksik "daha", "ise" kısaltması, belirsiz gönderme, öznesiz edilgen); karar okuyarak verilir | `python3 build2/clarity_scan.py src2/weeks_tr/W03.md` (`--all` bütün cümleleri basar) |
| Ders rengi ve ortak konu (v10) | `ders.json` içinde `"theme": {"accent": "1F5C99", "shared": "C00000"}` ve `"shared_weeks": {"07": "DİY 406 W10"}`; kısmen ortak haftada sayfaya `shared: DİY 406 W11`, ortak haftada ortak olmayan sayfaya `shared: no`; sınav öğesine `"shared": "DİY 406 W10"` |
| Kapsam etiketi taşımayan haftalar | `ders.json` içinde `"no_scope_weeks": ["06", "07"]`; check2 bu haftalarda etiket görürse bulgu verir |
| Ortak ders (iki bölüm) | `ders.json` içinde `"dept_tr"`/`"dept_en"` iki bölümü yazar; resmî sınav kapağındaki "DEPARTMENT OF …" boşluğu `"form_dept_en"` ile doldurulur |
| Hesap denetimi (haftanın sayıları `build/calc/Wnn.py` ile tanımlanır) | `python3 build/calc_check.py 03` |
| Sınav öğeleri slaytlara karşı (anahtar terim, seçenek uzunluğu, yasak sözcük) | `python3 build/exam_terms_check.py V` ya da `F` |
| Sınav kitapçıkları (A/B, öğrenci + cevaplı, TR + EN; `ders.json` "exams"; sorular arası sabit aralık `qgap` (punto); fakültenin resmî sınav kapağı `src/exam/cover/FR.IBF.16_Sinav_Kapagi.docx` ya da `ders.json` "exam_cover_template" ile verilirse kapak odur ve yalnız boşlukları doldurulur, örnek `sablon/ornek_resmi_sinav_kapagi_FR.IBF.16.docx`; başka bir formda `fill_form` uyarlanır; dosya yoksa sade kapak; kapağı yalnız öğrenciye dağıtılan kitapçıklar alır: `ders.json` "exam_cover_langs" (varsayılan `["en"]`, sınavın yapıldığı dil) ve "exam_cover_on_keys" (varsayılan `false`); cevaplı nüshalar ve öbür dildeki nüshalar öğretim elemanı nüshasıdır, üç satırlık başlıkla basılır; kapağın doldurulacak alanları her sınavın "form" bölümündedir; sınav basıldıktan sonra yapılan bir düzeltme sayısal bir sorunun doğru harfini kaydırırsa öbür soruların seçenek sırası bozulmasın diye her sınava sabit anahtar yazılabilir: "keys": {"A": "…20 harf…", "B": "…"}; betik dengeyi (5/5/5/5), ardışık aynı harf olmamasını ve sayısal soruların harfini denetler) | `python3 build/exam_paper.py V` ya da `F`, sonra `python3 build/finalize_meta.py out/exam/paper/*.docx` |
| Kitapçıkların TR-EN eşliği, cevap tabloları, öğrenci nüshasında iz | `python3 tools/sync_check.py` |
| Hiçbir soru ya da açıklama sayfada bölünmüyor (kitapçıklar soffice ile PDF'e çevrildikten sonra) | `python3 tools/split_check.py <pdf'ler>` |
| Sayfa taşması (en alçak metin satırı ≤ 6,95 inç) | `python3 tools/overflow_check.py out2/qa/W03/<dosya>.pdf` |
| Dosya içinde araç/AI izi | `python3 tools/pptx_xml_check.py out2/pptx/*.pptx`; meta veri `build/finalize_meta.py` |
| Anılmayan kaynak künyeleri (sezgisel) | `python3 tools/refs_uncited.py src2/weeks_tr/W03.md` |

## Kaynak biçimi (özet; tam örnek `sablon/ornek_hafta_TR.md`)
Ön bilgi (`week`, `lang`, `title`, `date`); `## slide: Başlık` ile sayfa; `type: title|intro|blocks|refs`; `num: 3.2`; `scope: Bayrak · Boy · Yer` (kapsam etiketi, sözlük check2'de; başka ders için sözlük `course_cfg`/check2'de değiştirilir); `shared: DİY 406 W10` (v10, öteki dersle ortak konu, sayfa kırmızı) ve `course: DİY 406` (v10, birleştirilmiş sunumda öteki dersin sayfası); `block: Başlık` ve `- madde`; `table:`/`columns:`/`widths:`/`row:`; `chart:`/`bar:`/`unit:`; `figure: yol | başlık`; `notes: |` ile anlatım notu. `refs` sayfaları sunuma basılmaz, kayıt olarak kalır.

## Çıktılar
`out2/pptx/<ÖNEK>_W03_TR-EN.pptx`, `out2/notes/<ÖNEK>_W03_Anlatim_Notu_TR-EN.docx`, `out2/qa/W03/` (PDF, sayfa PNG'leri, 6'lı kontrol sayfaları), `out/exam/paper/` (sınav başına altı kitapçık: sınav dilinde öğrenci A ve B, iki dilde cevaplı A ve B; öğrenci kitapçığı yalnız `exam_cover_langs` dilinde üretilir).
