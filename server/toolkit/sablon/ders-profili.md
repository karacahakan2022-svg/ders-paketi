# Ders profili (her ders için bir kez doldurulur; dersin claude.ai projesine `claude/ders-profili.md` olarak konur)

Üç skill (`ders-haftalik-sunum`, `ders-sinav-hazirlama`, `ders-kurulum-ve-teslim`) dersten bağımsızdır; dersin bütün olguları bu dosyadadır. Örnek: DİY 402 projesindeki `claude/ders-profili-diy402.md`.

## 1. Kimlik
| Alan | Değer |
|---|---|
| Ders kodu ve adı (TR / EN, resmî yazımıyla) | |
| Üniversite · Fakülte · Bölüm | |
| Öğretim elemanı (dosya özelliklerinde yazacak ad) | |
| Dosya ön eki (ör. DIY402) ve çalışma dizini (ör. `/home/claude/diy402v2`) | |
| Dönem, ders günü ve saati, blok yapısı (ör. 2 × 45 dk, 15 dk ara) | |

## 2. Dil ve öğrenci
| Alan | Değer |
|---|---|
| Sunum dili düzeni (TR-EN çift sayfa / yalnız TR / yalnız EN) | |
| Sınav dili (öğrenci kitapçığı bu dilde; `exam_cover_langs`) | |
| Öğrenci profili (sınıf, ön bilgi, İngilizce düzeyi, seçmeli/zorunlu) | |
| Sektörün terim sözlüğü (kullanılacak ve kullanılmayacak terimler) | |
| Kapsam etiketi eksenleri ve sözlüğü (varsa; ör. bayrak · boy · yer) | |

## 3. Takvim ve hafta omurgası
| Hafta | Tarih | Başlık (TR / EN) | Öğrenme çıktısı | Not (sunum günü, tatil) |
|---|---|---|---|---|
| W01 | | | | |

## 4. Sınavlar
| Sınav | Tarih, saat, süre | Kapsam | Soru sayısı ve puan | Ağırlık | Dağılım (haftadan kaç soru) | Resmî kapak formu |
|---|---|---|---|---|---|---|
| Vize | | | | | | |
| Final | | | | | | |

Dayanak listesi (soru başına `Wnn/k`), sabit anahtarlar ve kitapçık ayarları (`b_order`, `ordered`, `qgap`) sınav yazıldıkça buraya işlenir.

## 5. Teslim klasörleri (bilgisayarda)
Kök: `...\Dersler\<KOD>\`
- `Hafta nn\` sunum (pptx + pdf) ve anlatım notu (docx)
- `Sinavlar\Vize\Ogrenci nushasi\` ve `\Cevap anahtarli\`; `Sinavlar\Final\...` aynı düzende
- `Vize hazirligi\`, `Final hazirligi\` çalışma özetleri
- `Arsiv\Kaynak dosyalar (yeniden uretim icin)\<ÖNEK>_Kaynak_vN.zip` (yalnız en son sürüm)
- `Arsiv\Ders uretim araclari\` araç kutusu zip'i
- `_to_delete\kararNNN_eski\` (yalnız son teslimin eskileri)

## 6. Kaynaklar ve doğrulama
| Alan | Değer |
|---|---|
| Birincil kaynaklar (mevzuat, kurum istatistiği, standart, rapor) ve okunabildikleri adresler | |
| Dersin rejim ya da kavram haritası (aynı kuralın farklı rejimlerde farklı sonucu varsa) | |
| Haftalar arası sahiplik (hangi istatistik ve mekanizma hangi haftanındır) | |

## 7. Belgeler (projede)
Karar günlüğü `claude/<müfredat>.md` (her iş numaralı karar), kaynak listesi `claude/kaynak-listeleri.md`, doğrulanamayanlar listesi, bu profil.
