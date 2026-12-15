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
