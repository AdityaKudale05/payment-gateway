import React, { useEffect, useRef, useState } from "react";
import { decimalsFor, formatCompact, formatMoney } from "../money.js";

const HEIGHT = 240;
const PAD = { top: 12, right: 4, bottom: 26, left: 56 };

// Series dates are UTC days; format them as such so no zone shifts the label.
const dayLabel = (date, options) =>
  new Date(`${date}T00:00:00Z`).toLocaleDateString(undefined, { timeZone: "UTC", ...options });
const short = (date) => dayLabel(date, { day: "numeric", month: "short" });
const long = (date) => dayLabel(date, { weekday: "short", day: "numeric", month: "short" });

// Round tick values (1, 2, 2.5 or 5 x 10^n) in minor units, each a whole number of
// major units so the labels stay short.
function ticksFor(max, currency) {
  const unit = 10 ** decimalsFor(currency);
  const rough = Math.max(max / 4, unit);
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * power).find((s) => s >= rough && s % unit === 0);
  const count = Math.max(1, Math.ceil(max / step));
  return Array.from({ length: count + 1 }, (_, i) => i * step);
}

function column(x, y, width, height) {
  const r = Math.min(4, width / 2, height);
  return `M${x} ${y + height}V${y + r}q0 ${-r} ${r} ${-r}h${width - 2 * r}q${r} 0 ${r} ${r}V${y + height}z`;
}

export default function RevenueChart({ series, currency }) {
  const box = useRef(null);
  const [width, setWidth] = useState(0);
  const [active, setActive] = useState(null);

  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    observer.observe(box.current);
    return () => observer.disconnect();
  }, []);
  useEffect(() => {
    setActive(null);
  }, [series]);

  const ticks = ticksFor(Math.max(...series.map((d) => d.gross_minor)), currency);
  const top = ticks[ticks.length - 1];
  const plotWidth = Math.max(0, width - PAD.left - PAD.right);
  const plotHeight = HEIGHT - PAD.top - PAD.bottom;
  const band = plotWidth / series.length;
  const bar = Math.min(24, Math.max(1, band - 2));
  const y = (v) => PAD.top + plotHeight * (1 - v / top);
  const labelEvery = Math.max(1, Math.ceil(series.length / Math.max(1, plotWidth / 76)));

  function onKeyDown(e) {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
    if (!step) return;
    e.preventDefault();
    setActive((i) =>
      i == null ? series.length - 1 : Math.min(series.length - 1, Math.max(0, i + step))
    );
  }

  const point = active == null ? null : series[active];
  const tipX = active == null ? 0 : PAD.left + band * (active + 0.5);

  return (
    <div
      ref={box}
      className="chart"
      role="group"
      tabIndex={0}
      aria-label="Gross sales per day. Use the left and right arrow keys to read each day."
      onKeyDown={onKeyDown}
      onFocus={(e) => e.target.matches(":focus-visible") && setActive((i) => i ?? series.length - 1)}
      onBlur={() => setActive(null)}
      onPointerLeave={() => setActive(null)}
    >
      {width > 0 && (
        <svg width={width} height={HEIGHT} aria-hidden="true">
          {ticks.map((t) => (
            <g key={t}>
              <line
                className={t === 0 ? "axis" : "grid"}
                x1={PAD.left}
                x2={width - PAD.right}
                y1={y(t)}
                y2={y(t)}
              />
              <text x={PAD.left - 10} y={y(t)} dy="0.32em" textAnchor="end">
                {formatCompact(t, currency)}
              </text>
            </g>
          ))}
          {series.map((d, i) => (
            <g key={d.date}>
              {d.gross_minor > 0 && (
                <path
                  className={active === i ? "bar on" : "bar"}
                  d={column(
                    PAD.left + band * i + (band - bar) / 2,
                    y(d.gross_minor),
                    bar,
                    plotHeight + PAD.top - y(d.gross_minor)
                  )}
                />
              )}
              {/* Counted back from today, so the latest day is always labelled. */}
              {(series.length - 1 - i) % labelEvery === 0 && band * (i + 0.5) > 14 && (
                <text
                  x={i === series.length - 1 ? width - PAD.right : PAD.left + band * (i + 0.5)}
                  y={HEIGHT - 6}
                  textAnchor={i === series.length - 1 ? "end" : "middle"}
                >
                  {short(d.date)}
                </text>
              )}
              <rect
                x={PAD.left + band * i}
                y={PAD.top}
                width={band}
                height={plotHeight}
                fill="transparent"
                onPointerEnter={() => setActive(i)}
              />
            </g>
          ))}
        </svg>
      )}
      <div
        className="tip"
        role="status"
        hidden={!point}
        style={{ left: Math.min(Math.max(tipX, 80), Math.max(80, width - 80)) }}
      >
        {point && (
          <>
            <strong>{formatMoney(point.gross_minor, currency)}</strong>
            <span>
              {point.orders} {point.orders === 1 ? "order" : "orders"}, {long(point.date)}
            </span>
          </>
        )}
      </div>
    </div>
  );
}
