# Türkçe yazım ve noktalama kuralları

Ders Paketi'nin ürettiği bütün Türkçe metinlerde (sunum, anlatım notu, çalışma özeti, sınav, cevap anahtarı, ödev, syllabus ve belgeler) geçerli yazım kuralları. Karar günlüğü **K-011** (2026-12-15, Hakan). Dayanak TDK Yazım Kılavuzu'dur; Hakan'ın kararları (K-002 … K-010) TDK'den ayrıldığı yerde geçerlidir.

- **Tek kaynak:** `server/app/data/turkce_yazim.json`. Bu sayfa o dosyanın okunur hâlidir; kural eklenirken ya da değiştirilirken önce JSON değişir, sonra bu sayfa ve karar günlüğü.
- **Model talimatı:** `prompts.TURKCE_YAZIM` JSON'daki `talimat: true` kurallardan kurulur ve haftalık sunum, not, özet, hazır komutlar (`prompts.SYSTEM`), sınav (`sinav_prompts.WRITER`, `OPEN_WRITER`) ve ödev (`odev.SYSTEM`) talimatlarına girer. `talimat: false` olanlar `ORTAK_YAZIM` ya da `RULES` içinde zaten vardır.
- **Otomatik denetim:** `toolkit/build2/check2.py` → `yazim_findings` ("Denetim" sütunu dolu kurallar). Bulgu "yazım (K-011)" diye yazılır ve düzeltme turuna girer.
- **Hakem:** `hakem-brifi-hafta.md` kural 7, `hakem-brifi-sinav.md` kural 9.
- **Hocanın kendi kuralları** (profil kuralları) bu setin üstüne eklenir; hoca bir kuralı değiştirirse kendi dersinde onunki geçerlidir.


## Büyük harf

| No | Kural | Doğru | Yanlış | Kaynak | Denetim |
|---|---|---|---|---|---|
| Y-01 | Cümle büyük harfle başlar. İki noktadan sonra tam bir cümle geliyorsa o cümle de büyük harfle başlar; liste ya da öbek gelirse küçük harfle sürer. | Dalgakıran aşamalı yapılamamaktadır: Dalgakıran bütün havuzu bir kerede korumaktadır. | … yapılamamaktadır: dalgakıran bütün havuzu … | TDK; Hakan K-009 | colon_findings |
| Y-02 | Ay adları her zaman büyük harfle yazılır. Gün adları belirli bir tarih bildiriyorsa büyük harfle başlar. | Temmuz-Ağustos; 15 Ağustos 2026 Cumartesi; her cumartesi | 15 ağustos 2026 | Hakan K-002 (TDK'de ay adı yalnız tarih bildirirken büyük yazılır; ürün her zaman büyük yazar) | month_findings |
| Y-03 | Kişi, yer, kurum, kuruluş, kanun, yönetmelik, eser, dil ve millet adlarının her sözcüğü büyük harfle başlar. Bu adların içindeki "ve", "ile", "ya da" küçük yazılır. | Türk Ticaret Kanunu; Kültür ve Turizm Bakanlığı; Marmara Denizi; Türkçe; İngilizce | Türk ticaret kanunu; ingilizce | TDK; Hakan K-002 | sik_yanlislar |
| Y-04 | Unvan, özel adla birlikte büyük harfle yazılır; özel ad olmadan küçük yazılır. | Prof. Dr. Ayşe Yılmaz; dersi bir profesör vermektedir. | prof. dr. Ayşe Yılmaz | TDK | hakem |
| Y-05 | Yön adı özel adın parçasıysa büyük, yalnız yön bildiriyorsa küçük yazılır. | Doğu Akdeniz piyasası; Bodrum'un güneyi | doğu Akdeniz; Bodrum'un Güneyi | TDK | hakem |

## Kesme işareti

| No | Kural | Doğru | Yanlış | Kaynak | Denetim |
|---|---|---|---|---|---|
| Y-06 | Özel adlara gelen çekim ekleri kesme işaretiyle ayrılır. Ay adına gelen ek de kesmeyle ayrılır. | İzmir'de; Türkiye'nin; Ağustos'ta; Mayıs'tan | İzmirde; Ağustosta | TDK; Hakan K-002 | month_findings |
| Y-07 | Kurum, kuruluş, kurul, bakanlık, üniversite, şirket ve iş yeri adlarına gelen ekler kesmeyle ayrılmaz. Kanun, yönetmelik ve yer adlarında kesme kalır. | Rekabet Kurumunun; Piri Reis Üniversitesine; Türk Ticaret Kanunu'na | Rekabet Kurumu'nun; Ticaret Bakanlığı'na | TDK | kurum_kesme |
| Y-08 | Kısaltmalara gelen ekler kesmeyle ayrılır ve kısaltmanın okunuşuna uyar. | TÜİK'in; AB'ye; TDK'nin; 5 km'den | TÜİKin; AB'ne; TDK'nın | TDK | hakem |
| Y-09 | Rakamla yazılan sayılara gelen ekler kesmeyle ayrılır ve sayının okunuşuna uyar. | 2026'da; 1980'lerde; 15'i; yüzde 40'ı | 2026da; 1980lerde; 2026'de | TDK | sayi_eki |
| Y-10 | Yapım eki alan özel ad ve özel addan türeyen sözcük kesmesiz yazılır; tırnak içindeki söze gelen ek de kesmesizdir. | Türkçe; İzmirli; Avrupalı; "yat piyasası"dır | İzmir'li; Avrupa'lı | TDK | hakem |

## Bitişik ve ayrı yazım

| No | Kural | Doğru | Yanlış | Kaynak | Denetim |
|---|---|---|---|---|---|
| Y-11 | Bağlaç olan "de/da" ayrı yazılır; bulunma eki "-de/-da/-te/-ta" bitişik yazılır. Bağlaç ünlü uyumuna uyar, "te/ta" olmaz. | Marina da kış aylarında açıktır; marinada | Marinada kış aylarında açıktır ("marina da" anlamında); işletme'de | TDK | hakem |
| Y-12 | Bağlaç olan "ki" ayrı yazılır; ilgi eki "-ki" bitişik yazılır. Kalıplaşmış sözcükler bitişiktir: belki, çünkü, hâlbuki, oysaki, sanki, mademki. | Görülmektedir ki talep artmıştır; limandaki tekneler | görülmektedirki; limanda ki tekneler | TDK | hakem |
| Y-13 | Soru eki "mı/mi/mu/mü" ayrı yazılır, ardından gelen ekler ona bitişir. | Talep artmakta mıdır? | artmaktamıdır | TDK | hakem |
| Y-14 | Birleşik sözcükler TDK'deki biçimiyle yazılır. Bitişik: birçok, birkaç, birtakım, herhangi, hiçbir, birbiri, biraz. Ayrı: her şey, bir şey, hiçbir şey, her biri, her gün, her zaman, pek çok, şu an, ya da, yine de, hiç kimse. | birçok işletme; hiçbir şey; ya da | bir çok; hiç bir; herşey; yada | TDK | sik_yanlislar |
| Y-15 | "Etmek, olmak, eylemek" ile kurulan birleşik fiil ses düşmesi ya da türemesi yoksa ayrı, varsa bitişik yazılır. | kabul etmek; hasar görmek; hissetmek; kaybolmak; affetmek | kabuletmek; his etmek; kayıp olmak (yitmek anlamında) | TDK | hakem |

## Sayılar

| No | Kural | Doğru | Yanlış | Kaynak | Denetim |
|---|---|---|---|---|---|
| Y-16 | Büyük sayılarda üçlü gruplar noktayla, ondalık kısım virgülle ayrılır. Ölçü birimi sayıdan sonra boşlukla ve noktasız yazılır. | 1.500.000; 2,66; 25 m; 180 euro; 1.500 TL | 1,500,000; 2.66; 25m; 25 m. | TDK | hakem |
| Y-17 | Sıra sayısı rakamdan sonra nokta konarak ya da kesmeyle yazılır; ikisi birlikte kullanılmaz. | 3. hafta; 3'üncü hafta | 3.üncü hafta; 3.'üncü | TDK | sira_sayisi |
| Y-18 | Tarih gün, ay adı ve yılla yazılır; saat ve dakika noktayla ayrılır. Aralık kısa çizgiyle ve boşluksuz yazılır. | 15 Ağustos 2026; saat 09.30'da; 2025-2026; 8-12 metre | saat 9:30'da; 2025 - 2026 | TDK | hakem |
| Y-19 | Aynı metinde bir sayı türü tek biçimle yazılır. Cümle rakamla başlamaz; başlaması gerekiyorsa sayı yazıyla yazılır. | Otuz iki marina 2025'te hizmet vermiştir. | 32 marina 2025'te hizmet vermiştir. | TDK | hakem |

## Kısaltmalar

| No | Kural | Doğru | Yanlış | Kaynak | Denetim |
|---|---|---|---|---|---|
| Y-20 | Büyük harfli kısaltma ve ölçü kısaltması noktasız yazılır; küçük harfli genel kısaltmalar noktayla yazılır (vb., bkz., örn., yy.). Kısaltma metinde ilk geçtiği yerde açılır. | Türkiye İstatistik Kurumu (TÜİK); TÜİK; km; kg; vb. | T.Ü.İ.K.; km.; vb | TDK | hakem |

## Noktalama

| No | Kural | Doğru | Yanlış | Kaynak | Denetim |
|---|---|---|---|---|---|
| Y-21 | Noktalama işaretinden önce boşluk bırakılmaz, sonra bir boşluk bırakılır. Açılan parantez ve tırnaktan sonra, kapanandan önce boşluk yoktur. | Talep artmaktadır, fiyat sabittir. | Talep artmaktadır , fiyat sabittir . | TDK | bosluk |
| Y-22 | Virgül eş görevli sözcükleri ve sıralı cümleleri ayırır. "Ve, veya, ya da, ile" bağlacından önce virgül konmaz. | Bakım, onarım ve depolama gelirleri artmaktadır. | Bakım, onarım, ve depolama | TDK | baglac_virgul |
| Y-23 | Özne ile yüklem arasına giren belirteç ya da nesne öbeği okumayı zorlaştırıyorsa, özellikle özneden sonraki ad özneyle tamlama gibi okunabiliyorsa, özneden sonra virgül konur. | Marina, fiyatı 8 hafta sonu gecesinde 180 euroya çıkarmakta, 23 hafta içi gecesinde 140 euroya indirmektedir. | Marina fiyatı 8 hafta sonu gecesinde … | Hakan K-008 | hakem |
| Y-24 | Cümle içindeki ara söz iki virgülle ya da parantezle ayrılır. Türkçe metinde uzun çizgi (—) kullanılmaz. | İşletme, ikinci yılında, kapasitesini artırmıştır. | İşletme — ikinci yılında — kapasitesini artırmıştır. | TDK; ürün kuralı | uzun_cizgi |
| Y-25 | Noktalı virgül, ögeleri virgülle ayrılmış öbekleri ya da sıralı cümleleri birbirinden ayırır. | Bodrum, Göcek ve Fethiye'de doluluk yüksektir; Didim ve Kuşadası'nda düşüktür. |  | TDK | hakem |
| Y-26 | Başlık sonunda nokta yoktur. Tam cümle olan madde nokta ile biter. | Başlık: Marina gelir yapısı | Başlık: Marina gelir yapısı. | TDK; ürün kuralı | hakem |
| Y-27 | Parantez içindeki açıklamadan önceki sözcüğe gelecek ek parantezden önce yazılır; ek parantezden sonra yazılmaz. | Türkiye İstatistik Kurumunun (TÜİK) verisi | Türkiye İstatistik Kurumu (TÜİK)'nun verisi | TDK | parantez_eki |
| Y-28 | Tırnak işareti yalnız alıntı ve özel olarak belirtilen söz için kullanılır; vurgu için kullanılmaz. Alıntının dışında üç nokta kullanılmaz. | Kanun "bağlama yeri" terimini kullanmaktadır. | Bu "çok önemli" bir gelişmedir… | TDK; ürün kuralı | hakem |
| Y-29 | Eğik çizgi yalnız fotoğraf başlığındaki dil ayrımında (TR başlık / EN title) ve birimlerde (km/sa) kullanılır; seçenek için "ya da" yazılır. | ya da; Yat / Yacht; 12 km/sa | marina/liman işletmesi | Hakan K-005; ürün kuralı | hakem |

## Sözcük yazımı

| No | Kural | Doğru | Yanlış | Kaynak | Denetim |
|---|---|---|---|---|---|
| Y-30 | Düzeltme işareti anlam ayırt etmek ve ince okunuşu göstermek için kullanılır: hâlâ, dâhil, kâr, hâl, kâğıt, rüzgâr. Nispet "-î" eki işaretle yazılır: resmî, askerî, temsilî, ilmî. | hâlâ; dâhil; kâr payı; resmî kayıt | hala (henüz anlamında); dahil; kar payı; resmi kayıt | TDK | sik_yanlislar |
| Y-31 | Sık yanlış yazılan sözcükler TDK biçimiyle yazılır (liste: sik_yanlislar). | yanlış; yalnız; herkes; orijinal; laboratuvar; tespit; unvan; metot; makine; doküman; rastgele; maalesef | yalnış; yanlız; herkez; orjinal; laboratuar; tesbit; ünvan; metod; makina; döküman; rasgele; malesef | TDK | sik_yanlislar |

## Anlatım

| No | Kural | Doğru | Yanlış | Kaynak | Denetim |
|---|---|---|---|---|---|
| Y-32 | Aynı anlamı iki kez veren söz yazılmaz (geri iade, tekrar yeniden, en optimum, yaklaşık … kadar, ilk başta). | iade; yeniden; en uygun; yaklaşık 40 tekne | geri iade; yaklaşık 40 tekne kadar | TDK (anlatım bozuklukları) | sik_yanlislar |
| Y-33 | Ortak yüklem ya da öge, bağlanan bütün cümlelerin çatısına ve ekine uyar; uymuyorsa her cümle kendi yüklemini alır. | Fiyatlar belirlenmekte ve her yıl duyurulmaktadır. | Fiyatlar marina tarafından belirlenmekte ve her yıl duyurmaktadır. | TDK (anlatım bozuklukları) | hakem |
| Y-34 | Özne ile yüklem kişi ve sayıca uyar; insan dışı çoğul özneye tekil yüklem gelir. | Tekneler kışın karaya çekilmektedir. | Tekneler kışın karaya çekilmektedirler. | TDK | hakem |
| Y-35 | Bir bloğun son cümlesi sonuç taşır; sonuç önceki rakam ve olgudan çıkar. Kuralı her özneye genelleyen kesin cümle yazılmaz; genel ihtimal "-abilir" kipiyle söylenir. | … sanabilir. | Şunu karıştıran şunu sanmaktadır. | Hakan K-003 | hakem |
| Y-36 | Konunun doğru adı yazılır; üst ya da komşu alanın adı onun yerine geçmez. | yat piyasası (yat siparişi ve satışı için) | denizcilik piyasası; marina piyasası | Hakan K-004 | hakem |
| Y-37 | Bir şey söylemeyen "X'i Y'den ayırmaktadır" cümlesi yazılmaz; yerine ne yapıldığı yazılır. | Yatırımcı geri alınamayan harcamayı baştan yapmakta, ertelenebilen harcamayı talep geldikçe yapmaktadır. |  | Hakan K-010 | hakem |

## Sık yanlış yazılan sözcükler

Otomatik denetim bu listeyi arar (`sik_yanlislar`, `sik_yanlislar_buyuk`).

| Yanlış | Doğru |
|---|---|
| herşey | her şey |
| birşey | bir şey |
| hiçbirşey | hiçbir şey |
| şuan | şu an |
| yada | ya da |
| pekçok | pek çok |
| hiç bir | hiçbir |
| bir çok | birçok |
| bir kaç | birkaç |
| her hangi | herhangi |
| herbiri | her biri |
| herbir | her bir |
| hergün | her gün |
| herzaman | her zaman |
| hiçkimse | hiç kimse |
| yinede | yine de |
| birsürü | bir sürü |
| yalnış | yanlış |
| yanlız | yalnız |
| herkez | herkes |
| orjinal | orijinal |
| laboratuar | laboratuvar |
| tesbit | tespit |
| ünvan | unvan |
| metod | metot |
| makina | makine |
| döküman | doküman |
| rasgele | rastgele |
| malesef | maalesef |
| tabiki | tabii ki |
| tabi ki | tabii ki |
| klavuz | kılavuz |
| bilimum | bilumum |
| süpriz | sürpriz |
| entellektüel | entelektüel |
| ilerde | ileride |
| içerde | içeride |
| dışarda | dışarıda |
| geri iade | iade |
| tekrar yeniden | yeniden |
| en optimum | en uygun |
| ilk başta | başta |
| dahil | dâhil |
| resmi | resmî |
| temsili | temsilî |
| askeri | askerî |
| ilmi | ilmî |
| türkçe | Türkçe |
| ingilizce | İngilizce |
| almanca | Almanca |
| fransızca | Fransızca |

## İngilizce metin

İngilizce eşte İngiliz yazımı (organisation, programme), 1,500,000 · 2.66 · 10 percent biçimi ve ay adlarının büyük harfi geçerlidir (`prompts.RULES`). Bu sayfadaki kurallar yalnız Türkçe metin içindir.
