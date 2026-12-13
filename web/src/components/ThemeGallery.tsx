import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import type { Theme } from '../lib/types'

// Hazır tema galerisi: sunum, anlatım notu ve sınav kâğıdının rengi ile yazı tipleri. "Otomatik" kurum rengini kullanır.
type Props = { value: string; onChange: (key: string) => void; hasInstitutionColor: boolean; ownTemplate: boolean }

export function ThemeGallery({ value, onChange, hasInstitutionColor, ownTemplate }: Props) {
  const [themes, setThemes] = useState<Theme[]>([])
  const [error, setError] = useState('')
  useEffect(() => { api.themes().then(setThemes).catch((e) => setError(e.message)) }, [])
  const auto = themes.find((t) => t.key === 'klasik')
  return (
    <fieldset className="themes">
      <legend>Tema</legend>
      <p className="fine">
        Tema sunumun, anlatım notunun ve sınav kâğıdının rengini ve yazı tiplerini belirler. Renkler beyaz zeminde okunurluk sınırını (4,5:1) tutar.
        {ownTemplate && ' Sunum için kendi şablonunuz seçili; tema yalnız renk ve yazı tipini verir.'}
      </p>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="theme-grid">
        <label className={value === 'oto' ? 'theme on' : 'theme'}>
          <input type="radio" name="theme" checked={value === 'oto'} onChange={() => onChange('oto')} />
          {auto && <img src={auto.preview} alt="" loading="lazy" width={1080} height={300} />}
          <span className="theme-name">Otomatik</span>
          <span className="fine">{hasInstitutionColor ? 'Kurumunuzun rengi, Klasik düzen.' : 'Kurum rengi kayıtlı değil; Klasik tema.'}</span>
        </label>
        {themes.map((t) => (
          <label key={t.key} className={value === t.key ? 'theme on' : 'theme'}>
            <input type="radio" name="theme" checked={value === t.key} onChange={() => onChange(t.key)} />
            <img src={t.preview} alt={`${t.name} teması: kapak ve içerik sayfası`} loading="lazy" width={1080} height={300} />
            <span className="theme-name"><i style={{ background: `#${t.accent}` }} aria-hidden="true" />{t.name}</span>
            <span className="fine">{t.about} {t.font_head === t.font_body ? t.font_body : `${t.font_head} ve ${t.font_body}`}.</span>
          </label>
        ))}
      </div>
    </fieldset>
  )
}
