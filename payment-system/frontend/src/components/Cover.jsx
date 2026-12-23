import React from "react";

// Products have no photos, so each gets artwork drawn from its id: the same
// product always looks the same, everywhere it appears.
const PALETTES = [
  ["#dce5fb", "#2350d8", "#f4b942"],
  ["#f7ded0", "#c9502b", "#1d2b4a"],
  ["#d6eadf", "#1b6a4d", "#f2c75c"],
  ["#fbe6bd", "#1d2b4a", "#dd6a35"],
  ["#d3e9ed", "#12606e", "#ff8357"],
];

const SHAPES = [
  ([, a, b]) => (
    <>
      <path d="M0 180V60a120 120 0 0 1 120 120z" fill={a} />
      <path d="M120 180V60a120 120 0 0 1 120 120z" fill={b} />
      <path d="M240 180V60a120 120 0 0 1 120 120z" fill={a} />
      <circle cx="262" cy="34" r="18" fill={a} />
    </>
  ),
  ([, a, b], h) => {
    const r = 50 + ((h >>> 12) % 4) * 8;
    return (
      <>
        <circle cx="128" cy="92" r={r} fill={a} />
        <circle cx={128 + r * 1.15} cy="92" r={r} fill={b} style={{ mixBlendMode: "multiply" }} />
      </>
    );
  },
  ([, a, b], h) =>
    [0, 1, 2, 3, 4].map((i) => {
      const height = 40 + ((h >>> (i * 4 + 8)) % 8) * 14;
      return (
        <rect
          key={i}
          x={26 + i * 56}
          y={180 - height}
          width="44"
          height={height}
          fill={i === (h >>> 5) % 5 ? b : a}
        />
      );
    }),
  ([, a, b]) => (
    <g fill="none" strokeWidth="17">
      <circle cx="320" cy="180" r="42" stroke={b} />
      <circle cx="320" cy="180" r="82" stroke={a} />
      <circle cx="320" cy="180" r="122" stroke={a} />
      <circle cx="320" cy="180" r="162" stroke={a} />
    </g>
  ),
  ([, a, b]) => (
    <>
      <path d="M-10 190 110 -10h52L42 190z" fill={a} />
      <path d="M94 190 214 -10h26L120 190z" fill={b} />
      <path d="M172 190 292 -10h52L224 190z" fill={a} />
    </>
  ),
];

function hash(text) {
  let h = 2166136261;
  for (const ch of text) h = Math.imul(h ^ ch.charCodeAt(0), 16777619);
  return h >>> 0;
}

export default function Cover({ id }) {
  const h = hash(id);
  const palette = PALETTES[h % PALETTES.length];
  const draw = SHAPES[(h >>> 8) % SHAPES.length];
  return (
    <svg className="cover" viewBox="0 0 320 180" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
      <rect width="320" height="180" fill={palette[0]} />
      <g transform={h & 16 ? "translate(320 0) scale(-1 1)" : undefined}>{draw(palette, h)}</g>
    </svg>
  );
}
