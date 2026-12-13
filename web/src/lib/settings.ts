// Üretim ayarlarının seçenekleri: ders profili ve haftalık üretim ekranı birlikte kullanır.

const REFS_GROUP = {
  key: 'refs_placement' as const, legend: 'Kaynakların yeri', def: 'oto',
  options: [
    { v: 'son_sayfa', label: 'Son sayfada', text: 'Kaynakça sunumun sonunda ayrı sayfada. Sayfalar sade kalır.' },
    { v: 'sayfa_alti', label: 'Sayfa altında', text: 'Her sayfanın altında kısa atıf (yazar, yıl).' },
    { v: 'gizli', label: 'Gizli', text: 'Sunumda kaynak görünmez; kaynaklar anlatım notunda kalır.' },
  ],
}

export const SETTINGS = [
  {
    key: 'narration' as const, legend: 'Anlatım', def: 'oto',
    options: [
      { v: 'sade', label: 'Sade', text: 'Kısa cümleler, günlük terimlerle açıklama. Konuyu ilk kez gören öğrenci için.' },
      { v: 'standart', label: 'Standart', text: 'Ders kitabı dili; terimler ilk geçtiği yerde açılır.' },
      { v: 'akademik', label: 'Akademik', text: 'Alan terminolojisi ve kaynak atıflarıyla akademik düzyazı.' },
    ],
  },
  {
    key: 'treatment' as const, legend: 'Konu işleme', def: 'oto',
    options: [
      { v: 'ozet', label: 'Özet', text: 'Her konunun ana kuralı ve sonucu.' },
      { v: 'dengeli', label: 'Dengeli', text: 'Kural, nedeni ve bir örnek.' },
      { v: 'derin', label: 'Derin', text: 'Mekanizma, istisnalar, vaka ve tartışma.' },
    ],
  },
  {
    key: 'density' as const, legend: 'Bilgi içeriği', def: 'oto',
    options: [
      { v: 'az', label: 'Az', text: 'Sayfa başına bir fikir, az rakam.' },
      { v: 'orta', label: 'Orta', text: 'Sayfa başına iki konu, kaynaklı rakamlar.' },
      { v: 'cok', label: 'Çok', text: 'Daha çok veri, tablo ve mevzuat ayrıntısı.' },
    ],
  },
  REFS_GROUP,
]

export const LANGS = [
  { v: 'TR' as const, label: 'Türkçe', text: 'Sunum, anlatım notu ve özet yalnız Türkçe.' },
  { v: 'EN' as const, label: 'İngilizce', text: 'Sunum, anlatım notu ve özet yalnız İngilizce.' },
  { v: 'TR-EN' as const, label: 'TR-EN iki dilli', text: 'Her slaytın Türkçesi ve İngilizcesi art arda; iki ayrı anlatım notu.' },
]
export const SLIDES = ['oto', 6, 10, 12, 20, 24] as const
export const SLIDE_MIN = 4
export const SLIDE_MAX = 40

export const LABEL: Record<string, string> = {
  sade: 'Sade', standart: 'Standart', akademik: 'Akademik', ozet: 'Özet', dengeli: 'Dengeli', derin: 'Derin',
  az: 'Az', orta: 'Orta', cok: 'Çok', son_sayfa: 'Son sayfada', sayfa_alti: 'Sayfa altında', gizli: 'Gizli', TR: 'Türkçe', EN: 'İngilizce', 'TR-EN': 'TR-EN iki dilli',
}
