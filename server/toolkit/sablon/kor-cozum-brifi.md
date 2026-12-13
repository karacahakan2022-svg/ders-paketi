# Sınav kör çözüm testi (şablon; DİY 402 karar 200)

Bu brif, sınav basılmadan önce bağımsız bir alt ajana verilir. Köşeli parantezli yerleri doldurun.

## Bağlam
[Üniversite], [ders kodu ve adı], [dönem]. [Vize/Final] [tarih, saat, süre]. [Soru sayısı] çoktan seçmeli soru, [kapsanan haftalar]. Öğrencinin dili ve düzeyi: [ör. Türk öğrenci, İngilizce B1-B2]. Öğrenciye yalnız [sınav dili] kitapçık verilir. Soruların dayanağı derste dağıtılan slaytlardır: her soru slaytlarda yazılı bilgiyle tek bir cevaba indirgenebilmelidir.

Senin rolün: iyi hazırlanmış bir öğrenci ve deneyimli bir sınav hakemi. Sınavı **anahtarı görmeden** çöz.

## Yasak dosyalar (açma, okuma, grep'leme)
Cevap anahtarı içerdikleri için: `src/exam/`, `out/exam/`, `scratchpad/items_*.py`, adında "Answer_Key", "Cevapli", "key" geçen her dosya, karar günlüğü. Hiçbir dosyayı düzenleme.

## Kullanılacak dosyalar
- Sınav metni (öğrenci kitapçığı A, düz metin): `[yol]`
- Slaytlar: `out2/json/Wnn.json` (EN) ve `out2/json_tr/Wnn.json` (TR); `slides[k-1]["visible"]` slayt k'nın görünen metni (1 = kapak), `["notes"]` anlatım notu.
- Çalışma özeti: `out2/json*/[WV|WF].json`.

## Her soru için
1. Cevabın (A-D).
2. Dayanak: hafta ve slayt; cevabı veren cümle aynen.
3. Öteki üç seçenek neden yanlış (slayttan kanıt, tek satır).
4. İkinci savunulabilir cevap: slayta göre ya da gerçek dünyadaki güncel kural ve uygulamaya göre bilgili bir öğrencinin itiraz edebileceği seçenek var mı; yoksa "yok".
5. Okuma sorunu: yanlış anlaşılabilecek sözcük, olumsuz kök, kökteki bir sözcüğün doğru seçenekte yankılanması, bir ifadenin hem doğru seçenekte hem çeldiricide tekrarı, en uzun seçenek ipucu.
6. Zorluk (kolay / orta / zor) ve tahmini süre.

## Ayrıca
Bir soru başka bir sorunun cevabını veriyor mu; iki soru aynı olguyu mu soruyor; süre yeterli mi; en zayıf iki soru hangisi.

## Rapor
Türkçe, en çok 1.200 kelime. Önce cevap dizini tek satırda (`1C 2B …`). Sonra yalnız sorunlu sorular ayrıntılı; sorunsuzlar tek satır ("n: temiz, dayanak Wxx/k"). Sorun yoksa sorun uydurma.

Ana ajan cevap dizinini anahtarla karşılaştırır; uyuşmayan her soru ve "ikinci savunulabilir cevap" bulgusu sınav basılmadan çözülür.
