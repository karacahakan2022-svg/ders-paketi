import { useState } from 'react'
import { api } from '../lib/api'
import { useMe } from '../lib/me'

/** Ortak kural havuzuna adsız katkı için açık rıza (KVKK). Varsayılan kapalı; her an geri alınabilir. */
export function RuleShareToggle({ compact = false }: { compact?: boolean }) {
  const { me, refresh } = useMe()
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  if (!me) return null
  const on = !!me.rule_share?.consent

  async function toggle(v: boolean) {
    setBusy(true)
    setErr('')
    try {
      await api.setRuleShare(v)
      await refresh()
    } catch (e) {
      setErr((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className={compact ? 'rule-share compact' : 'rule-share'}>
      <label className="check">
        <input type="checkbox" checked={on} disabled={busy} onChange={(e) => toggle(e.target.checked)} />
        <span>Kurallarımı adım, kurumum ve ders bilgim olmadan ortak kural havuzuna katmayı kabul ediyorum.</span>
      </label>
      <p className="fine">
        Havuz, başka öğretim elemanlarına sık kullanılan kuralları önermek ve üretim talimatlarını geliştirmek için kullanılır.
        Bir kural en az üç ayrı öğretim elemanında görülmeden kimseye önerilmez. Kişi adı, e-posta, telefon, üniversite,
        fakülte, ders kodu ya da kurum formu geçen kurallar ve tarafsız anlatım kuralına uymayan kurallar havuza alınmaz.
        {!compact && ' Onayı istediğiniz an kaldırabilirsiniz; kaldırınca katkılarınız havuzdan silinir.'}
        {on && me.rule_share?.at ? ` Onay tarihi: ${new Date(me.rule_share.at).toLocaleDateString('tr-TR')}.` : ''}
      </p>
      {err && <p className="error" role="alert">{err}</p>}
    </div>
  )
}
