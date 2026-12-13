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

## Supabase giriş ayarları

- Authentication › Sign In / Providers › Email: açık; **Allow new users to sign up: kapalı** (hesaplar davetle açılır).
- Authentication › URL Configuration › Site URL: Netlify adresi; Redirect URLs'e aynı adres.
- Kullanıcı eklemek: Authentication › Users › Invite user. Davet bağlantısı uygulamada parola belirleme ekranını açar.

## Yerel geliştirme

```bash
# Arka uç denemeleri (yerel Postgres gerekir)
cd server && pip install -r requirements.txt -r requirements-dev.txt
TEST_DATABASE_URL=postgresql://... python -m pytest -q

# Ön yüz
cd web && npm ci && npm run build
```
