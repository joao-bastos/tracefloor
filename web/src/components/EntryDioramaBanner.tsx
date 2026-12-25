import { useId } from 'react'
import { useTranslation } from 'react-i18next'
import { usePreferences } from '../lib/preferences'

export function EntryDioramaBanner() {
  const { t } = useTranslation()
  const { theme } = usePreferences()
  const isDark = theme === 'dark'
  const clipId = useId()

  return (
    <section
      data-testid="entry-diorama"
      aria-label={t('diorama.entryAlt')}
      className="card overflow-hidden p-0"
    >
      <div className={isDark ? 'bg-sky-t3' : 'bg-sky-t1'}>
        <svg
          viewBox="0 0 1200 220"
          role="img"
          aria-label={t('diorama.entryAlt')}
          className="block h-44 w-full sm:h-56"
          preserveAspectRatio="xMidYMid meet"
        >
          <defs>
            <clipPath id={clipId}>
              <rect x="24" y="64" width="192" height="34" rx="2" />
            </clipPath>
          </defs>

          {/* Sky */}
          <rect
            x="0"
            y="0"
            width="1200"
            height="220"
            fill={isDark ? 'var(--color-sky-t3)' : 'var(--color-sky-t1)'}
          />

          {/* Sun or Crescent Moon + Stars */}
          {isDark ? (
            <g data-testid="entry-sky-celestial">
              <path
                d="M 1038 30 A 22 22 0 1 0 1052 68 A 17 17 0 1 1 1038 30 Z"
                fill="var(--color-window-lit)"
                stroke="var(--color-outline)"
                strokeWidth="3"
                strokeLinejoin="round"
              />
              <circle cx="150" cy="40" r="3" fill="var(--color-window-lit)" />
              <circle cx="310" cy="62" r="2.5" fill="var(--color-window-lit)" />
              <circle cx="620" cy="34" r="3" fill="var(--color-window-lit)" />
              <circle cx="840" cy="54" r="2.5" fill="var(--color-window-lit)" />
              <circle cx="1110" cy="76" r="2.5" fill="var(--color-window-lit)" />
            </g>
          ) : (
            <g data-testid="entry-sky-celestial">
              <circle
                cx="1040"
                cy="54"
                r="24"
                fill="var(--color-status-alert)"
                stroke="var(--color-outline)"
                strokeWidth="3"
              />
              <rect
                x="110"
                y="40"
                width="102"
                height="24"
                rx="12"
                fill="var(--color-surface)"
                stroke="var(--color-outline)"
                strokeWidth="2.5"
              />
              <rect
                x="760"
                y="32"
                width="116"
                height="26"
                rx="13"
                fill="var(--color-surface)"
                stroke="var(--color-outline)"
                strokeWidth="2.5"
              />
            </g>
          )}

          {/* Background hill */}
          <path
            d="M 0 185 Q 300 120 600 165 T 1200 155 L 1200 220 L 0 220 Z"
            fill="var(--color-hill-shade)"
            stroke="var(--color-outline)"
            strokeWidth="3"
          />
          {/* Foreground hill */}
          <path
            d="M 0 198 Q 360 148 680 182 T 1200 176 L 1200 220 L 0 220 Z"
            fill="var(--color-hill)"
            stroke="var(--color-outline)"
            strokeWidth="3"
          />

          {/* Cookie Factory Building */}
          <g transform="translate(425, 72)">
            {/* Chimney + gentle puff (safely inside top margin even when rising) */}
            <rect
              x="284"
              y="-12"
              width="34"
              height="52"
              fill="var(--color-factory-roof)"
              stroke="var(--color-outline)"
              strokeWidth="3"
            />
            <circle
              cx="301"
              cy="-24"
              r="10"
              fill="var(--color-surface)"
              stroke="var(--color-outline)"
              strokeWidth="2.5"
              className="diorama-smoke"
            />
            {/* Sawtooth roof */}
            <polygon
              points="0,42 70,12 70,42 150,12 150,42 230,12 230,42 350,42"
              fill="var(--color-factory-roof)"
              stroke="var(--color-outline)"
              strokeWidth="3"
              strokeLinejoin="round"
            />
            {/* Main wall */}
            <rect
              x="0"
              y="42"
              width="350"
              height="86"
              rx="4"
              fill="var(--color-factory-wall)"
              stroke="var(--color-outline)"
              strokeWidth="3"
            />
            {/* Conveyor window strip */}
            <rect
              x="22"
              y="62"
              width="196"
              height="38"
              rx="4"
              fill={isDark ? 'var(--color-window-lit)' : 'var(--color-surface)'}
              stroke="var(--color-outline)"
              strokeWidth="3"
            />
            {/* Belt + clipped cookies strictly inside the window frame */}
            <g clipPath={`url(#${clipId})`}>
              <line
                x1="30"
                y1="90"
                x2="210"
                y2="90"
                stroke="var(--color-belt)"
                strokeWidth="6"
                strokeDasharray="10 6"
                className="diorama-belt-1x"
              />
              <g className="diorama-cookie-1x">
                <rect
                  x="-12"
                  y="76"
                  width="20"
                  height="11"
                  rx="4"
                  fill="var(--color-cookie)"
                  stroke="var(--color-outline)"
                  strokeWidth="2"
                />
                <line
                  x1="-10"
                  y1="81.5"
                  x2="6"
                  y2="81.5"
                  stroke="var(--color-cookie-cream)"
                  strokeWidth="2.5"
                />
                <rect
                  x="48"
                  y="76"
                  width="20"
                  height="11"
                  rx="4"
                  fill="var(--color-cookie)"
                  stroke="var(--color-outline)"
                  strokeWidth="2"
                />
                <line
                  x1="50"
                  y1="81.5"
                  x2="66"
                  y2="81.5"
                  stroke="var(--color-cookie-cream)"
                  strokeWidth="2.5"
                />
                <rect
                  x="108"
                  y="76"
                  width="20"
                  height="11"
                  rx="4"
                  fill="var(--color-cookie)"
                  stroke="var(--color-outline)"
                  strokeWidth="2"
                />
                <line
                  x1="110"
                  y1="81.5"
                  x2="126"
                  y2="81.5"
                  stroke="var(--color-cookie-cream)"
                  strokeWidth="2.5"
                />
              </g>
            </g>
            {/* Loading dock door */}
            <rect
              x="244"
              y="62"
              width="82"
              height="66"
              rx="3"
              fill="var(--color-surface-sunken)"
              stroke="var(--color-outline)"
              strokeWidth="3"
            />
            <line
              x1="244"
              y1="84"
              x2="326"
              y2="84"
              stroke="var(--color-outline-soft)"
              strokeWidth="2"
            />
            <line
              x1="244"
              y1="104"
              x2="326"
              y2="104"
              stroke="var(--color-outline-soft)"
              strokeWidth="2"
            />
          </g>
        </svg>
      </div>
    </section>
  )
}
