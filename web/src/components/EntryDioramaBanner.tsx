import { useTranslation } from 'react-i18next'
import { usePreferences } from '../lib/preferences'

export function EntryDioramaBanner() {
  const { t } = useTranslation()
  const { theme } = usePreferences()
  const isDark = theme === 'dark'

  return (
    <section
      data-testid="entry-diorama"
      aria-label={t('diorama.entryAlt')}
      className="card overflow-hidden p-0"
    >
      <div className="relative bg-sky-t1">
        <svg
          viewBox="0 0 960 220"
          role="img"
          aria-label={t('diorama.entryAlt')}
          className="block h-40 w-full sm:h-52"
          preserveAspectRatio="xMidYMax slice"
        >
          {/* Sky */}
          <rect
            x="0"
            y="0"
            width="960"
            height="220"
            fill={isDark ? 'var(--color-sky-t3)' : 'var(--color-sky-t1)'}
          />
          {/* Sun or Moon + Stars */}
          {isDark ? (
            <g>
              <circle
                cx="820"
                cy="54"
                r="22"
                fill="var(--color-window-lit)"
                stroke="var(--color-outline)"
                strokeWidth="3"
              />
              <circle cx="830" cy="48" r="18" fill="var(--color-sky-t3)" />
              <circle cx="140" cy="42" r="3" fill="var(--color-window-lit)" />
              <circle cx="290" cy="64" r="2.5" fill="var(--color-window-lit)" />
              <circle cx="520" cy="36" r="3" fill="var(--color-window-lit)" />
              <circle cx="670" cy="58" r="2.5" fill="var(--color-window-lit)" />
              <circle cx="890" cy="82" r="2.5" fill="var(--color-window-lit)" />
            </g>
          ) : (
            <g>
              <circle
                cx="820"
                cy="56"
                r="26"
                fill="var(--color-status-alert)"
                stroke="var(--color-outline)"
                strokeWidth="3"
              />
              <rect
                x="110"
                y="42"
                width="96"
                height="24"
                rx="12"
                fill="var(--color-surface)"
                stroke="var(--color-outline)"
                strokeWidth="2.5"
              />
              <rect
                x="560"
                y="34"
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
            d="M 0 185 Q 240 120 480 165 T 960 155 L 960 220 L 0 220 Z"
            fill="var(--color-hill-shade)"
            stroke="var(--color-outline)"
            strokeWidth="3"
          />
          {/* Foreground hill */}
          <path
            d="M 0 198 Q 300 148 560 182 T 960 176 L 960 220 L 0 220 Z"
            fill="var(--color-hill)"
            stroke="var(--color-outline)"
            strokeWidth="3"
          />

          {/* Cookie Factory Building */}
          <g transform="translate(300, 62)">
            {/* Chimney + gentle puff */}
            <rect
              x="284"
              y="-14"
              width="34"
              height="52"
              fill="var(--color-factory-roof)"
              stroke="var(--color-outline)"
              strokeWidth="3"
            />
            <circle
              cx="301"
              cy="-28"
              r="11"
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
            {/* Belt inside window */}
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
            {/* Little cookies riding the belt */}
            <g className="diorama-cookie-1x">
              <rect
                x="38"
                y="76"
                width="20"
                height="11"
                rx="4"
                fill="var(--color-cookie)"
                stroke="var(--color-outline)"
                strokeWidth="2"
              />
              <line x1="40" y1="81.5" x2="56" y2="81.5" stroke="var(--color-cookie-cream)" strokeWidth="2.5" />
              <rect
                x="88"
                y="76"
                width="20"
                height="11"
                rx="4"
                fill="var(--color-cookie)"
                stroke="var(--color-outline)"
                strokeWidth="2"
              />
              <line x1="90" y1="81.5" x2="106" y2="81.5" stroke="var(--color-cookie-cream)" strokeWidth="2.5" />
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
            <line x1="244" y1="84" x2="326" y2="84" stroke="var(--color-outline-soft)" strokeWidth="2" />
            <line x1="244" y1="104" x2="326" y2="104" stroke="var(--color-outline-soft)" strokeWidth="2" />
          </g>
        </svg>
      </div>
    </section>
  )
}
