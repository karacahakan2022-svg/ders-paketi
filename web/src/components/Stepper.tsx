/** Artı/eksi düğmeli sayı girişi (slayt ve soru sayıları). */
export function Stepper({ value, min, max, step = 1, onChange, label }: {
  value: number; min: number; max: number; step?: number; onChange: (n: number) => void; label: string
}) {
  const clamp = (n: number) => Math.min(max, Math.max(min, Math.round(n / step) * step))
  return (
    <span className="stepper" role="group" aria-label={label}>
      <button type="button" aria-label={`${label}: azalt`} disabled={value <= min} onClick={() => onChange(clamp(value - step))}>−</button>
      <input type="number" inputMode="numeric" min={min} max={max} step={step} value={value} aria-label={label}
        onChange={(e) => { const n = Number(e.target.value); if (!Number.isNaN(n)) onChange(n) }}
        onBlur={(e) => onChange(clamp(Number(e.target.value) || min))} />
      <button type="button" aria-label={`${label}: artır`} disabled={value >= max} onClick={() => onChange(clamp(value + step))}>+</button>
    </span>
  )
}
