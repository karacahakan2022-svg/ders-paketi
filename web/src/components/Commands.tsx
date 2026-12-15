import { useEffect, useRef, useState } from 'react'
import { api } from '../lib/api'
import type { CommandInfo, CommandRun, ItemChange, SlideChange, SlideRef } from '../lib/types'

// Hazır komutlar: hoca komutu ve (gerekiyorsa) sayfayı ya da soruyu seçer; önce eski ve yeni metin yan yana gelir,
// "Uygula" yeni sürümü hazırlar, "Vazgeç" önizlemeyi kapatır. Komutlar kredi düşmez.
let CATALOG: Promise<CommandInfo[]> | null = null
const catalog = () => (CATALOG ??= api.commands())

type Props = { courseId: string; target: 'hafta' | 'sinav'; week?: number; exam?: string; questions?: number; onApplied: () => void }

export function Commands({ courseId, target, week, exam, questions = 0, onApplied }: Props) {
  const [open, setOpen] = useState(false)
  const [list, setList] = useState<CommandInfo[]>([])
  const [slides, setSlides] = useState<SlideRef[]>([])
  const [cmd, setCmd] = useState('')
  const [slide, setSlide] = useState(2)
  const [question, setQuestion] = useState(0)
  const [text, setText] = useState('')
  const [run, setRun] = useState<CommandRun | null>(null)
  const [choice, setChoice] = useState<number | null>(null)
  const [err, setErr] = useState('')
  const timer = useRef<number | null>(null)

  useEffect(() => {
    if (!open) return
    catalog().then((c) => { const mine = c.filter((x) => x.target === target); setList(mine); setCmd((v) => v || mine[0]?.key || '') }).catch((e) => setErr(e.message))
    if (target === 'hafta' && week) api.weekSlides(courseId, week).then((s) => { setSlides(s); setSlide((v) => Math.min(v, s.length - 1)) }).catch(() => {})
  }, [open, target, courseId, week])

  useEffect(() => () => { if (timer.current) window.clearTimeout(timer.current) }, [])

  function poll(id: string) {
    timer.current = window.setTimeout(async () => {
      try {
        const r = await api.commandRun(id)
        setRun(r)
        const waiting = r.status === 'kuyrukta' && r.job?.status !== 'hata'
        const applying = r.status === 'uygulandi' && r.applied_job && ['kuyrukta', 'calisiyor'].includes(r.applied_job.status)
        if (waiting || applying) poll(id)
        else if (r.status === 'uygulandi') onApplied()
      } catch (e) { setErr((e as Error).message) }
    }, 1500)
  }

  const info = list.find((c) => c.key === cmd)
  async function start() {
    setErr(''); setChoice(null)
    try {
      const r = target === 'hafta'
        ? await api.runWeekCommand(courseId, week!, cmd, info?.scope === 'sayfa' ? slide : undefined, info?.text_label ? text.trim() : undefined)
        : await api.runExamCommand(courseId, exam!, cmd, info?.scope === 'soru' ? question : undefined)
      setRun(r); poll(r.id)
    } catch (e) { setErr((e as Error).message) }
  }
  async function apply() {
    if (!run) return
    setErr('')
    try { const r = await api.applyCommand(run.id, choice ?? undefined); setRun(r); poll(r.id) } catch (e) { setErr((e as Error).message) }
  }
  async function reject() {
    if (!run) return
    try { setRun(await api.rejectCommand(run.id)) } catch (e) { setErr((e as Error).message) }
  }

  if (!open) {
    return <div className="cmd"><button type="button" className="link" onClick={() => setOpen(true)}>Hazır komutlar</button></div>
  }
  const working = run && (run.status === 'kuyrukta' && run.job?.status !== 'hata')
  return (
    <div className="cmd open">
      <div className="cmd-bar">
        <label>Komut
          <select value={cmd} onChange={(e) => { setCmd(e.target.value); setRun(null) }}>
            {list.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}
          </select>
        </label>
        {info?.scope === 'sayfa' && (
          <label>Sayfa
            <select value={slide} onChange={(e) => setSlide(Number(e.target.value))}>
              {slides.map((s) => <option key={s.index} value={s.index}>{s.index + 1}. {s.title}</option>)}
            </select>
          </label>
        )}
        {info?.scope === 'soru' && (
          <label>Soru
            <select value={question} onChange={(e) => setQuestion(Number(e.target.value))}>
              {Array.from({ length: questions }, (_, i) => <option key={i} value={i}>{i + 1}. soru</option>)}
            </select>
          </label>
        )}
        {info?.text_label && (
          <label className="cmd-text">{info.text_label}
            <input value={text} maxLength={120} placeholder="ör. önemli bir rol oynamaktadır" onChange={(e) => setText(e.target.value)} />
          </label>
        )}
        <button type="button" className="quiet" disabled={!cmd || !!working || (!!info?.text_label && text.trim().length < 2)} onClick={start}>Önizle</button>
        <button type="button" className="link" onClick={() => { setOpen(false); setRun(null) }}>Kapat</button>
      </div>
      {info && <p className="fine">{info.scope === 'hafta' ? 'Bütün haftaya uygulanır.' : info.scope === 'sinav' ? 'Bütün sınava uygulanır.' : ''} Aynı turda eşlenen: {info.syncs}. Önce önizleme gelir; uygularsanız yeni sürüm hazırlanır. Kredi düşmez.</p>}
      {working && <p className="running" role="status">{run!.label}: {run!.job?.step || 'sırada'}…</p>}
      {run?.job?.status === 'hata' && <p className="error">Komut çalışmadı: {run.job.error}</p>}
      {run?.status === 'degisiklik_yok' && <p className="fine">{run.label}: değişiklik önerilmedi.</p>}
      {run?.result.other_weeks && run.status !== 'kuyrukta' && <OtherWeeks run={run} />}
      {run?.status === 'rapor' && <BlindReport run={run} />}
      {run?.status === 'onizleme' && (
        <>
          {target === 'hafta'
            ? <SlideDiff changes={run.result.changes as Record<string, SlideChange[]>} />
            : <ItemDiff changes={run.result.changes as ItemChange[]} pick={run.command === 'soru_yenile'} choice={choice} onPick={setChoice} />}
          <div className="cmd-actions">
            <button type="button" className="primary" disabled={run.command === 'soru_yenile' && choice === null} onClick={apply}>Uygula</button>
            <button type="button" className="quiet" onClick={reject}>Vazgeç</button>
          </div>
        </>
      )}
      {run?.status === 'uygulandi' && (
        <p className={run.applied_job?.status === 'hata' ? 'error' : 'ok'} role="status">
          {run.applied_job?.status === 'bitti' ? `${run.label} uygulandı; yeni sürüm hazır.`
            : run.applied_job?.status === 'hata' ? `Uygulanamadı: ${run.applied_job.error}`
              : `Yeni sürüm hazırlanıyor: ${run.applied_job?.step || 'sırada'}…`}
        </p>
      )}
      {run?.status === 'reddedildi' && <p className="fine">Önizleme kapatıldı; metin değişmedi.</p>}
      {err && <p className="error" role="alert">{err}</p>}
    </div>
  )
}

const META = /^(## slide:|type:|num:|scope:|size:|layout:|widths:|columns:)/

// Sayfayı slayt metni ve anlatım notu diye ikiye ayırır.
function parts(md: string) {
  const lines = md.split('\n').filter((l) => !META.test(l))
  const n = lines.findIndex((l) => /^notes:/.test(l))
  const slide = (n < 0 ? lines : lines.slice(0, n)).join('\n').trim()
  const notes = n < 0 ? '' : lines.slice(n + 1).map((l) => l.trim()).join(' ').trim()
  return { slide, notes }
}

// Karşı tarafta bulunmayan satırları (not için cümleleri) işaretler.
// K-007: kalıp bütün haftalarda aranır; yalnız bu hafta düzeltilir, öteki haftalar sonraki tur için kayda geçer.
function OtherWeeks({ run }: { run: CommandRun }) {
  const ow = run.result.other_weeks ?? []
  if (!ow.length) return <p className="fine">"{run.result.pattern}" öteki haftalarda geçmiyor.</p>
  return (
    <div className="cmd-other" role="note">
      <p className="fine">"{run.result.pattern}" öteki haftalarda da geçiyor. Yalnız bu hafta düzeltilir; aşağıdakiler karar günlüğüne kaydedilir, o haftayı açıp aynı komutla düzeltebilirsiniz.</p>
      <ul>{ow.map((w) => <li key={w.week}><strong>{w.week}. hafta</strong> ({w.count} yerde): {w.slides.join(', ')}</li>)}</ul>
    </div>
  )
}

function Marked({ text, other, sentences = false }: { text: string; other: string; sentences?: boolean }) {
  if (!text) return <pre>—</pre>
  const split = (t: string) => sentences ? t.split(/(?<=[.!?])\s+/) : t.split('\n')
  const seen = new Set(split(other).map((x) => x.trim()))
  const sep = sentences ? ' ' : '\n'
  return <pre>{split(text).map((x, i) => <span key={i}>{i > 0 && sep}{seen.has(x.trim()) ? x : <mark>{x}</mark>}</span>)}</pre>
}

function SlideDiff({ changes }: { changes: Record<string, SlideChange[]> }) {
  const langs = Object.keys(changes).filter((l) => changes[l].length).sort((a, b) => (a === 'tr' ? -1 : b === 'tr' ? 1 : 0))
  const [lang, setLang] = useState(langs[0] ?? 'tr')
  return (
    <div className="cmd-diff">
      {langs.length > 1 && (
        <div className="cmd-tabs" role="tablist">
          {langs.map((l) => <button key={l} role="tab" aria-selected={lang === l} className={lang === l ? 'on' : ''} onClick={() => setLang(l)}>{l === 'tr' ? 'Türkçe' : 'İngilizce'}</button>)}
        </div>
      )}
      {(changes[lang] ?? []).map((c, i) => (
        <div key={i} className="cmd-pair">
          <p className="cmd-title">{c.index !== null ? `${c.index + 1}. sayfa: ` : ''}{c.title}{!c.old && ' (yeni sayfa)'}{!c.new && ' (çıkarılıyor)'}</p>
          <PairView a={c.old} b={c.new} />
        </div>
      ))}
    </div>
  )
}

function PairView({ a, b }: { a: string; b: string }) {
  const o = parts(a), n = parts(b)
  const notesChanged = o.notes !== n.notes
  return (
    <>
      <div className="cmd-cols">
        <div><span className="fine">Şimdiki sayfa</span><Marked text={o.slide} other={n.slide} /></div>
        <div><span className="fine">Önerilen sayfa</span><Marked text={n.slide} other={o.slide} /></div>
      </div>
      {(o.notes || n.notes) && (
        <details className="cmd-notes" open={notesChanged && o.slide === n.slide}>
          <summary>Anlatım notu{notesChanged ? ' (değişiyor)' : ' (değişmiyor)'}</summary>
          <div className="cmd-cols">
            <div><Marked text={o.notes} other={n.notes} sentences /></div>
            <div><Marked text={n.notes} other={o.notes} sentences /></div>
          </div>
        </details>
      )}
    </>
  )
}

function qtext(q: Record<string, unknown>) {
  const stem = String(q.stem_tr ?? q.stem_en ?? '')
  const opts = (q.options_tr ?? q.options_en ?? []) as string[]
  return stem + '\n' + opts.map((o, k) => `${'ABCD'[k]}) ${o}${k === 0 ? '  ✓' : ''}`).join('\n')
}

function ItemDiff({ changes, pick, choice, onPick }: { changes: ItemChange[]; pick: boolean; choice: number | null; onPick: (n: number) => void }) {
  if (pick && changes.length) {
    return (
      <div className="cmd-diff">
        <p className="cmd-title">{changes[0].index + 1}. soru, şimdiki hâli</p>
        <pre>{qtext(changes[0].old)}</pre>
        <fieldset className="cmd-pick">
          <legend>Yerine geçecek soruyu seçin</legend>
          {changes.map((c, k) => (
            <label key={k} className={choice === k ? 'on' : ''}>
              <input type="radio" name="alt" checked={choice === k} onChange={() => onPick(k)} />
              <pre>{qtext(c.new)}</pre>
            </label>
          ))}
        </fieldset>
      </div>
    )
  }
  return (
    <div className="cmd-diff">
      {changes.map((c, i) => (
        <div key={i} className="cmd-pair">
          <p className="cmd-title">{c.index + 1}. soru{c.problem ? `: ${c.problem}` : ''}</p>
          <div className="cmd-cols">
            <div><span className="fine">Şimdiki</span><pre>{qtext(c.old)}</pre></div>
            <div><span className="fine">Önerilen</span><pre>{qtext(c.new)}</pre></div>
          </div>
        </div>
      ))}
    </div>
  )
}

function BlindReport({ run }: { run: CommandRun }) {
  const rep = run.result.report ?? []
  return (
    <div className="cmd-diff">
      <p>Anahtarı görmeyen model {run.result.total} sorunun {run.result.solved} tanesini yalnız sunumlarla doğru çözdü.</p>
      {rep.length > 0 && <ul>{rep.map((r) => <li key={r.index}>{r.index}. soru ({r.basis}): {r.problem}</li>)}</ul>}
    </div>
  )
}
