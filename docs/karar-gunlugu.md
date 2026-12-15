# Karar günlüğü

Ürünün içerik ve üretim kuralları için verilen kararlar. Her karar numaralıdır; kod ve model talimatları karar numarasına gönderme yapar.
Yeni karar en alta eklenir; değişen karar silinmez, yeni numarayla güncellenir ve eskisine "yerine K-00N geçti" yazılır.

## K-001 · Tarafsız anlatım: devlet, mevzuat ve idari işlem (2026-12-15, Hakan)

Sunum, not, özet, sınav ve belgelerde devlet, kamu kurumu, idari işlem, resmî karar, mahkeme kararı, yönetmelik ve kanun eleştirilmez. "Engel, sorun, yük, yetersiz, ağır, pahalı" gibi değer yüklü anlatım yazılmaz. Mevzuat ve idari işlem yalnız ne söylediği, kimin yetkili olduğu ve yürürlükteki rakam ve tarihiyle tarafsız olgu olarak verilir. Bedelin zamanla artması ya da indirilmesi değerlendirme niyeti taşıyorsa yazılmaz. İlerleme-engel karşılaştırması gerekirse yalnız piyasa, talep ve işletme olgularıyla kurulur.

Uygulandığı yerler:
- `server/app/prompts.py` → `TARAFSIZ_ANLATIM`: haftalık sunum, anlatım notu, çalışma özeti, İngilizce eş ve hazır komutlar (sistem talimatı `SYSTEM`).
- `server/app/sinav_prompts.py` → `WRITER`: vize, final, quiz soruları ve sınav komutları.
- `server/app/odev.py` → `SYSTEM`: proje ve ödev metni.
- `server/toolkit/sablon/hakem-brifi-hafta.md` (kural 5) ve `hakem-brifi-sinav.md` (kural 8): denetimde ihlal bulgu sayılır.

## K-002 · Ay adları ve özel adlar (2026-12-15, Hakan)

Ay adları ve özel adlar her zaman büyük harfle yazılır; ek kesme işaretiyle ayrılır: Temmuz-Ağustos, Ağustos'ta, Mayıs'tan, Mart'a.

Uygulandığı yerler: `prompts.ORTAK_YAZIM` (sunum, not, özet, İngilizce eş, hazır komutlar), `sinav_prompts.WRITER` ve `OPEN_WRITER`, `odev.SYSTEM`; otomatik denetim `toolkit/build2/check2.py` (`month_findings`: eki kesmesiz ay adı; sayı ya da başka ay yanında küçük harfli ay adı). Denetim bulgusu düzeltme turuna girer.

## K-003 · Blok sonu ve genelleme (2026-12-15, Hakan)

Bir bloğun son cümlesi sonuç taşır; sonuç önceki rakam ve olgudan çıkar. Kuralı her özneye genelleyen cümle ("şunu karıştıran şunu sanmaktadır") yazılmaz; genel bir ihtimal gerekiyorsa "sanabilir" kipi kullanılır. Cümleler akışta, okunabilir ve nettir.

Uygulandığı yerler: `prompts.RULES` (DİL), `prompts.ORTAK_YAZIM`; hakem brifi kural 6.

## K-004 · Doğru ad (2026-12-15, Hakan)

Konu ne ise o yazılır; üst alanın, komşu alanın ya da genel sektörün adı onun yerine geçmez (ör. yat siparişi ve satışı "yat piyasası"dır; konut satışı "konut piyasası"dır).

Uygulandığı yerler: `prompts.ORTAK_YAZIM` ve onu kullanan bütün talimatlar; hakem brifi kural 6.

## K-005 · Fotoğraf sayfaları (2026-12-15, Hakan)

Her fotoğraf kendi sayfasında, büyük ve tek başlıkla (iki dilli sunumda "TR başlık / EN title") yer alır. Fotoğraf iki dilde tekrarlanmaz. Altına başka not yazılmaz: fotoğrafçı, takma ad, lisans ve site adı yoktur; bunlar yalnız kaynak kaydında (`week_photos.source_note`) tutulur.

Uygulandığı yer: `server/app/fotograf.py` (`caption_line`, `apply`).

## K-006 · Küçük PDF (2026-12-15, Hakan)

Gömülü fotoğraflar yeniden kodlanır: uzun kenar 1150 piksel, JPEG kalite 72. Hedef sayfa başına yaklaşık 50 KB.

Uygulandığı yerler: `fotograf.embed_copy` (sunuma giren kopya; yüklenen asıl dosya değişmez), `erisilebilirlik.pdf_filter` (sunum PDF'inde JPEG kalite 72, 150 dpi üstü küçültülür). Deneme: 3 sayfalık, tam sayfa fotoğraflı deste eski ayarla 1,0 MB, yeni ayarla 63 KB.

## K-007 · Düzeltme turunda tarama (2026-12-15, Hakan)

Hoca bir kalıbı reddederse kalıp bütün haftalarda aranır; yalnız istenen hafta düzeltilir, kalıbın geçtiği öteki haftalar sonraki tur için kayda geçer.

Uygulandığı yerler: hazır komut "Kalıbı kaldır" (`komutlar.COMMANDS["kalip_kaldir"]`, `pattern_hits`, `other_weeks_note`); önizlemede öteki haftalar listelenir, uygulanınca kayıt hafta sürümünün talimatına ve karar günlüğüne yazılır.

## K-008 · Cümle içi virgül (2026-12-15, Hakan)

Özne ile yüklemin arasına giren belirteç ya da nesne öbeği okumayı zorlaştırıyorsa özneden sonra virgül konur; özneden sonraki ad özneyle tamlama gibi okunabiliyorsa virgül zorunludur. Doğrusu: "Marina, fiyatı 8 hafta sonu gecesinde 180 euroya çıkarmakta, 23 hafta içi gecesinde 140 euroya indirmektedir." Virgülsüz "Marina fiyatı …" tamlama olarak ("marinanın fiyatı") okunur.

Uygulandığı yerler: `prompts.ORTAK_YAZIM` ve onu kullanan bütün talimatlar (sunum, not, özet, sınav, ödev, hazır komutlar); hakem brifi kural 6.

## K-009 · İki noktadan sonra büyük harf (2026-12-15, Hakan)

İki noktadan sonra tam bir cümle geliyorsa cümle büyük harfle başlar. Yanlış: "Dalgakıran aşamalı yapılamamaktadır: dalgakıran bütün havuzu bir kerede korumaktadır." Doğru: "… yapılamamaktadır: Dalgakıran bütün havuzu bir kerede korumaktadır." Sunum, anlatım notu, özet ve belgelerin hepsinde geçerlidir.

Uygulandığı yerler: `prompts.ORTAK_YAZIM` ve onu kullanan bütün talimatlar; otomatik denetim `check2.py` (`colon_findings`: iki noktadan sonra küçük harfle başlayan, yüklemle biten en az dört kelimelik cümle bulgu olur).

## K-010 · Anlamsız "ayırmaktadır" cümlesi (2026-12-15, Hakan)

İki kavramı yan yana koyan "X'i Y'den ayırmaktadır" cümlesi bir şey söylemiyorsa yazılmaz; yerine ne yapıldığı yazılır. Örnek: "Yatırımcı geri alınamayan harcamayı baştan yapmakta, ertelenebilen harcamayı talep geldikçe yapmaktadır."

Uygulandığı yerler: `prompts.ORTAK_YAZIM`; hakem brifi kural 6.

## K-011 · Türkçe yazım ve noktalama seti (2026-12-15, Hakan)

Uygulamanın ürettiği bütün Türkçe metinler TDK Yazım Kılavuzu'na göre yazılır. Hakan'ın yazım kararları (K-002, K-003, K-004, K-008, K-009, K-010) bu setin parçasıdır ve TDK'den ayrıldıkları yerde geçerlidir. Set 37 kuraldan ve sık yanlış yazılan sözcükler listesinden oluşur; kategoriler: büyük harf, kesme işareti, bitişik ve ayrı yazım, sayılar, kısaltmalar, noktalama, sözcük yazımı, anlatım. Kuralların tam listesi `docs/turkce-yazim-kurallari.md`.

Uygulandığı yerler: tek kaynak `server/app/data/turkce_yazim.json`; model talimatı `prompts.TURKCE_YAZIM` (`prompts.SYSTEM`, `sinav_prompts.WRITER` ve `OPEN_WRITER`, `odev.SYSTEM`); otomatik denetim `toolkit/build2/check2.py` (`yazim_findings`: sık yanlışlar, dil adının küçük harfi, kurum adında kesme, sayıya gelen ekte kesme, sıra sayısı, noktalamadan önce boşluk, sıralamada "ve" önünde virgül, uzun çizgi, parantezden sonra ek); hakem brifi hafta kural 7, sınav kural 9.

## K-012 · Akademik yazım ve atıf seti (2026-12-15, Hakan)

Uygulamanın ürettiği Türkçe metinlerde akademik yazım ve atıf kuralları uygulanır: slaytta, özette, sınavda, ödevde ve syllabus'ta birinci tekil şahıs yazılmaz (anlatım notu hocanın konuşmasıdır, dışındadır); terim ve kısaltma bütün haftalarda aynı kalır; kurum yazarın ilk atfında köşeli parantezli kısaltma verilir; birimler SI sembolüyle yazılır; kuramın fikri anlatılınca da kaynağı kaynakçada kalır; ikincil kaynak "aktaran" ile verilir; Türkçe atıfta "ve" ve "vd." kullanılır; tablo ve şekil yalnız parantezle anılır; metinde kişisel veri yer almaz. Yapay zekâ kullanım beyanı (G1) uygulamada zaten var (`profile.ai_statement`). Kuralların listesi `docs/akademik-yazim-kurallari.md`; 40 kurallık araştırma ve kaynakları: https://claude.ai/artifact/F3SKTmpcnxuRFT8kGY9tVA.

Uygulandığı yerler: tek kaynak `server/app/data/akademik_yazim.json`; model talimatı `prompts.AKADEMIK_YAZIM` (`prompts.SYSTEM`, `sinav_prompts.WRITER` ve `OPEN_WRITER`, `odev.SYSTEM`); `prompts.RULES` kuram maddesine "fikrin kaynağı kaynakçada kalır" eki; otomatik denetim `toolkit/build2/check2.py` (`akademik_findings`: SI birim yazımı, sayıya bitişik birim, slaytta birinci şahıs, Türkçe atıfta "&" ve "et al.", tabloyu betimleyen cümle, bir kısaltmanın iki ayrı açılımı); örnek hafta (`sablon/ornek_hafta_TR.md`, `_EN.md`) tablo ve şekil atıfları parantezli yazıldı; hakem brifi hafta kural 8, sınav kural 10.

## K-013 · Ortak kural havuzu: açık rıza, adsızlık, tarafsızlık (2026-12-15, Hakan)

Hocaların kendi kuralları, sistemi geliştirmek için ortak bir havuzda toplanır. Havuza yalnız hocanın hesabında açık rıza verdiği kurallar girer; rıza varsayılan olarak kapalıdır ve her an geri alınabilir, geri alınınca katkılar silinir. Havuzda hocanın adı, kurumu ve dersi tutulmaz, yalnız dersin geniş alanı tutulur. Kişisel bilgi (ad, e-posta, telefon, kimlik no, bağlantı) ya da kuruma özel bilgi (üniversite, fakülte, bölüm, ders kodu, kurum formu) içeren kural havuza alınmaz. K-001'e aykırı kural ve temel yazım kurallarıyla (K-002 sonrası) çelişen kural havuza alınmaz. Bir kural en az üç ayrı hocada görülmeden başka hocalara önerilmez. Çok yaygın kurallar kendiliğinden varsayılan talimata girmez; karar günlüğüne yeni numarayla yazılarak alınır.

Uygulandığı yerler:
- `server/app/kural_havuzu.py` → `screen` (kural tabanlı süzgeç), `REVIEW_SYSTEM` (model süzgeci), `K_MIN`, `sync_user`, `set_consent`.
- `supabase/migrations/0021_kural_havuzu.sql`: `rule_pool`, `rule_pool_contrib`, `app_users.rule_share_consent_at`.
- `server/app/data/kural_havuzu.json`: başlangıç derlemesi; her kural K-001 ile uyumludur (`tests/test_kural_havuzu.py::test_seed_is_neutral`).
