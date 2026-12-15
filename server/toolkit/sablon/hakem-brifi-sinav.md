# Sınav öğeleri hakem brifi (şablon; DİY 402 karar 174/178'den)

Bağımsız hakemsin; hiçbir dosyayı düzenleme, yalnız bulgu yaz. Öğeler `src/exam/items/Wnn.json` ("V" vize, "F" final; doğru seçenek ilk sırada; `basis_tr/en` = "Wnn/k", k slayt dizini, 1 kapak, 2 Giriş, 3 ilk içerik sayfası; `stem`, `options`, `why`, `key_terms`). Slaytlar `out2/json_tr/Wnn.json` ve `out2/json/Wnn.json` ("slides" listesi, her birinde "title" ve "visible"; dizin = basis − 1). Derlenmiş kâğıt `out/exam/paper/…docx`. Ölçüt: skill'in sınav bölümü.

Her öğeyi TR ve EN için denetle ve yalnız gerçek sorunları, öğe kimliği, sorun ve somut düzeltme metniyle (alıntı) yaz:
1. Dayanak slaytla olgu uyumu: kökteki ve doğru seçenekteki her olgu, rakam ve terim o slaytta (ya da çözümlü örnekten türetilebilir); çeldiriciler slayta göre yanlış; savunulabilir ikinci cevap var mı.
2. Açıklık: tek ve doğrudan soru; çift soru, tuzak, konuşma kalıbı yok; TR -maktadır dili, EN doğal.
3. Seçenekler: dört kısa, paralel, homojen, aynı hâl ekinde; "hiçbiri/hepsi" yok; tam zıt çift yok; doğru seçenek uzunluk, ayrıntı, dil bilgisi ya da kökten türeyen tek rakamla sivrilmez; mutlak sözcük yok.
4. Bağımsızlık: bir öğe başkasının cevabını vermez (haftalar arası da); iki öğe aynı olguyu ya da mekanizmayı ölçmez.
5. AI izi ve dolgu: "bu yüzden", "yani", "çünkü" zinciri, retorik karşıtlık, belirsiz sözcük, dolgu giriş cümlesi, cevabı veren açılış cümlesi.
6. Zorluk: her öğe için kolay/orta/zor (hedef 20/60/20); kökten tek başına cevaplanan öğe var mı (bütün rakamlar kökteyse aritmetiğe iner).
7. TR-EN eşdeğerliği: aynı olgular, aynı doğru seçenek.
8. Tarafsızlık (karar günlüğü K-001): kök, seçenek ya da gerekçe devlet, kamu kurumu, idari işlem, resmî karar, mahkeme kararı, yönetmelik ya da kanunu eleştiriyorsa; "engel, sorun, yük, yetersiz, ağır, pahalı" gibi değer yüklü anlatım varsa; mevzuat ne söylediği, kimin yetkili olduğu ve yürürlükteki rakam ve tarihi dışında değerlendiriliyorsa bulgudur.
9. Türkçe yazım ve noktalama (karar günlüğü K-011, docs/turkce-yazim-kurallari.md): kök, seçenek, cevap anahtarı ve gerekçede TDK yazımına aykırı biçim bulgudur: kesme işareti (özel ad, kısaltma ve sayıya gelen ek kesmeyle; kurum adına gelen ek kesmesiz), bağlaç "de/da", "ki" ve soru eki "mi"nin ayrı yazılması, birleşik sözcük (birçok, hiçbir, her şey, ya da), düzeltme işareti (hâlâ, dâhil, resmî), "ve, veya, ya da" önünde virgül, iki noktadan sonra tam cümlenin büyük harfle başlaması (K-009), ay adlarının büyük harfle yazılması (K-002), özne-yüklem ve çatı uyumu. Seçeneklerin aynı yazım biçimini taşıması da denetlenir.
Öğe öğe numaralı liste, sonunda bir paragraf genel yargı.
