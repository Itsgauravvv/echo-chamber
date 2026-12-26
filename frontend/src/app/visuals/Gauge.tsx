import type { ReactNode } from 'react';

const R = 47;
const SWEEP = 270;
const GAP = 7; // degrees between two parts
const at = (degrees: number) => {
  const a = ((degrees + 135) * Math.PI) / 180;
  return `${50 + R * Math.cos(a)} ${50 + R * Math.sin(a)}`;
};

/** The level of pressure, 0 to 5, as a dial around whatever is inside. */
export function Gauge({ level, children }: { level: number; children: ReactNode }) {
  const part = SWEEP / 5;
  return (
    <span
      role="img"
      aria-label={`Pressure level ${level} of 5`}
      className="relative grid aspect-square place-items-center p-[11%]"
    >
      <svg viewBox="0 0 100 100" className="absolute inset-0 size-full" aria-hidden="true">
        {[1, 2, 3, 4, 5].map((n) => (
          <path
            key={n}
            d={`M${at((n - 1) * part + GAP / 2)}A${R} ${R} 0 0 1 ${at(n * part - GAP / 2)}`}
            fill="none"
            strokeWidth={3}
            strokeLinecap="round"
            className="transition-[stroke] duration-300"
            stroke={n <= level ? 'var(--ink)' : 'var(--line-2)'}
          />
        ))}
      </svg>
      {children}
    </span>
  );
}
