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

## K-002 · Ortak kural havuzu: açık rıza, adsızlık, tarafsızlık (2026-12-15, Hakan)

Hocaların kendi kuralları, sistemi geliştirmek için ortak bir havuzda toplanır. Havuza yalnız hocanın hesabında açık rıza verdiği kurallar girer; rıza varsayılan olarak kapalıdır ve her an geri alınabilir, geri alınınca katkılar silinir. Havuzda hocanın adı, kurumu ve dersi tutulmaz, yalnız dersin geniş alanı tutulur. Kişisel bilgi (ad, e-posta, telefon, kimlik no, bağlantı) ya da kuruma özel bilgi (üniversite, fakülte, bölüm, ders kodu, kurum formu) içeren kural havuza alınmaz. K-001'e aykırı kural havuza alınmaz. Bir kural en az üç ayrı hocada görülmeden başka hocalara önerilmez. Çok yaygın kurallar kendiliğinden varsayılan talimata girmez; karar günlüğüne yeni numarayla yazılarak alınır.

Uygulandığı yerler:
- `server/app/kural_havuzu.py` → `screen` (kural tabanlı süzgeç), `REVIEW_SYSTEM` (model süzgeci), `K_MIN`, `sync_user`, `set_consent`.
- `supabase/migrations/0021_kural_havuzu.sql`: `rule_pool`, `rule_pool_contrib`, `app_users.rule_share_consent_at`.
- `server/app/data/kural_havuzu.json`: başlangıç derlemesi; her kural K-001 ile uyumludur (`tests/test_kural_havuzu.py::test_seed_is_neutral`).
