import { useLayoutEffect, useRef, useState } from "react";
import { formatMonth, formatNumber } from "@/lib/utils";

const H = 168;
const PAD = { top: 18, right: 8, bottom: 22, left: 34 };

/** Maximum de l'axe : graduations 0 / milieu / max toujours entières (on compte des personnes). */
function niceMax(v: number) {
  if (v <= 4) return 4;
  const half = v / 2;
  const pow = 10 ** Math.floor(Math.log10(half));
  const step = [1, 2, 3, 4, 5, 6, 8, 10].map((s) => s * pow).find((s) => s >= half && Number.isInteger(s)) ?? 10 * pow;
  return step * 2;
}

/** Colonne à extrémité arrondie (4 px), base carrée posée sur l'axe. */
function columnPath(x: number, y: number, w: number, base: number) {
  const h = base - y;
  if (h <= 0) return "";
  const r = Math.min(4, h, w / 2);
  return `M${x},${base}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${base}Z`;
}

/** Une série mensuelle (petits multiples : une couleur, pas de légende, le titre nomme la série). */
export function MonthlyColumns({ label, months, values }: { label: string; months: string[]; values: number[] }) {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(560);
  const [hover, setHover] = useState<number | null>(null);

  useLayoutEffect(() => {
    const el = ref.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(([entry]) => setWidth(Math.max(240, entry.contentRect.width)));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const n = values.length;
  const max = niceMax(Math.max(...values, 0));
  const plotW = width - PAD.left - PAD.right;
  const base = H - PAD.bottom;
  const band = plotW / Math.max(n, 1);
  const barW = Math.min(24, band * 0.62);
  const y = (v: number) => PAD.top + (1 - v / max) * (base - PAD.top);
  const xBar = (i: number) => PAD.left + i * band + (band - barW) / 2;
  const everyOther = band < 34;
  const total = values.reduce((a, b) => a + b, 0);
  const last = n - 1;

  return (
    <figure className="min-w-0">
      <figcaption className="mb-2 flex items-baseline justify-between gap-2">
        <span className="text-sm font-medium text-foreground">{label}</span>
        <span className="text-xs text-subtle">{formatNumber(total)} sur 12 mois</span>
      </figcaption>
      <div ref={ref} className="relative" onMouseLeave={() => setHover(null)}>
        <svg width={width} height={H} role="img" aria-label={`${label} par mois sur 12 mois`} className="block max-w-full">
          {[0, max / 2, max].map((t) => (
            <g key={t}>
              <line x1={PAD.left} x2={width - PAD.right} y1={y(t)} y2={y(t)} className="stroke-chart-grid" strokeWidth={1} />
              <text x={PAD.left - 6} y={y(t)} dy="0.32em" textAnchor="end" className="fill-subtle text-[10px]">
                {formatNumber(t, { compact: true })}
              </text>
            </g>
          ))}
          {values.map((v, i) => (
            <path key={months[i]} d={columnPath(xBar(i), y(v), barW, base)}
              className="fill-chart" opacity={hover === null || hover === i ? 1 : 0.45} />
          ))}
          {values[last] > 0 && (
            <text x={xBar(last) + barW / 2} y={y(values[last]) - 5} textAnchor="middle" className="fill-foreground text-[10px] font-medium">
              {formatNumber(values[last], { compact: true })}
            </text>
          )}
          {months.map((m, i) =>
            everyOther && i % 2 !== last % 2 ? null : (
              <text key={m} x={xBar(i) + barW / 2} y={H - 6} textAnchor="middle" className="fill-subtle text-[10px]">
                {formatMonth(m)}
              </text>
            ),
          )}
          {values.map((_, i) => (
            <rect key={`hit-${months[i]}`} x={PAD.left + i * band} y={PAD.top} width={band} height={base - PAD.top}
              fill="transparent" onMouseEnter={() => setHover(i)} />
          ))}
        </svg>
        {hover !== null && (
          <div
            role="tooltip"
            className="pointer-events-none absolute z-10 -translate-x-1/2 -translate-y-full rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs shadow-md"
            style={{ left: xBar(hover) + barW / 2, top: Math.max(y(values[hover]) - 6, 14) }}
          >
            <span className="text-muted">{formatMonth(months[hover], true)}</span>
            <span className="ml-2 font-semibold text-foreground">{formatNumber(values[hover])}</span>
          </div>
        )}
      </div>
      <details className="mt-1">
        <summary className="cursor-pointer text-xs text-subtle hover:text-foreground">Voir les données</summary>
        <table className="mt-2 w-full text-xs">
          <thead>
            <tr className="text-left text-subtle">
              <th className="py-1 font-medium">Mois</th>
              <th className="py-1 text-right font-medium">{label}</th>
            </tr>
          </thead>
          <tbody>
            {months.map((m, i) => (
              <tr key={m} className="border-t border-border">
                <td className="py-1">{formatMonth(m, true)}</td>
                <td className="py-1 text-right tabular-nums">{formatNumber(values[i])}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
