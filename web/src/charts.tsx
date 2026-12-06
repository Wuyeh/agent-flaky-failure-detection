import { useState, type ReactNode } from 'react'
import type { Triple } from './data'

interface TipState { x: number; y: number; text: string }

/** Hover layer shared by all charts: returns the tooltip element and the handlers a mark needs. */
export function useTip() {
  const [tip, setTip] = useState<TipState | null>(null)
  const show = (text: string) => ({
    onMouseMove: (e: React.MouseEvent) => {
      const box = (e.currentTarget as Element).closest('.chart')!.getBoundingClientRect()
      setTip({ x: e.clientX - box.left, y: e.clientY - box.top - 10, text })
    },
    onMouseLeave: () => setTip(null),
  })
  const node = tip ? <div className="tip" style={{ left: tip.x, top: tip.y }}>{tip.text}</div> : null
  return { show, node }
}

const ticks = (min: number, max: number, step: number) => {
  const out: number[] = []
  for (let v = Math.ceil(min / step) * step; v <= max + 1e-9; v += step) out.push(Math.round(v * 100) / 100)
  return out
}

export interface IntervalRow { label: string; color: string; value: Triple; note?: string }

/** Point estimates with 95 % intervals on one shared axis. */
export function IntervalChart({ rows, min, max, reference, format }: {
  rows: IntervalRow[]; min: number; max: number; reference?: { value: number; label: string }; format: (x: number) => string
}) {
  const { show, node } = useTip()
  const W = 640, left = 150, right = 70, rowH = 40, top = 26
  const H = top + rows.length * rowH + 26
  const x = (v: number) => left + ((Math.min(Math.max(v, min), max) - min) / (max - min)) * (W - left - right)
  return (
    <div className="chart">
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label="Point estimates with 95 percent intervals">
        {ticks(min, max, 0.2).map((t) => (
          <g key={t}>
            <line className="gridline" x1={x(t)} x2={x(t)} y1={top - 6} y2={H - 24} />
            <text x={x(t)} y={H - 8} textAnchor="middle">{t.toFixed(1)}</text>
          </g>
        ))}
        {reference && (
          <g>
            <line x1={x(reference.value)} x2={x(reference.value)} y1={top - 6} y2={H - 24} stroke="var(--text-secondary)" strokeDasharray="4 4" />
            <text x={x(reference.value)} y={12} textAnchor="middle">{reference.label}</text>
          </g>
        )}
        {rows.map((r, i) => {
          const y = top + i * rowH + rowH / 2
          const [p, lo, hi] = r.value
          return (
            <g key={r.label} {...show(`${r.label}: ${format(p)} (95% interval ${format(lo)} to ${format(hi)})`)}>
              <rect x={0} y={y - rowH / 2} width={W} height={rowH} fill="transparent" />
              <text className="strong" x={left - 14} y={y + 4} textAnchor="end">{r.label}</text>
              <line x1={x(lo)} x2={x(hi)} y1={y} y2={y} stroke={r.color} strokeWidth={2} strokeLinecap="round" />
              <circle cx={x(p)} cy={y} r={6} fill={r.color} stroke="var(--surface-1)" strokeWidth={2} />
              <text className="strong" x={W - right + 14} y={y + 4}>{format(p)}</text>
            </g>
          )
        })}
      </svg>
      {node}
    </div>
  )
}

export interface BarGroup { label: string; values: { series: string; color: string; value: number; detail: string }[] }

/** Horizontal grouped bars, one group per category. */
export function GroupedBars({ groups, max, format }: { groups: BarGroup[]; max: number; format: (x: number) => string }) {
  const { show, node } = useTip()
  const W = 640, left = 236, right = 52, barH = 11, gap = 2, groupGap = 14, top = 6
  const groupH = groups[0].values.length * (barH + gap) - gap + groupGap
  const H = top + groups.length * groupH + 22
  const x = (v: number) => left + (v / max) * (W - left - right)
  return (
    <div className="chart">
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label="Grouped bar chart">
        {ticks(0, max, 0.25).map((t) => (
          <g key={t}>
            <line className="gridline" x1={x(t)} x2={x(t)} y1={top} y2={H - 22} />
            <text x={x(t)} y={H - 6} textAnchor="middle">{format(t)}</text>
          </g>
        ))}
        {groups.map((g, i) => {
          const y0 = top + i * groupH + groupGap / 2
          return (
            <g key={g.label}>
              <text className="strong" x={left - 12} y={y0 + (groupH - groupGap) / 2 + 4} textAnchor="end">{g.label}</text>
              {g.values.map((v, j) => {
                const y = y0 + j * (barH + gap)
                const w = Math.max(x(v.value) - left, 1)
                return (
                  <g key={v.series} {...show(`${g.label}, ${v.series}: ${v.detail}`)}>
                    <rect x={left} y={y - 1} width={W - left} height={barH + 2} fill="transparent" />
                    {v.value > 0 && (w >= 8
                      ? <path d={`M${left},${y} h${w - 4} q4,0 4,4 v${barH - 8} q0,4 -4,4 h-${w - 4} z`} fill={v.color} />
                      : <rect x={left} y={y} width={w} height={barH} fill={v.color} />)}
                    <text x={left + w + 6} y={y + barH - 1.5}>{format(v.value)}</text>
                  </g>
                )
              })}
            </g>
          )
        })}
      </svg>
      {node}
    </div>
  )
}

export interface StackRow { label: string; parts: { name: string; color: string; n: number }[] }

/** 100 % stacked horizontal bars with a 2px surface gap between segments. */
export function StackedBars({ rows }: { rows: StackRow[] }) {
  const { show, node } = useTip()
  const W = 640, left = 190, right = 16, barH = 26, rowH = 44, top = 4
  const H = top + rows.length * rowH
  return (
    <div className="chart">
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label="Stacked bar chart">
        {rows.map((r, i) => {
          const total = r.parts.reduce((a, p) => a + p.n, 0)
          const y = top + i * rowH + (rowH - barH) / 2
          let acc = 0
          return (
            <g key={r.label}>
              <text className="strong" x={left - 12} y={y + barH / 2 + 4} textAnchor="end">{r.label}</text>
              {r.parts.map((p) => {
                const w = (p.n / total) * (W - left - right)
                const x0 = left + acc
                acc += w
                const share = p.n / total
                return (
                  <g key={p.name} {...show(`${r.label}: ${p.name} ${p.n} of ${total} runs (${(share * 100).toFixed(0)}%)`)}>
                    <rect x={x0} y={y} width={Math.max(w - 2, 0.5)} height={barH} rx={3} fill={p.color} />
                    {w > 46 && (
                      <text x={x0 + (w - 2) / 2} y={y + barH / 2 + 4} textAnchor="middle" style={{ fill: p.color === 'var(--seq-1)' ? '#191919' : '#ffffff', fontWeight: 600 }}>
                        {(share * 100).toFixed(0)}%
                      </text>
                    )}
                  </g>
                )
              })}
            </g>
          )
        })}
      </svg>
      {node}
    </div>
  )
}

export interface Column { label: string; value: number; n: number }

/** Vertical bars on a 0..1 axis, with the number of runs under each bar. */
export function Columns({ cols, color, reference }: { cols: Column[]; color: string; reference?: number }) {
  const { show, node } = useTip()
  const W = 480, H = 250, left = 40, right = 12, top = 14, bottom = 46
  const bw = (W - left - right) / cols.length
  const y = (v: number) => top + (1 - v) * (H - top - bottom)
  return (
    <div className="chart">
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label="Bar chart">
        {[0, 0.25, 0.5, 0.75, 1].map((t) => (
          <g key={t}>
            <line className="gridline" x1={left} x2={W - right} y1={y(t)} y2={y(t)} />
            <text x={left - 8} y={y(t) + 4} textAnchor="end">{(t * 100).toFixed(0)}%</text>
          </g>
        ))}
        {reference != null && <line x1={left} x2={W - right} y1={y(reference)} y2={y(reference)} stroke="var(--text-secondary)" strokeDasharray="4 4" />}
        {cols.map((c, i) => {
          const w = Math.min(bw - 14, 46), x0 = left + i * bw + (bw - w) / 2, h = Math.max(y(0) - y(c.value), 1)
          return (
            <g key={c.label} {...show(`Confidence ${c.label}: ${(c.value * 100).toFixed(0)}% correct, ${c.n} runs`)}>
              <rect x={left + i * bw} y={top} width={bw} height={H - top - bottom} fill="transparent" />
              <path d={`M${x0},${y(0)} v-${Math.max(h - 4, 0)} q0,-4 4,-4 h${w - 8} q4,0 4,4 v${Math.max(h - 4, 0)} z`} fill={color} />
              <text className="strong" x={x0 + w / 2} y={y(c.value) - 6} textAnchor="middle">{(c.value * 100).toFixed(0)}%</text>
              <text x={x0 + w / 2} y={H - bottom + 16} textAnchor="middle">{c.label}</text>
              <text x={x0 + w / 2} y={H - bottom + 32} textAnchor="middle">n = {c.n}</text>
            </g>
          )
        })}
      </svg>
      {node}
    </div>
  )
}

export function Legend({ items }: { items: { name: string; color: string }[] }): ReactNode {
  return (
    <div className="legend">
      {items.map((i) => (
        <span key={i.name}><i style={{ background: i.color }} />{i.name}</span>
      ))}
    </div>
  )
}
