import { useEffect, useMemo, useState } from 'react'
import { api } from '../lib/api'
import type { InstitutionItem, Unit } from '../lib/types'

export type UnitValue = {
  institution_id: string | null
  new_institution_name?: string
  faculty_id: string | null
  department_id: string | null
  faculty: string
  department: string
}

const OTHER = '__diger'
let instCache: Promise<InstitutionItem[]> | null = null
const unitCache = new Map<string, Promise<Unit[]>>()
export const loadInstitutions = () => (instCache ??= api.institutions().catch((e) => { instCache = null; throw e }))
const loadUnits = (id: string) => {
  if (!unitCache.has(id)) unitCache.set(id, api.units(id).catch((e) => { unitCache.delete(id); throw e }))
  return unitCache.get(id)!
}

/** Üniversite -> fakülte -> bölüm seçimi. Listede olmayan fakülte ve bölüm serbest metinle yazılır. */
export function UnitPicker({
  value, onChange, lockedName, allowNewInstitution = false, idPrefix,
}: {
  value: UnitValue
  onChange: (v: UnitValue, names: { institution: string; faculty: string; department: string }) => void
  lockedName?: string          // e-posta adresinden bulunan kurum: değiştirilemez
  allowNewInstitution?: boolean
  idPrefix: string
}) {
  const [insts, setInsts] = useState<InstitutionItem[]>([])
  const [units, setUnits] = useState<Unit[] | null>(null)
  const [instText, setInstText] = useState('')
  const [facOther, setFacOther] = useState(false)
  const [depOther, setDepOther] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => { loadInstitutions().then(setInsts).catch((e) => setError(e.message)) }, [])
  useEffect(() => {
    const cur = insts.find((i) => i.id === value.institution_id)
    if (cur) setInstText(cur.name)
    else if (value.new_institution_name) setInstText(value.new_institution_name)
  }, [insts, value.institution_id]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    setUnits(null)
    if (value.institution_id) loadUnits(value.institution_id).then(setUnits).catch((e) => setError(e.message))
  }, [value.institution_id])
  useEffect(() => {
    if (units) {
      setFacOther(!value.faculty_id && Boolean(value.faculty))
      setDepOther(!value.department_id && Boolean(value.department))
    }
  }, [units]) // eslint-disable-line react-hooks/exhaustive-deps

  const byName = useMemo(() => new Map(insts.map((i) => [i.name.toLocaleLowerCase('tr'), i])), [insts])
  const faculty = units?.find((f) => f.id === value.faculty_id) ?? null
  const instName = insts.find((i) => i.id === value.institution_id)?.name ?? value.new_institution_name ?? ''

  function emit(v: UnitValue) {
    const f = units?.find((x) => x.id === v.faculty_id)
    const d = f?.departments.find((x) => x.id === v.department_id)
    const iname = insts.find((i) => i.id === v.institution_id)?.name ?? v.new_institution_name ?? ''
    onChange(v, { institution: iname, faculty: f?.name ?? v.faculty, department: d?.name ?? v.department })
  }

  function pickInstitution(text: string) {
    setInstText(text)
    const hit = byName.get(text.trim().toLocaleLowerCase('tr'))
    setFacOther(false)
    setDepOther(false)
    emit({
      institution_id: hit?.id ?? null,
      new_institution_name: hit || !allowNewInstitution ? '' : text.trim(),
      faculty_id: null, department_id: null, faculty: '', department: '',
    })
  }

  const noUnits = units !== null && units.length === 0
  const unknownInst = !value.institution_id && instText.trim() !== ''

  return (
    <div className="unit-picker">
      {lockedName ? (
        <label>
          Üniversite
          <input value={lockedName} readOnly aria-describedby={`${idPrefix}-inst-hint`} />
          <span id={`${idPrefix}-inst-hint`} className="field-hint">E-posta adresinizden bulundu.</span>
        </label>
      ) : (
        <label>
          Üniversite
          <input
            list={`${idPrefix}-insts`} value={instText} required
            onChange={(e) => pickInstitution(e.target.value)} placeholder="Adını yazmaya başlayın"
            aria-describedby={`${idPrefix}-inst-hint`}
          />
          <datalist id={`${idPrefix}-insts`}>{insts.map((i) => <option key={i.id} value={i.name}>{i.city}</option>)}</datalist>
          <span id={`${idPrefix}-inst-hint`} className="field-hint">
            {unknownInst
              ? allowNewInstitution ? `"${instText.trim()}" listede yok; bu adla eklenecek.` : 'Listeden bir üniversite seçin.'
              : `${insts.length} üniversite, YÖK Atlas listesi.`}
          </span>
        </label>
      )}

      <div className="row">
        <label className="grow">
          Fakülte ya da yüksekokul
          {units && !noUnits && (
            <select
              value={facOther ? OTHER : value.faculty_id ?? ''} required={!facOther}
              onChange={(e) => {
                const other = e.target.value === OTHER
                setFacOther(other)
                setDepOther(false)
                emit({ ...value, faculty_id: other || !e.target.value ? null : e.target.value, department_id: null, faculty: '', department: '' })
              }}
            >
              <option value="">Seçin</option>
              {units.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
              <option value={OTHER}>Listede yok, kendim yazacağım</option>
            </select>
          )}
          {(facOther || noUnits || (!units && !value.institution_id && instName)) && (
            <input required value={value.faculty} onChange={(e) => emit({ ...value, faculty: e.target.value })} placeholder="İktisadi ve İdari Bilimler Fakültesi" />
          )}
          {!units && value.institution_id && <span className="field-hint">Yükleniyor…</span>}
        </label>

        <label className="grow">
          Bölüm ya da program
          {faculty && !depOther && (
            <select
              value={value.department_id ?? ''} required
              onChange={(e) => {
                const other = e.target.value === OTHER
                setDepOther(other)
                emit({ ...value, department_id: other || !e.target.value ? null : e.target.value, department: '' })
              }}
            >
              <option value="">Seçin</option>
              {faculty.departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
              <option value={OTHER}>Listede yok, kendim yazacağım</option>
            </select>
          )}
          {(depOther || facOther || noUnits || (!units && !value.institution_id && instName)) && (
            <input required value={value.department} onChange={(e) => emit({ ...value, department: e.target.value })} placeholder="İşletme" />
          )}
          {depOther && faculty && <button type="button" className="link small" onClick={() => setDepOther(false)}>Listeden seç</button>}
          {!faculty && !facOther && !noUnits && units && <span className="field-hint">Önce fakülteyi seçin.</span>}
        </label>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
    </div>
  )
}
