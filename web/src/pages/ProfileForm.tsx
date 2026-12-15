import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { useBlocker } from 'react-router-dom'
import { api } from '../lib/api'
import type { Assessment, AssessmentKind, Profile } from '../lib/types'
import { useCourse } from './CourseLayout'
import { FormatSection } from '../components/FormatSection'
import { LABEL, LANGS, SETTINGS, SLIDE_MAX, SLIDE_MIN, SLIDES } from '../lib/settings'
import { Stepper } from '../components/Stepper'
import { ProfileSuggest } from '../components/ProfileSuggest'
import { RulesSection } from '../components/RulesSection'

const KINDS: { v: AssessmentKind; l: string }[] = [
  { v: 'vize', l: 'Vize' }, { v: 'final', l: 'Final' }, { v: 'proje', l: 'Proje' }, { v: 'odev', l: 'Ödev' },
  { v: 'sunum', l: 'Sunum' }, { v: 'quiz', l: 'Kısa sınav' }, { v: 'katilim', l: 'Katılım' }, { v: 'diger', l: 'Diğer' },
]

const SECTIONS = [
  ['kunye', 'Künye'], ['format', 'Kurum ve format'], ['dil', 'Takvim ve sınav dili'], ['icerik', 'Amaç ve içerik'], ['ciktilar', 'Öğrenme çıktıları'],
  ['plan', 'Haftalık plan'], ['degerlendirme', 'Değerlendirme'], ['ogrenci', 'Öğrenci profili'],
  ['sozluk', 'Terim sözlüğü'], ['kaynakca', 'Kaynakça'], ['anlatim', 'Üretim ayarları'], ['kurallar', 'Kendi kurallarınız'], ['uslup', 'Üslup'],
] as const

type Head = { code: string; name_tr: string; name_en: string; term: string }

export function ProfileForm() {
  const { course, setCourse } = useCourse()
  const [head, setHead] = useState<Head>({ code: course.code, name_tr: course.name_tr, name_en: course.name_en, term: course.term })
  const [p, setP] = useState<Profile>(course.profile)
  const [saved, setSaved] = useState(JSON.stringify({ head, p }))
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<{ kind: 'ok' | 'error'; text: string } | null>(null)
  const dirty = JSON.stringify({ head, p }) !== saved
  const bilingual = p.language_layout !== 'TR'

  const blocker = useBlocker(({ currentLocation, nextLocation }) => dirty && currentLocation.pathname !== nextLocation.pathname)
  useEffect(() => {
    if (blocker.state === 'blocked') {
      if (window.confirm('Kaydedilmemiş değişiklikler var. Sayfadan çıkılsın mı?')) blocker.proceed()
      else blocker.reset()
    }
  }, [blocker])
  useEffect(() => {
    const h = (e: BeforeUnloadEvent) => { if (dirty) e.preventDefault() }
    window.addEventListener('beforeunload', h)
    return () => window.removeEventListener('beforeunload', h)
  }, [dirty])

  const set = <K extends keyof Profile>(k: K, v: Profile[K]) => setP((o) => ({ ...o, [k]: v }))
  const setMany = (patch: Partial<Profile>) => setP((o) => ({ ...o, ...patch }))
  const total = useMemo(() => p.assessments.reduce((s, a) => s + (Number(a.weight) || 0), 0), [p.assessments])

  const [outsideAsk, setOutsideAsk] = useState(false)
  async function save(outsideOk = false) {
    setBusy(true)
    setMsg(null)
    setOutsideAsk(false)
    try {
      const c = await api.updateCourse(course.id, { ...head, profile: p, outside_dept_ok: outsideOk })
      setCourse(c)
      setHead({ code: c.code, name_tr: c.name_tr, name_en: c.name_en, term: c.term })
      setP(c.profile)
      setSaved(JSON.stringify({ head: { code: c.code, name_tr: c.name_tr, name_en: c.name_en, term: c.term }, p: c.profile }))
      setMsg({ kind: 'ok', text: c.missing.length ? `Kaydedildi. ${c.missing.length} gerekli alan eksik.` : 'Kaydedildi. Ders üretime hazır.' })
    } catch (e) {
      const text = (e as Error).message
      if (text.startsWith('BOLUM_DISI:')) {
        setOutsideAsk(true)
        setMsg({ kind: 'error', text: text.slice('BOLUM_DISI:'.length).trim() })
      } else setMsg({ kind: 'error', text })
    }
    setBusy(false)
  }

  return (
    <div className="profile">
      <aside className="toc" aria-label="Form bölümleri">
        {SECTIONS.map(([id, label]) => <a key={id} href={`#${id}`}>{label}</a>)}
      </aside>

      <div className="form">
        {course.missing.length > 0 && (
          <div className="missing" role="note">
            <h2>Üretim için gerekli</h2>
            <ul>{course.missing.map((m) => <li key={m}>{m}</li>)}</ul>
          </div>
        )}
        {course.missing.length === 0 && (course.suggested?.length ?? 0) > 0 && (
          <div className="suggested" role="note">
            <h2>Doldurursanız sonuç dersinize daha yakın olur</h2>
            <p>Boş bıraktıklarınızı kaynaklarınızdan ve ders bilgi paketinden biz öneririz; üretimden önce görüp onaylarsınız.</p>
            <ul>{course.suggested!.map((m) => <li key={m}>{m}</li>)}</ul>
          </div>
        )}

        <Section id="kunye" title="Künye" hint="Bilgi paketindeki resmî bilgiler. Öğretim elemanı adı kapağa ve dosya özelliklerine yazılır.">
          <div className="row">
            <Field label="Ders kodu" className="w-code"><input value={head.code} onChange={(e) => setHead({ ...head, code: e.target.value })} /></Field>
            <Field label="Dönem" className="w-term"><input value={head.term} onChange={(e) => setHead({ ...head, term: e.target.value })} /></Field>
          </div>
          <Pair
            tr={<Field label="Dersin adı (Türkçe)"><input value={head.name_tr} onChange={(e) => setHead({ ...head, name_tr: e.target.value })} /></Field>}
            en={<Field label="Dersin adı (İngilizce)"><input value={head.name_en} onChange={(e) => setHead({ ...head, name_en: e.target.value })} /></Field>}
          />
          <Pair
            tr={<Field label="Fakülte"><input value={p.faculty_tr} onChange={(e) => set('faculty_tr', e.target.value)} /></Field>}
            en={<Field label="Faculty"><input value={p.faculty_en} onChange={(e) => set('faculty_en', e.target.value)} /></Field>}
          />
          <Pair
            tr={<Field label="Bölüm"><input value={p.dept_tr} onChange={(e) => set('dept_tr', e.target.value)} /></Field>}
            en={<Field label="Department"><input value={p.dept_en} onChange={(e) => set('dept_en', e.target.value)} /></Field>}
          />
          <Field label="Öğretim elemanı (unvanıyla)"><input value={p.instructor} onChange={(e) => set('instructor', e.target.value)} placeholder="Dr. Öğr. Üyesi Ad SOYAD" /></Field>
          <div className="row">
            <Field label="Kredi" className="w-num"><Num value={p.credits} onChange={(v) => set('credits', v)} /></Field>
            <Field label="AKTS" className="w-num"><Num value={p.ects} onChange={(v) => set('ects', v)} /></Field>
            <Field label="Teori (saat)" className="w-num"><Num value={p.hours_theory} onChange={(v) => set('hours_theory', v)} /></Field>
            <Field label="Uygulama (saat)" className="w-num"><Num value={p.hours_practice} onChange={(v) => set('hours_practice', v)} /></Field>
            <Field label="Türü" className="w-term">
              <select value={p.course_type} onChange={(e) => set('course_type', e.target.value)}>
                <option value="">Seçin</option><option>Zorunlu</option><option>Seçmeli</option>
              </select>
            </Field>
          </div>
          <Field label="Bilgi paketi bağlantısı"><input type="url" value={p.catalog_url} onChange={(e) => set('catalog_url', e.target.value)} placeholder="https://" /></Field>
          <ProfileSuggest courseId={course.id} p={p} apply={setMany} />
        </Section>

        <Section id="format" title="Kurum ve format" hint="Belgeler seçtiğiniz birimin formatıyla hazırlanır: önce bölümün, yoksa fakültenin, yoksa üniversitenin formatı, hiçbiri yoksa standart YÖK/AKTS formatı. Kendi şablonunuzu yüklerseniz o kullanılır.">
          <FormatSection p={p} set={set} setMany={setMany} />
        </Section>

        <Section id="dil" title="Takvim ve sınav dili" hint="Ders materyalinin dili Üretim ayarları bölümünde seçilir.">
          <div className="row">
            <Field label="Sınav dili" className="w-term">
              <select value={p.exam_language} onChange={(e) => set('exam_language', e.target.value as Profile['exam_language'])}>
                <option value="en">İngilizce</option><option value="tr">Türkçe</option>
              </select>
            </Field>
            <Field label="Dönemin ilk ders günü" className="w-term"><input type="date" value={p.term_start} onChange={(e) => set('term_start', e.target.value)} /></Field>
            <Field label="Ders günü ve saati" className="grow"><input value={p.class_day} onChange={(e) => set('class_day', e.target.value)} placeholder="Salı 13:00-15:50" /></Field>
          </div>
          <label className="check">
            <input type="checkbox" checked={p.ai_statement !== false} onChange={(e) => set('ai_statement', e.target.checked)} />
            Anlatım notunun ve syllabusun sonuna şu cümle eklensin: "Bu materyal Ders Paketi yardımıyla hazırlandı ve öğretim elemanınca gözden geçirildi."
          </label>
        </Section>

        <Section id="icerik" title="Amaç ve içerik" hint="Katalog formu ve syllabus bu metinlerden kurulur.">
          <Pair
            tr={<Field label="Dersin amacı"><textarea rows={3} value={p.objectives_tr} onChange={(e) => set('objectives_tr', e.target.value)} /></Field>}
            en={<Field label="Course objectives"><textarea rows={3} value={p.objectives_en} onChange={(e) => set('objectives_en', e.target.value)} /></Field>}
            show={bilingual}
          />
          <Pair
            tr={<Field label="Dersin içeriği"><textarea rows={3} value={p.description_tr} onChange={(e) => set('description_tr', e.target.value)} /></Field>}
            en={<Field label="Course content"><textarea rows={3} value={p.description_en} onChange={(e) => set('description_en', e.target.value)} /></Field>}
            show={bilingual}
          />
        </Section>

        <Section id="ciktilar" title="Öğrenme çıktıları" hint="Syllabus, katalog formu ve sınav soruları aynı çıktılara bağlanır. En az üç.">
          <ol className="list">
            {p.learning_outcomes.map((o, i) => (
              <li key={i} className="list-row">
                <Pair
                  tr={<input aria-label={`Çıktı ${i + 1} Türkçe`} value={o.tr} onChange={(e) => set('learning_outcomes', p.learning_outcomes.map((x, j) => (j === i ? { ...x, tr: e.target.value } : x)))} />}
                  en={<input aria-label={`Çıktı ${i + 1} İngilizce`} value={o.en} onChange={(e) => set('learning_outcomes', p.learning_outcomes.map((x, j) => (j === i ? { ...x, en: e.target.value } : x)))} />}
                  show={bilingual}
                />
                <button type="button" className="remove" aria-label={`Çıktı ${i + 1} sil`} onClick={() => set('learning_outcomes', p.learning_outcomes.filter((_, j) => j !== i))}>Sil</button>
              </li>
            ))}
          </ol>
          <button type="button" className="add" onClick={() => set('learning_outcomes', [...p.learning_outcomes, { tr: '', en: '' }])}>Çıktı ekle</button>
        </Section>

        <Section id="plan" title="Haftalık plan" hint="Ders sırası. Tatil ya da sınav haftasını not sütununa yazın; tarihler akademik takvimden hesaplanır.">
          <div className="weeks">
            {p.weeks.map((w, i) => (
              <div key={w.week} className="week-row">
                <span className="week-no">{w.week}</span>
                <input aria-label={`${w.week}. hafta konusu`} value={w.topic_tr} placeholder="Konu" onChange={(e) => set('weeks', p.weeks.map((x, j) => (j === i ? { ...x, topic_tr: e.target.value } : x)))} />
                {bilingual && <input aria-label={`Week ${w.week} topic`} value={w.topic_en} placeholder="Topic" onChange={(e) => set('weeks', p.weeks.map((x, j) => (j === i ? { ...x, topic_en: e.target.value } : x)))} />}
                <input aria-label={`${w.week}. hafta notu`} className="week-note" value={w.note} placeholder="Not" onChange={(e) => set('weeks', p.weeks.map((x, j) => (j === i ? { ...x, note: e.target.value } : x)))} />
              </div>
            ))}
          </div>
        </Section>

        <Section id="degerlendirme" title="Değerlendirme" hint={`Ağırlıkların toplamı yüzde 100 olmalı. Şu an yüzde ${total.toLocaleString('tr-TR')}.`}>
          <div className="assess">
            {p.assessments.map((a, i) => {
              const up = (patch: Partial<Assessment>) => set('assessments', p.assessments.map((x, j) => (j === i ? { ...x, ...patch } : x)))
              return (
                <div key={i} className="assess-row">
                  <select aria-label="Tür" value={a.kind} onChange={(e) => up({ kind: e.target.value as AssessmentKind })}>
                    {KINDS.map((k) => <option key={k.v} value={k.v}>{k.l}</option>)}
                  </select>
                  <input aria-label="Tarih" type="date" value={a.date} onChange={(e) => up({ date: e.target.value })} />
                  <label className="inline">yüzde<input aria-label="Ağırlık" type="number" min={0} max={100} value={a.weight} onChange={(e) => up({ weight: Number(e.target.value) })} /></label>
                  <input aria-label="Kapsadığı haftalar" placeholder="Haftalar, ör. 1-7" value={a.weeks.join(',')} onChange={(e) => up({ weeks: parseWeeks(e.target.value) })} />
                  <button type="button" className="remove" onClick={() => set('assessments', p.assessments.filter((_, j) => j !== i))}>Sil</button>
                </div>
              )
            })}
          </div>
          <button type="button" className="add" onClick={() => set('assessments', [...p.assessments, { kind: p.assessments.some((a) => a.kind === 'vize') ? 'final' : 'vize', label: '', date: '', weight: 0, weeks: [], questions: 20 }])}>Değerlendirme ekle</button>
        </Section>

        <Section id="ogrenci" title="Öğrenci profili" hint="Sınıf, bölüm, yaklaşık sayı, ön bilgi ve İngilizce düzeyi. Metnin düzeyi buna göre ayarlanır. Öğrenci adı yazmayın.">
          <textarea rows={3} aria-label="Öğrenci profili" value={p.student_profile} onChange={(e) => set('student_profile', e.target.value)} placeholder="3. sınıf İşletme öğrencileri, yaklaşık 60 kişi; istatistik dersini almışlar; İngilizce B1." />
        </Section>

        <Section id="sozluk" title="Terim sözlüğü" hint="Sektörün kendi Türkçesi. Uygulama terimi her destede ilk geçtiği yerde bu karşılıkla açar. En az beş terim.">
          <div className="glossary">
            {p.glossary.map((t, i) => (
              <div key={i} className="gloss-row">
                <input aria-label="Türkçe terim" placeholder="Türkçe" value={t.tr} onChange={(e) => set('glossary', p.glossary.map((x, j) => (j === i ? { ...x, tr: e.target.value } : x)))} />
                <input aria-label="İngilizce terim" placeholder="English" value={t.en} onChange={(e) => set('glossary', p.glossary.map((x, j) => (j === i ? { ...x, en: e.target.value } : x)))} />
                <input aria-label="Not" placeholder="Not (kısaltma, kullanım)" value={t.note} onChange={(e) => set('glossary', p.glossary.map((x, j) => (j === i ? { ...x, note: e.target.value } : x)))} />
                <button type="button" className="remove" onClick={() => set('glossary', p.glossary.filter((_, j) => j !== i))}>Sil</button>
              </div>
            ))}
          </div>
          <button type="button" className="add" onClick={() => set('glossary', [...p.glossary, { tr: '', en: '', note: '' }])}>Terim ekle</button>
        </Section>

        <Section id="kaynakca" title="Kaynakça" hint="Ders kitabı ve önerilen kaynaklar, APA 7 biçiminde. Dosyaları Kaynaklar sekmesinden yükleyin.">
          <Field label="Ders kitabı"><textarea rows={2} value={p.textbook} onChange={(e) => set('textbook', e.target.value)} /></Field>
          <Field label="Diğer kaynaklar"><textarea rows={4} value={p.references} onChange={(e) => set('references', e.target.value)} /></Field>
        </Section>

        <Section id="anlatim" title="Üretim ayarları" hint="Sunum ve anlatım notu bu ayarlarla yazılır. Hiçbirine dokunmadan üretime geçebilirsiniz; Otomatik bırakılan ayarı ders profiline göre biz seçeriz. Her haftayı üretmeden önce o haftaya özel de değiştirebilirsiniz.">
          {SETTINGS.map((g) => (
            <fieldset className="choice" key={g.key}>
              <legend>{g.legend}</legend>
              <label className={((p[g.key] as string | undefined) ?? 'oto') === 'oto' ? 'on auto' : 'auto'}>
                <input type="radio" name={g.key} checked={((p[g.key] as string | undefined) ?? 'oto') === 'oto'} onChange={() => set(g.key, 'oto' as never)} />
                <strong>Otomatik</strong>
                <span>Ders profiline göre biz seçeriz{course.settings ? `: şu an ${LABEL[course.settings[g.key]] ?? course.settings[g.key]}` : ''}.</span>
              </label>
              {g.options.map((o) => {
                const cur = (p[g.key] as string | undefined) ?? g.def
                return (
                  <label key={o.v} className={cur === o.v ? 'on' : ''}>
                    <input type="radio" name={g.key} checked={cur === o.v} onChange={() => set(g.key, o.v as never)} />
                    <strong>{o.label}</strong>
                    <span>{o.text}</span>
                  </label>
                )
              })}
            </fieldset>
          ))}
          <fieldset className="choice">
            <legend>Dil</legend>
            <label className={p.language_layout === 'oto' ? 'on auto' : 'auto'}>
              <input type="radio" name="language_layout" checked={p.language_layout === 'oto'} onChange={() => set('language_layout', 'oto')} />
              <strong>Otomatik</strong>
              <span>Dersin İngilizce adı varsa iki dilli, yoksa Türkçe{course.settings ? `: şu an ${LABEL[course.settings.language_layout]}` : ''}.</span>
            </label>
            {LANGS.map((o) => (
              <label key={o.v} className={p.language_layout === o.v ? 'on' : ''}>
                <input type="radio" name="language_layout" checked={p.language_layout === o.v} onChange={() => set('language_layout', o.v)} />
                <strong>{o.label}</strong>
                <span>{o.text}</span>
              </label>
            ))}
          </fieldset>
          <fieldset className="steps">
            <legend>Haftalık slayt sayısı</legend>
            {SLIDES.map((n) => (
              <label key={n} className={(p.slides_per_week ?? 'oto') === n ? 'on' : ''}>
                <input type="radio" name="slides_per_week" checked={(p.slides_per_week ?? 'oto') === n} onChange={() => set('slides_per_week', n)} />
                {n === 'oto' ? `Otomatik${course.settings ? ` (${course.settings.slides_per_week})` : ''}` : n}
              </label>
            ))}
          </fieldset>
          <div className="slide-custom">
            <span>Başka bir sayı</span>
            <Stepper label="Slayt sayısı" min={SLIDE_MIN} max={SLIDE_MAX}
              value={typeof p.slides_per_week === 'number' ? p.slides_per_week : (course.settings?.slides_per_week ?? 10)}
              onChange={(n) => set('slides_per_week', n)} />
            {typeof p.slides_per_week === 'number' && !(SLIDES as readonly (string | number)[]).includes(p.slides_per_week) && <span className="ok">Seçili: {p.slides_per_week}</span>}
          </div>
          <p className="hint">Sayıya içerik sayfaları ve çözümlü örnek girer; kapak, giriş, terimler ve kaynakça sayfaları dâhil değildir. İki dilli düzende her slaytın Türkçesi ve İngilizcesi ayrı sayfadır.</p>
        </Section>

        <Section id="kurallar" title="Kendi kurallarınız" hint="Kural, bu derste her hazırlanan şeye uyulacak bir isteğinizdir: sunum, anlatım notu, sınav, quiz ve ödev bunlara göre yazılır. Örneklerden seçebilir ya da kendiniz yazabilirsiniz; her kural sistemi sizin dersinize göre öğretir.">
          <RulesSection rules={p.rules ?? []} onChange={(r) => set('rules', r)} courseId={course?.id} />
        </Section>

        <Section id="uslup" title="Üslup" hint="İsteğe bağlı. Kapsam etiketi her sayfaya hangi rejime ait olduğunu yazar; boş bırakılırsa kullanılmaz.">
          <Field label="Kapsam etiketi sözlüğü"><input value={p.scope_label} onChange={(e) => set('scope_label', e.target.value)} placeholder="Ulusal · AB · Uluslararası" /></Field>
          <Field label="Üslup tercihleri ve kaçınılacak kalıplar"><textarea rows={3} value={p.style_notes} onChange={(e) => set('style_notes', e.target.value)} /></Field>
        </Section>
      </div>

      <div className={dirty ? 'savebar on' : 'savebar'}>
        <span role="status" className={msg?.kind === 'error' ? 'error' : 'muted'}>
          {msg ? msg.text : dirty ? 'Kaydedilmemiş değişiklik var.' : 'Bütün değişiklikler kaydedildi.'}
        </span>
        {outsideAsk && <button className="quiet" disabled={busy} onClick={() => save(true)}>Evet, bu dersi ben veriyorum</button>}
        <button className="primary" disabled={busy || !dirty} onClick={() => save()}>{busy ? 'Kaydediliyor…' : 'Profili kaydet'}</button>
      </div>
    </div>
  )
}

function parseWeeks(s: string): number[] {
  const out = new Set<number>()
  for (const part of s.split(/[,\s]+/)) {
    const m = part.match(/^(\d{1,2})(?:-(\d{1,2}))?$/)
    if (!m) continue
    const a = Number(m[1]), b = Number(m[2] ?? m[1])
    for (let w = Math.min(a, b); w <= Math.max(a, b) && w <= 16; w++) out.add(w)
  }
  return [...out].sort((x, y) => x - y)
}

function Section({ id, title, hint, children }: { id: string; title: string; hint?: string; children: ReactNode }) {
  return (
    <section id={id} className="fsec" aria-labelledby={`${id}-h`}>
      <h2 id={`${id}-h`}>{title}</h2>
      {hint && <p className="hint">{hint}</p>}
      {children}
    </section>
  )
}

function Field({ label, className, children }: { label: string; className?: string; children: ReactNode }) {
  return <label className={className}>{label}{children}</label>
}

function Pair({ tr, en, show = true }: { tr: ReactNode; en: ReactNode; show?: boolean }) {
  return <div className={show ? 'pair' : 'pair single'}>{tr}{show && en}</div>
}

function Num({ value, onChange }: { value: number | null; onChange: (v: number | null) => void }) {
  return <input type="number" step="0.5" min={0} value={value ?? ''} onChange={(e) => onChange(e.target.value === '' ? null : Number(e.target.value))} />
}
