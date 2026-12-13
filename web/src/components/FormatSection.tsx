import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import type { DocType, EffectiveFormat, Profile } from '../lib/types'
import { ASSET_LABEL, UploadButton, useAssets } from './Assets'
import { UnitPicker } from './UnitPicker'
import { ThemeGallery } from './ThemeGallery'

const DOCS: DocType[] = ['sunum', 'anlatim_notu', 'syllabus', 'bilgi_paketi', 'sinav']

const STATUS_TEXT: Record<string, string> = {
  kurum_onayladi: 'Kurumun onayladığı format',
  dogrulandi: 'Kurum formatı kayıtlı',
  bulundu: 'Kurum formatı kayıtlı',
  kaynak_var: 'Belgesi bulundu, ayarları henüz girilmedi',
  yok: 'Kayıtlı format yok',
}

type Props = {
  p: Profile
  set: <K extends keyof Profile>(k: K, v: Profile[K]) => void
  setMany: (patch: Partial<Profile>) => void
}

export function FormatSection({ p, set, setMany }: Props) {
  const [fmt, setFmt] = useState<EffectiveFormat | null>(null)
  const [error, setError] = useState('')
  const { assets, reload } = useAssets()

  useEffect(() => {
    setFmt(null)
    if (!p.institution_id) return
    api.effectiveFormat({ institution_id: p.institution_id, faculty_id: p.faculty_id, department_id: p.department_id })
      .then(setFmt).catch((e) => setError(e.message))
  }, [p.institution_id, p.faculty_id, p.department_id])

  const formats = p.formats ?? {}
  const anyInstitutional = fmt ? DOCS.some((d) => fmt[d].has_institution_format) : false
  const logos = assets?.filter((a) => a.kind === 'logo') ?? []

  return (
    <>
      <UnitPicker
        idPrefix="ders"
        value={{ institution_id: p.institution_id ?? null, faculty_id: p.faculty_id ?? null, department_id: p.department_id ?? null, faculty: p.faculty_tr, department: p.dept_tr }}
        onChange={(v, names) => setMany({
          institution_id: v.institution_id, faculty_id: v.faculty_id, department_id: v.department_id,
          faculty_tr: names.faculty, dept_tr: names.department,
        })}
      />

      {p.institution_id && fmt && !anyInstitutional && (
        <div className="format-warn" role="note">
          <strong>Kurumunuz için kayıtlı format yok.</strong> Belgeler standart YÖK formatında hazırlanacak. Kendi şablonunuzu yükleyebilirsiniz.
        </div>
      )}
      {error && <p className="error" role="alert">{error}</p>}

      <table className="format-table">
        <thead><tr><th scope="col">Belge</th><th scope="col">Kurum formatı</th><th scope="col">Kullanılacak format</th></tr></thead>
        <tbody>
          {DOCS.map((d) => {
            const f = fmt?.[d]
            const mine = assets?.filter((a) => a.kind === d) ?? []
            const choice = formats[d] ?? 'oto'
            return (
              <tr key={d}>
                <th scope="row">{f?.label ?? ASSET_LABEL[d].replace(' şablonu', '')}</th>
                <td>
                  {!p.institution_id && <span className="muted">Üniversite seçilmedi</span>}
                  {p.institution_id && !f && <span className="muted">Yükleniyor…</span>}
                  {f && (
                    <>
                      <span className={f.has_institution_format ? 'fstat ok' : 'fstat none'}>{STATUS_TEXT[f.status]}</span>
                      {typeof f.settings.form_code === 'string' && <span className="muted"> ({f.settings.form_code})</span>}
                      {f.sources.filter((s) => s.url).slice(0, 2).map((s) => (
                        <a key={s.url!} className="src-link" href={s.url!} target="_blank" rel="noreferrer">{s.title || 'kaynak'}</a>
                      ))}
                    </>
                  )}
                </td>
                <td>
                  <select
                    aria-label={`${f?.label ?? d} için format`}
                    value={choice}
                    onChange={(e) => set('formats', { ...formats, [d]: e.target.value })}
                  >
                    <option value="oto">Otomatik ({f?.has_institution_format ? 'kurum formatı' : 'standart YÖK'})</option>
                    <option value="standart">Standart YÖK formatı</option>
                    {mine.map((a) => <option key={a.id} value={`asset:${a.id}`}>Şablonum: {a.filename}</option>)}
                  </select>
                  <UploadButton kind={d} label="Şablon yükle" onUploaded={(a) => { reload(); set('formats', { ...formats, [d]: `asset:${a.id}` }) }} />
                </td>
              </tr>
            )
          })}
          <tr>
            <th scope="row">Logo</th>
            <td><span className="muted">Logoyu biz dağıtmıyoruz; kendi kurumunuzun logosunu siz yüklersiniz.</span></td>
            <td>
              <select aria-label="Logo" value={p.logo_asset_id ?? ''} onChange={(e) => set('logo_asset_id', e.target.value || null)}>
                <option value="">Logo kullanma</option>
                {logos.map((a) => <option key={a.id} value={a.id}>{a.filename}</option>)}
              </select>
              <UploadButton kind="logo" label="Logo yükle" onUploaded={(a) => { reload(); set('logo_asset_id', a.id) }} />
            </td>
          </tr>
        </tbody>
      </table>

      <ThemeGallery value={p.theme ?? 'oto'} onChange={(k) => set('theme', k)}
        hasInstitutionColor={!!(fmt?.sunum.settings as { colors?: { primary?: string } } | undefined)?.colors?.primary}
        ownTemplate={(formats.sunum ?? '').startsWith('asset:')} />
    </>
  )
}
