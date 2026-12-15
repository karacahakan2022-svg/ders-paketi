# Ders Paketi

Öğretim üyesinin bir dersin dönemlik materyalini (haftalık TR-EN sunum ve anlatım notu, A/B sınav ve cevap anahtarı, syllabus) kurumun formunda üretmesini sağlayan web uygulaması. Ürün tanımı ve teknik plan proje belgelerindedir.

## Yapı

| Klasör | İçerik |
| --- | --- |
| `web/` | Ön yüz (React + Vite), Netlify'da yayımlanır |
| `server/app/` | API (FastAPI) ve işçi (`python -m app.worker`), Render'da tek Docker imajıyla çalışır |
| `server/toolkit/` | Ders üretim araçları v10 (sunum, not, sınav, denetim betikleri) ve DİY402'den alınan `course_forms.py`, sıkı düzen sınav betikleri |
| `server/toolkit/kurum/piri-reis/` | Piri Reis formları (FR.İBF.14, FR.İBF.İNG.02, FR.İBF.16 sınav kapağı) |
| `supabase/migrations/` | Veritabanı şeması; API ve işçi açılışta kendisi uygular |
| `docs/karar-gunlugu.md` | Numaralı içerik ve üretim kararları (K-001 tarafsız anlatım); model talimatları buna gönderme yapar |

Tarayıcı veritabanına bağlanmaz; bütün veri API üzerinden gelir. Tablolarda RLS açık ve politika yoktur.

## Ortam değişkenleri

Anahtarlar koda ve sohbete yazılmaz; yalnız ilgili panelin ortam değişkenleri ekranına girilir.

| Değişken | Nereye | Nereden |
| --- | --- | --- |
| `DATABASE_URL` | Render, iki hizmet | Supabase › Connect › **Session pooler** bağlantı dizesi (IPv4; parolayla) |
| `SUPABASE_URL` | Render, iki hizmet | Supabase › Project Settings › API (`https://<proje>.supabase.co`) |
| `SUPABASE_SECRET_KEY` | Render, iki hizmet | Supabase › Project Settings › API Keys › Secret key (`sb_secret_...`) |
| `ANTHROPIC_API_KEY` | Render, işçi | console.anthropic.com › API Keys |
| `ADMIN_EMAILS` | Render, API | Yönetici e-postaları, virgülle |
| `ALLOWED_ORIGINS` | Render, API | Netlify adresi, ör. `https://ders-paketi.netlify.app` |
| `VITE_API_URL` | Netlify | Render API adresi, ör. `https://ders-paketi-api.onrender.com` |
| `VITE_SUPABASE_URL` | Netlify | `SUPABASE_URL` ile aynı |
| `VITE_SUPABASE_PUBLISHABLE_KEY` | Netlify | Supabase › API Keys › Publishable key (`sb_publishable_...`) |
| `LLM_TASKS`, `COURSE_BUDGET_USD` | Render, iki hizmet (isteğe bağlı) | Görev başına model/efor tablosu (JSON) ve ders başına hedef (varsayılan 10). |
| `AFFILIATE_ADOBE`, `AFFILIATE_SHUTTERSTOCK`, `AFFILIATE_ISTOCK`, `AFFILIATE_CANVA` | Render, API (isteğe bağlı) | Ortaklık programı panelindeki yönlendirme bağlantısı, hedef adres yerine `{url}` yazılır. Hesap açılınca girilir. |

## Supabase giriş ayarları

- Authentication › Sign In / Providers › Email: açık; **Allow new users to sign up: açık**; **Confirm email: açık**. Öğretim elemanları üniversite e-postasıyla (…edu.tr) hesabı kendileri açar; API öğrenci alt alan adlarını (ogr., ogrenci. …) ve üniversite dışı adresleri reddeder.
- Authentication › URL Configuration › Site URL: Netlify adresi; Redirect URLs'e aynı adres.
- Authentication › Emails › SMTP Settings: Supabase'in yerleşik e-postası saatte birkaç iletiyle sınırlıdır; açık kayıt için kendi SMTP sağlayıcınızı (ör. Resend, Brevo) girin.
- Kurum, e-posta alan adından bulunur (hoca@iibf.ornek.edu.tr → ornek.edu.tr). Üniversitenin adını o alan adından gelen ilk öğretim elemanı yazar; yönetici (`ADMIN_EMAILS`) her zaman düzeltebilir.
- `ALLOWED_EMAIL_DOMAINS` (Render, isteğe bağlı): hesap açabilecek alan adı sonekleri, varsayılan `edu.tr`.

## Yerel geliştirme

```bash
# Arka uç denemeleri (yerel Postgres gerekir)
cd server && pip install -r requirements.txt -r requirements-dev.txt
TEST_DATABASE_URL=postgresql://... python -m pytest -q

# Ön yüz
cd web && npm ci && npm run build
```

## Kurum verisi ve format profilleri

- `server/app/data/kurumlar.json`: YÖK Atlas'taki 228 üniversite, fakülte ve lisans programları (topluluk derlemesi, 2026-2027) ile URAP 2025-2026 ilk 50 üniversitenin e-posta alan adları ve bulunan format kaynakları. Üretmek için: `python server/scripts/build_kurum_data.py --yokatlas yokatlas.json --urap server/scripts/urap50_kaynaklar.json`.
- `server/app/data/formatlar.json`: varsayılan YÖK/AKTS profili ve kurum/fakülte katmanları (ör. Piri Reis İİBF formları FR.İBF.14, FR.İBF.ING.02, FR.İBF.16).
- API açılışta veriyi yükler (`app/seed.py`); dosyalar değişmediyse hiçbir şey yapmaz. Hocaların eklediği kurumlara ve "kurum onayladı" durumundaki profillere dokunmaz.
- Etkin format: varsayılan → üniversite → fakülte → bölüm; alt katman yalnız farkı tutar (`app/formats.py`).
- Logo dağıtılmaz; hoca kendi logosunu ve şablonlarını yükler (`user_assets`), yalnız kendi derslerinde kullanılır.

## Haftalık üretim (2. aşama)
- Hoca "Haftalar" sekmesinde bir haftayı hazırlatır; iş kuyruğa girer, işçi yürütür (`kind='hafta'`).
- Akış (`server/app/hafta.py`): ders profili ve ayarlar → Opus 5.5 Türkçe kaynağı yazar → iki dilliyse İngilizce eşi → araç kutusu denetimi (`check2`) ve sayfa taşması → en çok iki düzeltme turu → pptx, docx, pdf → depo. Model talimatları `server/app/prompts.py`.
- Tek dilli (TR ya da EN) haftalar için `render2.py`, `notes2.py` ve `check2.py` ikinci dosya yerine `-` alır.
- Her üretim `week_drafts` tablosunda yeni sürümdür; dosyalar `outputs` tablosunda, indirme imzalı bağlantıyla.
- Ortam değişkenleri (işçi): `ANTHROPIC_API_KEY` (zorunlu), `WRITER_MODEL` (varsayılan `claude-opus-5-5`), `WRITER_EFFORT` (varsayılan `high`). Yerel deneme ve testlerde `LLM_FAKE=1` model çağırmaz, araç kutusunun örnek haftasını kullanır.

## Sınav (3. aşama)

- Vize ve final yalnız hazırlanmış haftaların sunumlarından yazılır (`server/app/sinav.py`, `sinav_prompts.py`). Soru sayısı 8-40 (dördün katı), süre 20-180 dakika.
- Akış: yazım (Opus) → biçim ve uzunluk denetimi → kör çözüm (Sonnet, sunumu görmeden, seçenekler karıştırılmış) → yanlış/kararsız sorular bir kez yeniden yazılır → `toolkit/build/exam_paper.py` A/B kitapçık ve cevap anahtarı → PDF.
- Kurumun sınav şablonu varsa kapağı o doldurulur (Piri Reis Rev01 desteklenir), yoksa genel kapak.
- Veri: `exam_drafts` (sürümler, sorular, kör çözüm sonucu), dosyalar `outputs` (`doc` = sinav | cevap_anahtari, `variant` = A-EN gibi). Migration `0004_sinav.sql`.
- Uç noktalar: `GET /api/courses/{id}/exams`, `POST /api/courses/{id}/exams/{V|F}/produce`.

## LMS soru aktarımı

Her sınav sürümünde `server/app/lms.py` iki dosya daha üretir (outputs.doc = `soru_aktarimi`):
`<önek>_<Vize|Final>_Moodle.xml` (Moodle XML; çoktan seçmeli = multichoice, yazılı = essay, örnek cevap ve rubrik graderinfo'da)
ve `<önek>_<Vize|Final>_QTI21.zip` (IMS QTI 2.1 + içerik paketi; Canvas, Blackboard, D2L gibi sistemler alır).
Sorular A kitapçığının sırasıyla, öğrencinin sınav dilinde aktarılır; seçenekleri LMS karıştırır. Puanlar: yazılıların puanı 100'den düşülür,
kalan çoktan seçmelilere eşit bölünür. Her soruya hafta, ÖÇ ve Bloom etiketi eklenir.

## Olguların kaynakları ve yapay zekâ beyanı

Hafta yazıldıktan sonra `server/app/olgular.py` Sonnet ile sayfalardaki her olguyu (rakam, tarih, eşik, özel ad) çıkarır:
sayfa no, cümle, kaynak dosya, sayfa aralığı, kaynaktan aynen alıntı. Alıntının kaynak metninde geçip geçmediği kodda denetlenir
(`quote_found`). Kayıt `week_facts` tablosunda (migration 0012). Uç noktalar: `GET /api/courses/{id}/weeks/{w}/facts`,
`POST .../facts/approve` (gövde boşsa kaynağında bulunan bütün bekleyen olgular onaylanır), `PATCH /api/facts/{id}` (bekliyor/onaylandi/isaretli).
Profilde `ai_statement` (varsayılan açık) anlatım notunun sonuna "Bu materyal Ders Paketi yardımıyla hazırlandı ve öğretim elemanınca gözden geçirildi." cümlesini ekler.

## Soru zorluğu dengesi

Çoktan seçmeli her soru `difficulty` (kolay/orta/zor) taşır. Sınav ayarı `difficulty`: Otomatik = dengeli (%30/%50/%20), kolay ağırlıklı (%50/%40/%10),
zor ağırlıklı (%20/%40/%40); hedef sayılar `kapsam.diff_targets` ile yazara verilir. Kör çözümden sonra `sinav.cold_solve` sunumları görmeyen bir
çözücüye (Sonnet, düşük effort) soruları sorar; doğru ve emin çözülen soru "çok kolay olabilir" bulgusu alır (`cold_solved`). Sınav planında
zorluk dağılımı (yapılan/hedef) ve bu sorular uyarı olarak görünür.

## Haftalık quiz

`server/app/quiz.py` (iş türü `quiz`, kredisiz): 5-8 çoktan seçmeli soru, öğrencinin sınav dilinde. İkisi önceki haftalardan gelir; tekrar haftaları
genişleyen aralıkla seçilir (1, 3, 7 hafta önce; yoksa en yakın hazır hafta) ve sorular quizin 2. ve 5. sırasına dağıtılır. Cevap anahtarında her soruya
tek cümlelik açıklama. Çıktılar: quiz ve cevaplı quiz (docx, pdf), Moodle XML, QTI 2.1 (`outputs.quiz_draft_id`, migration 0013).
Uç noktalar: `GET/POST /api/courses/{id}/weeks/{w}/quiz` (`{"questions": 5-8}`).

## Proje ve ödev (yapay zekâya dayanıklı)

`server/app/odev.py` (iş türü `odev`, kredisiz): yerel veri, ara teslimler, 5 soruluk sözlü savunma, yapay zekâ kullanım beyanı ve 4 düzeyli rubrik.
İki belge: öğrenci metni (`<önek>_Proje.docx/pdf`, doc `odev`) ve hocanın değerlendirme belgesi (`_Degerlendirme`, doc `odev_degerlendirme`).
Puan: ara teslimler + son teslim + sözlü savunma (20) = 100. Uç noktalar: `GET /api/courses/{id}/assignments`, `POST /api/courses/{id}/assignments/{proje|odev}`.
Tablo `assignment_drafts`, `outputs.assignment_draft_id` (migration 0014). Ekran: "Proje ve ödev" sekmesi.

## Davet kredisi ve örnek hafta paylaşımı

`server/app/davet.py`. Her hocanın davet kodu var (`GET /api/me/invite`); `/?davet=KOD` ile gelen hoca girişten sonra `POST /api/me/invite/claim`
ile bağlanır (yalnız henüz hafta hazırlamamış hesap). Davet edilen ilk haftasını hazırlayınca ikisine de 2 kredi (`credit_ledger.reason='davet'`,
davet eden en çok 10 ödül). Paylaşım: `POST/GET /api/courses/{id}/weeks/{w}/share`, `DELETE /api/shares/{token}`; giriş istemeyen
`GET /api/public/share/{token}` haftanın sayfalarını (anlatım notu ve kaynakça olmadan) ve sunum PDF'inin imzalı bağlantısını verir. Ön yüz: `/ornek/:token`.
Tablolar `referrals`, `week_shares`, `app_users.invite_code` (migration 0015).

## Bilgi paketinden profil önerisi

`server/app/bilgi_paketi.py` (iş türü `profil`): Kaynaklar'daki `bilgi_paketi` belgelerini, yoksa profildeki bağlantıyı okur (yalnız https ve
.edu.tr / .edu / hocanın e-posta alan adı; IP, yerel ağ ve 2 MB üstü reddedilir). Sonnet metinde yazanı JSON'a çıkarır, `clean()` alanları
profile uydurur. Sonuç `jobs.result.suggestion`; profile yazılmaz, hoca formda alan alan seçip işler ve kaydeder.
Uç noktalar: `GET/POST /api/courses/{id}/profile/suggest`.

## Syllabus

`app/syllabus.py`, `web/src/pages/Syllabus.tsx`. Model çağrısı yoktur, kredi düşmez; istek içinde hazırlanır (birkaç saniye).

- Veri ders profilinden: ders bilgileri, içerik ve amaç, öğrenme çıktıları (ÖÇ1...), haftalık konular, değerlendirme, ders kitabı ve kaynaklar, akademik dürüstlük notu, profil açıksa yapay zekâ beyanı.
- Tarihler `term_start`'tan haftalık; sınav ve ödev tarihleri ilgili haftanın Not sütununa yazılır. Değerlendirme toplamı yüzde 100 değilse, dönem başlangıcı, öğrenme çıktısı, kredi ya da sınav tarihi eksikse önizlemede uyarı çıkar (üretimi durdurmaz).
- Dil dersin dil düzenine göre (TR, EN ya da TR-EN; iki dilde etiketler "Türkçe / English", içerik iki satır).
- Hoca Belge formatlarında kendi syllabus şablonunu (`asset:`) seçtiyse belge o şablonun üst bilgisi, alt bilgisi ve biçemleriyle kurulur; gövde yeniden yazılır. Şablon açılamazsa standart biçim ve uyarı.
- Çıktı docx + etiketli PDF; sürümler `syllabus_versions` (migration 0017), dosyalar `outputs.syllabus_id`; karar günlüğüne "Syllabus sürüm N" yazılır. Uçlar: `GET /api/courses/{id}/syllabus` (önizleme + son sürüm), `POST /api/courses/{id}/syllabus`.

## Ders başına maliyet (hedef 10 $)

Hedef: bir dersin bütün dönemi (14 hafta × ortalama 1,3 sürüm, vize, final, quiz, ödev) en çok 10 $ model gideri (COURSE_BUDGET_USD).
- Görev başına model ve efor: server/app/llm.py TASKS. Haftanın ilk dili ve sınav soruları Opus 5.5 yüksek efor; İngilizce eşi, düzeltme turları, komutlar, quiz ve ödev Opus orta efor; kör çözüm Sonnet 5.5; olgu kaynağı ve bilgi paketi Sonnet düşük; sunumsuz "çok kolay" denetimi ve video seçimi Haiku 5.5. LLM_TASKS ortam değişkeni (JSON) tabloyu değiştirir.
- Toplu işlem (Message Batches, yarı fiyat): hafta hazırlarken "Bir saat içinde" seçilirse iş her model çağrısında "bekliyor" durumuna geçer, sonuç gelince baştan oynatılır; biten çağrılar llm_results tablosundan okunur (migration 0020). Ders tarihi en az 3 gün sonraysa bu seçenek varsayılandır. Toplu işlem hata verir ya da 24 saati aşarsa çağrı normal yoldan yapılır.
- Ölçüm: her işin usage alanında model başına token ve cost_usd (server/app/maliyet.py). Yönetici: GET /api/admin/costs (ders başına harcanan, haftalık ortalama, dönem tahmini, hedefi aşan ders sayısı). Kalite seti raporu "ders başına dönem tahmini" satırını yazar.
- Tahmin (gerçek ölçüm değil; ilk anahtarlı kalite seti koşusunda doğrulanacak): hafta başına yaklaşık 1,0 $ (anlık) ve 0,5 $ (toplu). Dönem: anlık ~20 $, haftalar toplu ~12 $. 10 $'ın altı için sıradaki adımlar: sınavı da toplu işleme almak ve İngilizce eşlemeyi Sonnet 5.5'te denemek (kalite seti karşılaştırmasıyla).

## Kurulabilen web uygulaması (PWA)

Ön yüz telefona ve bilgisayara uygulama olarak kurulur (web/public/manifest.webmanifest, web/public/sw.js, web/src/components/InstallApp.tsx).
Chrome, Edge ve Android'de üst çubukta "Uygulamayı yükle" çıkar; iPhone/iPad'de Safari "Paylaş > Ana Ekrana Ekle" ipucu bir kez gösterilir.
Service worker yalnız uygulama kabuğunu, adı içeriğe göre değişen dosyaları (assets), tema önizlemelerini ve simgeleri önbelleğe alır; API, Supabase ve indirilen dosyalar önbelleğe girmez. Sayfa gezintisi önce ağdan gelir, ağ yoksa son kabuk açılır.
Simgeler web/public/icons (192, 512, maskable 512, apple-touch 180). netlify.toml sw.js ve manifest için no-cache başlığı verir. Mağaza uygulaması (App Store, Play Store) pilottan sonra.

## Fotoğraf sayfaları ve ortaklık bağlantıları

Haftalar ekranında "Fotoğraf ekle" (server/app/fotograf.py, migration 0019 week_photos, partner_clicks).
Hoca kullanma hakkı olan fotoğrafı yükler (JPEG/PNG/WebP, en çok 15 MB; EXIF ve konum silinir, uzun kenar 2400 px), hangi içerik sayfasından sonra geleceğini, TR/EN başlığını ve kaynak/lisans notunu yazar; hak beyanı zorunlu. Haftada en çok 3 fotoğraf.
Fotoğraf ayrı bir sayfadır: büyük fotoğraf, altında iki dilde başlık. Kaynak ve lisans sayfaya yazılmaz, kayıtta kalır. Üretimde ve "Sunuma işle" ile (fotograf işi, kredisiz) sunuma girer; iki dilli sunumda seçilen sayfanın İngilizce eşinden sonra gelir.
Ortaklık bağlantıları: Adobe Stock, Shutterstock, iStock, Canva (ücretli) ve Unsplash, Pexels, Wikimedia Commons (ücretsiz) haftanın konusuyla aranır. AFFILIATE_ADOBE, AFFILIATE_SHUTTERSTOCK, AFFILIATE_ISTOCK, AFFILIATE_CANVA ortam değişkenleri ortaklık programının yönlendirme şablonunu tutar ("{url}" yerine hedef adres); boşsa doğrudan site adresi verilir. Ekranda ortaklık bildirimi yazılıdır; bağlantılar rel="sponsored". Tıklamalar POST /api/partner-clicks ile sayılır, yönetici GET /api/admin/partner-clicks ile görür.
Uç noktalar: GET/POST /api/courses/{id}/weeks/{w}/photos, POST .../photos/apply, GET /api/photos/{id}/thumb, DELETE /api/photos/{id}.

## Tema galerisi

Ders profilinin Format bölümünde altı hazır tema seçilir (server/app/data/temalar.json, server/app/temalar.py, GET /api/themes).
Tema sunumun, anlatım notunun ve sınav kâğıdının rengini, başlık ve gövde yazı tiplerini ve sayfa düzenini (çizgi ya da solda renkli şerit + renkli kapak bandı) verir.
"Otomatik" (varsayılan) kurum formatındaki rengi kullanır, yoksa Klasik tema. Seçilen tema kurum rengini geçersiz kılar; renk yine erisilebilirlik.safe_accent'ten geçer.
Yazı tipleri Office'te bulunan ve sunucuda ölçü eşi olan ailelerdir (Calibri=Carlito, Cambria=Caladea, Arial=Liberation Sans).
Araç kutusu ders.json "theme" alanından font_head, font_body ve style okur (render2, notes2, exam_paper).
Önizleme görselleri web/public/temalar/*.png; temalar değişince `cd server && python -m scripts.tema_onizleme` ile yeniden üretilir.

## Hocanın kendi kuralları

- Ders profilinde "Kendi kurallarınız" bölümü: üç örnek kural (sunum, anlatım notu, sınav) tek tıkla eklenir, hoca kendi kuralını da yazar. Kurallar `profile.rules` listesinde durur (en çok 20 kural, kural başına 300 karakter).
- `profile.rules_block()` kuralları haftalık sunum ve anlatım notu (`prompts.build_writer`), sınav ve quiz (`sinav_prompts.build_writer`) ve proje/ödev (`odev.build_user`) talimatlarına ekler. Dosya biçimi ve olgu doğruluğu kuralları önce gelir; çıktıyla ilgisi olmayan kural atlanır.
- Kurallar kaydedildikten sonraki üretimlere uygulanır; önceki haftalar yeniden hazırlanınca değişir.

## Ortak kural havuzu (K-013)

Hocaların kuralları, açık rızayla, adsız ve kategorilere ayrılmış olarak bir havuzda toplanır; sık kullanılanlar başka hocalara öneri olur (`server/app/kural_havuzu.py`, migration 0021).

- **Rıza**: hesap düzeyinde, varsayılan kapalı (`app_users.rule_share_consent_at`, `PUT /api/me/rule-share`). Hesap ve ders profilinde aynı kutu. Rıza geri alınınca hocanın katkıları silinir; başka katkısı kalmayan kural havuzdan çıkar.
- **Eşleme**: ders açılınca, kuralları değişince ya da ders silinince `sync_user` hocanın bütün derslerindeki kuralları havuzla eşler. Aynı ya da çok benzer kural (kelime kümesi benzerliği ≥ 0,8) yeni satır açmaz, katkı sayısını artırır. Hoca kuralı silince katkısı düşer.
- **Birinci süzgeç (kural tabanlı, `screen`)**: kişisel bilgi (e-posta, telefon, T.C. kimlik no, bağlantı, unvanla ad, "X Bey/Hanım"), kuruma özel bilgi (üniversite/fakülte adı, "bölümümüz", ders kodu, kurum form kodu, üniversite kısaltması), K-001'e aykırı dil (devlet/mevzuat sözcüğüyle birlikte "engel, sorun, yük, yetersiz, ağır, pahalı, eleştir…") ve model talimatını değiştirme girişimi. Bu kurallar havuza **hiç yazılmaz**.
- **İkinci süzgeç (model, işçi)**: bekleyen kurallar 40'ar ya da en geç 10 dakikada bir tek çağrıda ucuz modelle (`kural_inceleme`, Haiku) incelenir; alan ve kategori atanır. Kişisel/kurumsal bulunan kural silinir; K-001 ya da biçim gerekçesiyle ayıklanan kural `ayiklandi` olur ve tekrar incelenmez.
- **Kategoriler**: alan (genel, sunum, anlatım notu, sınav, quiz, ödev) × konu (örnek ve bağlam, kaynak ve olgu, dil ve üslup, yapı ve tekrar, soru ve etkileşim, ölçme ve zorluk, erişilebilirlik, görsel). Katkıda kurum değil, dersin geniş alanı (mühendislik, sağlık, denizcilik …) tutulur; öneriler aynı alandaki hocaların kurallarını öne alır.
- **Öneri eşiği**: bir hoca kuralı en az 3 ayrı hocada görülmeden kimseye gösterilmez (`K_MIN`). Havuz boşken `server/app/data/kural_havuzu.json`'daki 33 derleme kural önerilir (açılışta yüklenir; yöneticinin gizlediğine dokunmaz).
- **Ekran**: profilde "Kendi kurallarınız" bölümü kategori düğmeleriyle havuz önerilerini gösterir (`GET /api/courses/{id}/rule-suggestions`); "Ekle" sayacı `POST /api/rule-pool/{id}/adopted` (kimlik tutulmaz).
- **Algoritmayı geliştirme**: `GET /api/admin/rule-pool` her kuralın hoca sayısını, alanlara dağılımını, eklenme sayısını ve 25+ hocadaki kurallar için "varsayılana aday" bayrağını verir; `PATCH /api/admin/rule-pool/{id}` gizler, kategori ya da metni düzeltir. Aday kural, karar günlüğüne yeni numarayla yazılarak varsayılan talimata alınır (kendiliğinden alınmaz).

## Ortak içerik kuralları (K-002 … K-010)

Bütün derslerde geçerli yazım ve çıktı kuralları `docs/karar-gunlugu.md` içinde numaralıdır: ay adları ve özel adlar (K-002, otomatik denetimde de), blok sonu ve genelleme (K-003), doğru ad (K-004), tek başlıklı fotoğraf sayfası (K-005), küçük PDF (K-006: gömülü fotoğraf 1150 piksel, JPEG 72), "Kalıbı kaldır" komutuyla bütün haftalarda tarama (K-007), cümle içi virgül (K-008), iki noktadan sonra tam cümlede büyük harf (K-009, otomatik denetimde de), bir şey söylemeyen "ayırmaktadır" cümlesi yazılmaz (K-010).

## Hazır komutlar

Haftalar ve Sınavlar ekranında her hazır sürümün altında "Hazır komutlar" açılır (server/app/komutlar.py, migration 0018 command_runs).
Hafta komutları: Sadeleştir, Güçlendir, Rakamları güncelle, Çözümlü örnek ekle (seçilen sayfa); AI izlerini sil, Netleştir, Çeviri kokusunu gider, Terimleri aç (bütün hafta).
Sınav komutları: Soruyu kolaylaştır, Soruyu yenile (3 seçenek, hoca birini seçer), Çeldiricileri denetle, Kör çözüm raporu (yalnız rapor).
Akış: POST .../weeks/{w}/commands ya da .../exams/{V|F}/commands "komut" işini kuyruğa alır; işçi önce ilk dili yeniden yazar, ikinci dili ve anlatım notunu aynı turda eşler, sonucu önizleme olarak kaydeder.
Ekran eski ve yeni sayfayı yan yana, değişen satırları işaretli gösterir; "Uygula" (POST /api/commands/{id}/apply) yeni sürümü hazırlar (hafta işine md verilir, yazım adımı atlanır; sınavda komut_sinav işi kitapçıkları yeniden dizer). "Vazgeç" metni değiştirmez.
Her komut command_runs tablosunda kalır (karar günlüğü). Komutlar kredi düşmez. Uygulama anında hafta yeniden hazırlanmışsa 409 döner.

## Kalite değerlendirme seti

`server/evals/`: dokuz alandan (denizcilik, lojistik, turizm, işletme, hukuk, mühendislik, sağlık, iktisat, eğitim) örnek ders; her birinde ders profili, bir kaynak notu, değerlendirilecek haftalar ve dördünde vize. Toplam 13 hafta, 4 sınav.

```bash
cd server
LLM_FAKE=1 DATABASE_URL=<deneme veritabanı> python -m evals.run          # boru hattı, ücretsiz
DATABASE_URL=<deneme veritabanı> python -m evals.run                      # gerçek model, ~12-18 $
python -m evals.run --only isl301,ikt101 --no-exam                         # alt küme (tabanla karşılaştırılmaz)
python -m evals.run --save-baseline                                        # bu koşuyu taban yap
```

Ölçütler (`evals/run.py` RULES): hafta başarı oranı, hafta başına kalan denetim bulgusu ve doğrulanacak olgu, olguların kaynakta bulunma oranı, yasak kalıp sayısı, 30 kelimeyi aşan cümle oranı, etiketli PDF oranı, sınav başarı oranı, kör çözüm doğru oranı, incelenecek soru, zorluk hedefinden sapma, hafta başına gider. Koşu `evals/out/<zaman>/report.md` ve `report.json` yazar; bir ölçüt tabandan (`baseline.json`, sahte modelde `baseline_fake.json`) toleransın ötesinde kötüleşirse çıkış kodu 1'dir. Komut ya da model değişikliğinden önce ve sonra koşulur. Gerçek model tabanı ilk anahtarlı koşuda `--save-baseline` ile yazılır.

## Haftanın kaynakları ve yüzdeleri

Hazırla panelinde "Bu haftanın kaynakları" listesi (`app/kaynak_plani.py`, `web/src/components/WeekSources.tsx`):

- Haftaya bağlı ya da bütün haftalara açık her hazır kaynak (kitap, makale, tez, söyleşi, rapor, mevzuat, eski sunum, diğer) varsayılan olarak seçili gelir. Bilgi paketi ve eski syllabus listede yoktur; onlar dersin çerçevesidir.
- Varsayılan yüzde: kaynağın ağırlığı = (haftaya bağlıysa 2, değilse 1) × (1 + konuyla eşleşen parça sayısı/10, en çok 3 kat). Yüzdeler 5'in katı, toplam 100 (kaynak sayısı 20'yi aşarsa 1'in katı).
- Hoca işareti kaldırırsa kaynak aramaya girmez. Yüzdeyi değiştirdiği kaynak "sabit" olur; kalan pay seçili ve sabit olmayan kaynaklara ağırlıklarıyla dağılır. "Otomatik seçime dön" planı siler.
- Plan `week_source_plan` tablosunda haftaya bağlı tutulur (migration 0016), sonraki sürümlerde de geçerlidir. Uçlar: `GET/PUT/DELETE /api/courses/{id}/weeks/{w}/sources`. Hatalar: "En az bir kaynak seçili olmalı.", "Kaynak oranlarının toplamı 100 olmalı." (422).
- Üretimde `rag.search(..., shares=)` bütçeyi (60.000 karakter) yüzdelere böler: önce konuyla eşleşen parçalar, pay dolmazsa kaynağın baştan parçaları; bir kaynak payını dolduramazsa artan bütçe öteki kaynaklara geçer. İndeksi bitmemiş kaynakta eski yol payı kadar keser.
- Gerçekleşen pay `week_drafts.source_mix` alanında ([{source_id, filename, kind, planned, used}]); hafta satırında "Kaynak kullanımı" olarak görünür, plandan 5 puandan çok saparsa plan yüzdesi yanında yazılır.

## Erişilebilir çıktılar

Bütün PDF'ler (sunum, anlatım notu, sınav, quiz, ödev) `Workspace.soffice_pdf` üzerinden üretilir ve `app/erisilebilirlik.py` şu adımları uygular:

- Dönüştürmeden önce pptx ve docx dosyasına eksik alt metin yazılır (görselin altındaki "Şekil" başlığı, yoksa sayfa başlığı; video küçük resmi "YouTube video: başlık"). Belge dili `tr-TR`, yalnız İngilizce çıktıda `en-GB`.
- LibreOffice etiketli PDF üretir (`UseTaggedPDF`, `PDFUACompliance`, yer imleri); pikepdf katalog dilini ve başlığın pencere adında gösterilmesini yazar.
- Kurum rengi beyaz zeminde 4,5:1 kontrastı (WCAG 2.2 AA) tutmuyorsa ton korunarak koyulaştırılır; karar kaydına "kurum rengi okunurluk için koyulaştırıldı" yazılır.
- Hafta sonucunda `a11y` alanı: etiketli PDF sayısı, belge dili, eklenen alt metin, kontrast oranı.

## Kaynakların yeri

Ders profilinde ve hafta üretiminde `refs_placement`: `son_sayfa` (varsayılan, Otomatik), `sayfa_alti` (sayfanın `source:` alanı altta kısa atıf olarak basılır), `gizli`. Seçim ne olursa olsun kaynakça anlatım notunun sonunda yer alır; "Doğrulanacaklar" listesi sunuma hiç basılmaz.

## Yazılı sorular ve serbest sayılar

- Sınavda çoktan seçmeli (0, 8-40) ve yazılı (0-10) soru sayısı ayrı seçilir. Yazılı soruların puanı: yalnız yazılı sınavda 100 eşit bölünür; karma sınavda soru başına 10, toplam en çok 50. Kalan puan çoktan seçmeli sorulara eşit dağılır.
- Yazılı soru için model kök, örnek cevap ve 2-5 ölçütlü rubrik yazar (`sinav_prompts.OPEN_WRITER`); öğrenci kitapçığında cevap alanı, cevap anahtarında örnek cevap ve rubrik tablosu basılır. Rev01 kapağında DÖÇ tablosunun son sütunu yazılı sorulara ayrılır. Migration `0005_yazili_sorular.sql`.
- Haftalık slayt sayısı hazır seçeneklerin (6/10/12/20/24) dışında 4-40 arası serbest girilebilir (artı/eksi düğmesi).

## Plan, kota ve kredi (ödemesiz)

- Planlar `server/app/kota.py` içinde: `tek` (1 aktif ders), `uc` (3), `kurum` (sınırsız). Varsayılan plan `DEFAULT_PLAN` ortam değişkeninden (yoksa `tek`).
- Dahil kullanım (ders başına): her hafta 2 sürüm, vize ve final 2'şer sürüm, 200 MB kaynak. Aşım kredi düşer: hafta sürümü 1, sınav sürümü 2, her başlayan 50 MB 1 kredi. Defter `credit_ledger`.
- Arşivlenen ders kotadan düşer; üretim yapılmışsa ay sonuna kadar yer tutar (ders değiştirerek kota paylaşımını önler).
- Ders kodu doğrulama: kurum ders listesi (`course_catalog`) ya da "Ders bilgi paketi" türünde yüklenen belgede ders kodunun geçmesi. Doğrulanmamış derste en çok 2 hafta hazırlanır, sınav kapalıdır.
- Kayıtlı bölüm dışındaki ders için hoca onayı (`outside_dept_ok`) istenir.
- Ödeme altyapısı gelene kadar yönetici plan ve kredi verir: `POST /api/admin/credits {"email", "plan"?, "delta"?, "note"?}` (yönetici `ADMIN_EMAILS`).
- Migration `0006_kota_kredi.sql`.

## Pilot ölçümü

- Pilotta (Bahar 2027) `render.yaml` API servisine `DEFAULT_PLAN=kurum` koyar; satışa geçince değiştirilir.
- Hoca her hafta ve sınav sürümünün altında "elle ne kadar sürerdi" ve "düzeltmek ne kadar sürdü" bildirir (`time_feedback`, `POST /api/feedback`). Kazanılan süre Hesabım'da, bütün hocaların raporu `GET /api/admin/pilot`'ta. Migration `0007_pilot_olcum.sql`.

## Kaynak indeksi (RAG, 1. adım)

- Kaynak yüklenince metni çıkarılır ve `index_status='bekliyor'` olur. İşçi sıradaki üretimden önce kaynağı ~700 tokenlık parçalara böler (sayfa aralığı korunur) ve Postgres tam metin indeksine (Türkçe + İngilizce) yazar. Her kaynak bir kez indekslenir; toptan ön indeksleme yoktur. Eski kaynaklar işçi açılınca kendiliğinden indekslenir.
- Haftalık üretimde haftanın konusu (profil + hocanın talimatı) ile arama yapılır; modele yalnız uyan parçalar ve haftaya işaretli kaynakların ilk parçaları gider (üst sınır 60.000 karakter; eski yol 160.000). İndeksi bitmemiş kaynak eski yolla, dosyanın başından eklenir.
- Gömme (Voyage) + pgvector ile anlamsal arama sonraki adımdır; aynı `source_chunks` tablosuna sütun olarak eklenir.

## Kurulum denetimi

`GET /api/health?detay=1` kurulumun eksiklerini listeler (yalnız var/yok, değer göstermez): Supabase adresi ve gizli anahtarı, ön yüz adresi (CORS), yönetici e-postası, işçinin çalışıp çalışmadığı ve model anahtarının girilip girilmediği. İşçi 30 saniyede bir `worker_heartbeat` satırını günceller.

## Sunumlara video

- Haftalık üretimde sistem haftanın konusuyla YouTube'da arar (YouTube Data API v3, `YOUTUBE_API_KEY`; gömülebilir, güvenli arama, 2-40 dakika). Adaylardan konuya gerçekten uyanı Sonnet 5.5 düşük çabayla seçer (yoksa "0"); seçilen video terimler sayfasından önce "Video" sayfası olarak girer: küçük resim + tıklanabilir bağlantı. Video indirilmez.
- Hoca Haftalar ekranında videoyu kaldırır, önerilerden başkasını seçer ya da kendi YouTube bağlantısını verir (haftada en çok 3). "Sunuma işle" son sürümün pptx ve pdf'ini model çağrısı ve kredi olmadan yeniler (iş türü `video`). Hoca kaldırdıysa sistem o haftaya yeniden video eklemez (`video_optout`).
- Arama sonuçları 7 gün önbellekte (`video_suggestions`); API kotası günde 10.000 birim, arama 100 birim. Anahtar yoksa öneri kapalıdır, hoca yine bağlantı ekleyebilir.
