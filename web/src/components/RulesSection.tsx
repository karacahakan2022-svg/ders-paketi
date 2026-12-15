import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import type { RuleSuggestions } from '../lib/types'
import { RuleShareToggle } from './RuleShareToggle'

const RULES_MAX = 20
const RULE_MAX = 300

// Havuza ulaşılamazsa gösterilen üç örnek: biri sunumu, biri anlatım notunu, biri sınavı etkiler.
const RULE_EXAMPLES: { id?: string; area: string; text: string }[] = [
  { area: 'Sunum', text: "Her konuyu Türkiye'den bir örnekle anlat; rakamın kaynağını ve yılını yaz." },
  { area: 'Anlatım notu', text: 'Anlatım notunda her ana başlıkta öğrencinin üzerinde düşüneceği bir durumu anlat.' },
  { area: 'Sınav', text: 'Sınavda hesap gerektiren soru sayısı toplamın üçte birini geçmesin.' },
]

export function RulesSection({ rules, onChange, courseId }: { rules: string[]; onChange: (r: string[]) => void; courseId?: string }) {
  const [draft, setDraft] = useState('')
  const [pool, setPool] = useState<RuleSuggestions | null>(null)
  const [theme, setTheme] = useState<string>('hepsi')
  const full = rules.length >= RULES_MAX
  const has = (t: string) => rules.some((r) => r.trim() === t.trim())

  useEffect(() => {
    if (!courseId) return
    api.ruleSuggestions(courseId).then(setPool).catch(() => setPool(null))
  }, [courseId])

  function add(text: string, poolId?: string) {
    const t = text.trim()
    if (!t || has(t) || full) return
    onChange([...rules, t.slice(0, RULE_MAX)])
    if (poolId) api.ruleAdopted(poolId).catch(() => { /* sayaç tutulamadıysa kural yine eklenir */ })
  }

  const groups = pool?.groups ?? []
  const shown = groups.length
    ? groups.filter((g) => theme === 'hepsi' || g.theme === theme).flatMap((g) => g.rules.map((r) => ({ ...r, label: g.label })))
      .slice(0, theme === 'hepsi' ? 8 : 12)
    : null

  return (
    <div className="rules">
      <div className="rule-examples" aria-label="Önerilen kurallar">
        {shown ? (
          <>
            <p className="rule-lead">
              Öğretim elemanlarının en çok kullandığı kurallar{pool && pool.field !== 'diger' ? `; ${pool.field_label.toLowerCase()} alanındakiler önce` : ''}.
              Beğendiğinizi ekleyin, isterseniz ekledikten sonra değiştirin.
            </p>
            <div className="rule-themes" role="group" aria-label="Kategori">
              {[{ theme: 'hepsi', label: 'Hepsi' }, ...groups].map((g) => (
                <button key={g.theme} type="button" className={theme === g.theme ? 'chip on' : 'chip'} aria-pressed={theme === g.theme} onClick={() => setTheme(g.theme)}>
                  {g.label}
                </button>
              ))}
            </div>
            {shown.map((ex) => {
              const added = has(ex.text)
              return (
                <div key={ex.id} className={added ? 'rule-ex on' : 'rule-ex'}>
                  <span className="rule-area">{ex.area_label}</span>
                  <span className="rule-text">
                    {ex.text}
                    {(ex.popular || ex.same_field || ex.users > 0) && (
                      <span className="rule-meta">
                        {ex.popular ? 'Çok kullanılan' : ex.users > 0 ? `${ex.users} öğretim elemanı kullanıyor` : ''}
                        {ex.same_field ? `${ex.popular || ex.users > 0 ? ' · ' : ''}Alanınızda yaygın` : ''}
                      </span>
                    )}
                  </span>
                  <button type="button" className="quiet" disabled={added || full} onClick={() => add(ex.text, ex.id)}>
                    {added ? 'Eklendi' : 'Ekle'}
                  </button>
                </div>
              )
            })}
          </>
        ) : (
          <>
            <p className="rule-lead">Örnek kurallar. Beğendiğinizi ekleyin, isterseniz ekledikten sonra değiştirin.</p>
            {RULE_EXAMPLES.map((ex) => {
              const added = has(ex.text)
              return (
                <div key={ex.text} className={added ? 'rule-ex on' : 'rule-ex'}>
                  <span className="rule-area">{ex.area}</span>
                  <span className="rule-text">{ex.text}</span>
                  <button type="button" className="quiet" disabled={added || full} onClick={() => add(ex.text)}>
                    {added ? 'Eklendi' : 'Ekle'}
                  </button>
                </div>
              )
            })}
          </>
        )}
      </div>

      <h3 className="rule-h">Bu dersteki kurallarınız</h3>
      {rules.length === 0
        ? <p className="muted">Henüz kural yok. Yukarıdan seçin ya da aşağıya kendiniz yazın.</p>
        : (
          <ol className="list rule-list">
            {rules.map((r, i) => (
              <li key={i} className="list-row">
                <textarea rows={3} aria-label={`Kural ${i + 1}`} maxLength={RULE_MAX} value={r}
                  onChange={(e) => onChange(rules.map((x, j) => (j === i ? e.target.value : x)))} />
                <button type="button" className="remove" aria-label={`Kural ${i + 1} sil`} onClick={() => onChange(rules.filter((_, j) => j !== i))}>Sil</button>
              </li>
            ))}
          </ol>
        )}

      <div className="rule-new">
        <label>
          Kendi kuralınızı yazın
          <textarea rows={2} maxLength={RULE_MAX} value={draft} disabled={full}
            placeholder="Ör. Haftanın terimlerini ilk geçtikleri sayfada tanımla."
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); add(draft); setDraft('') } }} />
        </label>
        <button type="button" className="add" disabled={!draft.trim() || full || has(draft)} onClick={() => { add(draft); setDraft('') }}>Kural ekle</button>
        <p className="hint">
          Tek cümle, tek istek yeterli. {full ? `En çok ${RULES_MAX} kural eklenebilir.` : `${rules.length}/${RULES_MAX} kural.`} Kuralları kaydettikten sonra hazırlanan haftalara ve sınavlara uygulanır; daha önce hazırlananlar yeniden hazırlanınca değişir.
        </p>
      </div>

      <RuleShareToggle compact />
    </div>
  )
}
