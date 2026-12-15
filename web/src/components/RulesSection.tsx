import { useState } from 'react'

const RULES_MAX = 20
const RULE_MAX = 300

// Hocaya "kural"ın ne olduğunu gösteren üç örnek: biri sunumu, biri anlatım notunu, biri sınavı etkiler.
const RULE_EXAMPLES: { area: string; text: string }[] = [
  { area: 'Sunum', text: "Her konuyu Türkiye'den bir örnekle anlat; rakamın kaynağını ve yılını yaz." },
  { area: 'Anlatım notu', text: 'Anlatım notunda her sayfada öğrencilere düşünecekleri bir soru yönelt.' },
  { area: 'Sınav', text: 'Sınavda hesap gerektiren soru sayısı toplamın üçte birini geçmesin.' },
]

export function RulesSection({ rules, onChange }: { rules: string[]; onChange: (r: string[]) => void }) {
  const [draft, setDraft] = useState('')
  const full = rules.length >= RULES_MAX
  const has = (t: string) => rules.some((r) => r.trim() === t.trim())

  function add(text: string) {
    const t = text.trim()
    if (!t || has(t) || full) return
    onChange([...rules, t.slice(0, RULE_MAX)])
  }

  return (
    <div className="rules">
      <div className="rule-examples" aria-label="Örnek kurallar">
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
            placeholder="Ör. Her haftanın sonunda o haftanın üç terimini tekrar et."
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); add(draft); setDraft('') } }} />
        </label>
        <button type="button" className="add" disabled={!draft.trim() || full || has(draft)} onClick={() => { add(draft); setDraft('') }}>Kural ekle</button>
        <p className="hint">
          Tek cümle, tek istek yeterli. {full ? `En çok ${RULES_MAX} kural eklenebilir.` : `${rules.length}/${RULES_MAX} kural.`} Kuralları kaydettikten sonra hazırlanan haftalara ve sınavlara uygulanır; daha önce hazırlananlar yeniden hazırlanınca değişir.
        </p>
      </div>
    </div>
  )
}
