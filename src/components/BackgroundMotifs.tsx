'use client';

import React from 'react';

interface BackgroundMotifsProps {
  paused: boolean;
}

/**
 * Ambient decorative Liquid Glass backdrop: slow-drifting silver/slate bokeh orbs,
 * fluid wave ribbons, and minimalist feline & wellness line-art SVGs positioned both in
 * viewport margins and drifting behind frosted glass panels for genuine glass refraction.
 */
export function BackgroundMotifs({ paused }: BackgroundMotifsProps) {
  return (
    <div
      aria-hidden="true"
      data-motion-paused={paused ? 'true' : 'false'}
      className="pointer-events-none fixed inset-0 z-0 overflow-hidden select-none isolate"
    >
      {/* Layer 1: Cool Silver-Slate Depth Bokeh & Flowing Liquid Wave Ribbons behind Frosted Glass */}
      <svg
        viewBox="0 0 1440 900"
        preserveAspectRatio="xMidYMid slice"
        className="h-full w-full opacity-95 dark:opacity-65"
      >
        <defs>
          <radialGradient id="causticSilver" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="#94a3b8" stopOpacity="0.28" />
            <stop offset="52%" stopColor="#cbd5e1" stopOpacity="0.16" />
            <stop offset="100%" stopColor="#cbd5e1" stopOpacity="0" />
          </radialGradient>
          <radialGradient id="causticHighlight" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="#ffffff" stopOpacity="0.92" />
            <stop offset="48%" stopColor="#f1f5f9" stopOpacity="0.46" />
            <stop offset="100%" stopColor="#e2e8f0" stopOpacity="0" />
          </radialGradient>
          <radialGradient id="causticSlateDeep" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="#64748b" stopOpacity="0.20" />
            <stop offset="55%" stopColor="#94a3b8" stopOpacity="0.10" />
            <stop offset="100%" stopColor="#cbd5e1" stopOpacity="0" />
          </radialGradient>
          <linearGradient id="ribbonSilver" x1="0%" y1="0%" x2="100%" y2="0%">
            <stop offset="0%" stopColor="#94a3b8" stopOpacity="0.04" />
            <stop offset="35%" stopColor="#64748b" stopOpacity="0.16" />
            <stop offset="68%" stopColor="#94a3b8" stopOpacity="0.14" />
            <stop offset="100%" stopColor="#cbd5e1" stopOpacity="0.03" />
          </linearGradient>
        </defs>

        <g className="ambient-drift ambient-drift-a">
          <ellipse cx="210" cy="180" rx="340" ry="240" fill="url(#causticSilver)" />
          <ellipse cx="640" cy="130" rx="360" ry="220" fill="url(#causticHighlight)" />
        </g>
        <g className="ambient-drift ambient-drift-b">
          <ellipse cx="1220" cy="260" rx="380" ry="290" fill="url(#causticSlateDeep)" />
        </g>
        <g className="ambient-drift ambient-drift-c">
          <ellipse cx="780" cy="700" rx="460" ry="270" fill="url(#causticSilver)" />
          <path
            d="M -120 385 C 220 270 520 510 860 390 C 1140 295 1320 430 1560 340"
            fill="none"
            stroke="url(#ribbonSilver)"
            strokeWidth="52"
            strokeLinecap="round"
          />
          <path
            d="M -80 615 C 260 515 620 710 980 580 C 1220 495 1380 570 1540 535"
            fill="none"
            stroke="url(#ribbonSilver)"
            strokeWidth="36"
            strokeLinecap="round"
          />
        </g>
      </svg>

      {/* Layer 2: Minimalist Moving Feline, Water & Botanical Decorative SVGs */}
      <svg
        viewBox="0 0 1440 900"
        preserveAspectRatio="xMidYMid slice"
        className="absolute inset-0 h-full w-full text-slate-600/[0.28] dark:text-slate-300/[0.16]"
        fill="none"
      >
        {/* Top-Right Floating Feline Ear & Whisker Contour */}
        <g className="ambient-drift ambient-drift-motif-1">
          <g transform="translate(1165, 88) rotate(8)">
            <path
              d="M 18 112 C 18 76 28 32 46 18 C 60 28 74 52 84 68 C 102 62 126 62 144 68 C 154 52 168 28 182 18 C 200 32 210 76 210 112 C 212 152 178 186 114 186 C 50 186 16 152 18 112 Z"
              fill="currentColor"
              fillOpacity="0.16"
              stroke="currentColor"
              strokeWidth="1.9"
              strokeLinecap="round"
            />
            <path
              d="M -22 122 Q 20 116 48 120 M -30 142 Q 16 138 44 136 M 250 122 Q 208 116 180 120 M 258 142 Q 212 138 184 136"
              stroke="currentColor"
              strokeWidth="1.5"
              strokeLinecap="round"
              opacity="0.82"
            />
          </g>
        </g>

        {/* Bottom-Left Calm Concentric Hydration Water Ripple + Droplet */}
        <g className="ambient-drift ambient-drift-motif-2">
          <g transform="translate(108, 695)">
            <circle cx="0" cy="0" r="68" stroke="currentColor" strokeWidth="1.7" opacity="0.85" />
            <circle
              cx="0"
              cy="0"
              r="112"
              stroke="currentColor"
              strokeWidth="1.35"
              strokeDasharray="7 9"
              opacity="0.72"
            />
            <circle cx="0" cy="0" r="158" stroke="currentColor" strokeWidth="1.15" opacity="0.52" />
            <path
              d="M 0 -24 C 13 -5 20 7 20 16 C 20 27 11 35 0 35 C -11 35 -20 27 -20 16 C -20 7 -13 -5 0 -24 Z"
              fill="currentColor"
              fillOpacity="0.22"
              stroke="currentColor"
              strokeWidth="1.8"
            />
          </g>
        </g>

        {/* Sweeping Mid-Canvas Silk Curve & Floating Botanical Catnip Leaves */}
        <g className="ambient-drift ambient-drift-motif-3">
          <path
            d="M -60 445 C 180 390 380 495 650 440 C 920 385 1140 485 1500 410"
            stroke="currentColor"
            strokeWidth="1.75"
            opacity="0.65"
          />
          <g transform="translate(56, 250) rotate(-18)">
            <path
              d="M 0 76 C 4 40 28 12 64 0 C 66 38 44 68 0 76 Z"
              fill="currentColor"
              fillOpacity="0.18"
              stroke="currentColor"
              strokeWidth="1.75"
            />
            <path d="M 0 76 Q 30 42 62 2" stroke="currentColor" strokeWidth="1.3" opacity="0.72" />
          </g>
          <g transform="translate(880, 170) rotate(22)">
            <path
              d="M 0 58 C 4 30 22 10 48 0 C 50 28 32 52 0 58 Z"
              fill="currentColor"
              fillOpacity="0.16"
              stroke="currentColor"
              strokeWidth="1.5"
            />
          </g>
        </g>

        {/* Floating Minimalist Paw-Pad Emblem Lower Right */}
        <g className="ambient-drift ambient-drift-motif-4">
          <g transform="translate(1310, 680) rotate(14)">
            <ellipse cx="0" cy="20" rx="21" ry="16" fill="currentColor" fillOpacity="0.18" stroke="currentColor" strokeWidth="1.7" />
            <ellipse cx="-27" cy="-7" rx="8.5" ry="11.5" transform="rotate(-18 -27 -7)" fill="currentColor" fillOpacity="0.18" stroke="currentColor" strokeWidth="1.6" />
            <ellipse cx="-9" cy="-19" rx="8.5" ry="12" transform="rotate(-6 -9 -19)" fill="currentColor" fillOpacity="0.18" stroke="currentColor" strokeWidth="1.6" />
            <ellipse cx="11" cy="-19" rx="8.5" ry="12" transform="rotate(6 11 -19)" fill="currentColor" fillOpacity="0.18" stroke="currentColor" strokeWidth="1.6" />
            <ellipse cx="29" cy="-6" rx="8.5" ry="11.5" transform="rotate(18 29 -6)" fill="currentColor" fillOpacity="0.18" stroke="currentColor" strokeWidth="1.6" />
          </g>
        </g>
      </svg>
    </div>
  );
}
