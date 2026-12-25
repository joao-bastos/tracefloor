import { AlertTriangle, Pause, Play } from 'lucide-react'
import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import type { Game, Line } from '../api/client'
import {
  computeLineVisual,
  computeStationCue,
  selectLineIncident,
} from '../lib/dioramaState'
import { integer, NO_VALUE, percent } from '../lib/format'
import { usePreferences } from '../lib/preferences'
import { StarRating } from './StarRating'
import { StationBox } from './StationBox'

const FACTORS = ['availability', 'performance', 'quality'] as const
const COOKIE_OFFSETS = [-40, 20, 80, 140, 200, 260, 320, 380, 440, 500, 560, 620] as const
const LAMP_FILL = {
  stopped: 'var(--color-status-stopped)',
  alert: 'var(--color-status-alert)',
  none: 'var(--color-status-ok-bg)',
} as const
const HALTED_LAMP = {
  starved: 'stopped',
  maintenance: 'alert',
  setup: 'alert',
  stopped: 'stopped',
  paused: 'none',
  idle: 'none',
  running: 'none',
} as const

function resolveLampKey(cue: ReturnType<typeof computeStationCue>): keyof typeof LAMP_FILL {
  if (cue.lamp !== 'none') return cue.lamp
  return cue.haltedKind ? HALTED_LAMP[cue.haltedKind] : 'none'
}

export function FactoryDiorama({
  game,
  speed,
  finished,
  pausingLineId,
  onTogglePause,
}: {
  game: Game
  speed: '1x' | '5x'
  finished: boolean
  pausingLineId: string | null
  onTogglePause: (lineId: string, paused: boolean) => void
}) {
  const { t } = useTranslation()
  const { theme } = usePreferences()
  const [mobileLineId, setMobileLineId] = useState<string>(game.lines[0]?.line_id ?? 'L1')

  const skyKey = game.shift ?? 'idle'
  const isNight = game.shift === 'T3' || theme === 'dark'
  const skyBg =
    game.shift === 'T3'
      ? 'bg-sky-t3 text-sky-t3-text'
      : game.shift === 'T2'
        ? 'bg-sky-t2 text-text-primary'
        : 'bg-sky-t1 text-text-primary'

  return (
    <div data-testid="factory-diorama" className="grid gap-5">
      {/* Illustrated sky header showing shift atmosphere (T1/T2/T3) + plant stars/OEE */}
      <section
        aria-label={t('diorama.sceneAlt')}
        className={`card overflow-hidden p-0 ${skyBg}`}
      >
        <div className="flex flex-wrap items-center justify-between gap-3 px-4 pt-3 pb-2">
          <div className="flex items-center gap-2">
            <SkyIcon shift={game.shift} isNight={isNight} />
            <span className="font-display text-base font-bold">{t(`diorama.sky.${skyKey}`)}</span>
          </div>
          <StarRating stars={game.shift_stars} oee={game.plant_oee} scope="plant" />
        </div>
        <svg
          viewBox="0 0 960 54"
          aria-hidden="true"
          className="block h-10 w-full"
          preserveAspectRatio="none"
        >
          <path
            d="M 0 38 Q 220 8 480 28 T 960 22 L 960 54 L 0 54 Z"
            fill="var(--color-hill-shade)"
            stroke="var(--color-outline)"
            strokeWidth="2.5"
          />
          <path
            d="M 0 46 Q 320 20 620 40 T 960 34 L 960 54 L 0 54 Z"
            fill="var(--color-hill)"
            stroke="var(--color-outline)"
            strokeWidth="2.5"
          />
        </svg>
      </section>

      {/* Mobile 390px single-line tab switcher (criterion 12) */}
      <div
        role="tablist"
        aria-label={t('diorama.lineTabs')}
        className="flex md:hidden"
      >
        {game.lines.map((line) => {
          const selected = line.line_id === mobileLineId
          return (
            <button
              key={line.line_id}
              type="button"
              role="tab"
              aria-selected={selected}
              onClick={() => setMobileLineId(line.line_id)}
              className="-ml-0.5 min-h-11 flex-1 border-2 border-outline px-4 font-semibold first:ml-0 first:rounded-l-box last:rounded-r-box aria-selected:bg-outline aria-selected:text-surface"
            >
              {t('plant.line', { number: line.line_id.slice(1) })}
            </button>
          )
        })}
      </div>

      {/* Line diorama cards: single active tab on mobile, both lines stacked on desktop */}
      {game.lines.map((line) => {
        const visibleOnMobile = line.line_id === mobileLineId
        return (
          <div key={line.line_id} className={visibleOnMobile ? 'block' : 'hidden md:block'}>
            <DioramaLineCard
              game={game}
              line={line}
              speed={speed}
              finished={finished}
              pausing={pausingLineId === line.line_id}
              onTogglePause={(paused) => onTogglePause(line.line_id, paused)}
            />
          </div>
        )
      })}
    </div>
  )
}

function DioramaLineCard({
  game,
  line,
  speed,
  finished,
  pausing,
  onTogglePause,
}: {
  game: Game
  line: Line
  speed: '1x' | '5x'
  finished: boolean
  pausing: boolean
  onTogglePause: (paused: boolean) => void
}) {
  const { t, i18n } = useTranslation()
  const language = i18n.resolvedLanguage ?? 'en'
  const headingId = useId()
  const beltClipId = useId()
  const visual = computeLineVisual(game, line)
  const bubble = selectLineIncident(line.line_id, game.open_incidents)
  const started = game.shift !== null
  const animateCues = game.status !== 'finished' && game.shift_in_progress && !line.paused
  const beltClass = visual.beltRunning
    ? speed === '5x'
      ? 'diorama-belt-5x'
      : 'diorama-belt-1x'
    : ''
  const cookieClass = visual.beltRunning
    ? speed === '5x'
      ? 'diorama-cookie-5x'
      : 'diorama-cookie-1x'
    : ''

  return (
    <section
      aria-labelledby={headingId}
      data-testid={line.line_id}
      data-belt-state={visual.beltState}
      className="card grid gap-4"
    >
      <div className="flex flex-wrap items-center gap-2.5">
        <h2 id={headingId} className="text-2xl">
          {t('plant.line', { number: line.line_id.slice(1) })}
        </h2>
        <span className="id-tag">{line.line_id}</span>
        {line.paused && (
          <span className="rounded-box border border-dashed border-outline-soft bg-surface-sunken px-2 py-0.5 font-mono text-xs font-medium text-text-secondary">
            {t('station.live.paused')}
          </span>
        )}
        <StarRating stars={line.stars} oee={line.oee} scope="line" />
        {!finished && (
          <button
            type="button"
            className="btn btn-secondary ml-auto min-h-11 px-3 text-sm"
            aria-pressed={line.paused}
            aria-disabled={pausing}
            onClick={() => !pausing && onTogglePause(!line.paused)}
          >
            {line.paused ? (
              <Play aria-hidden className="size-4" />
            ) : (
              <Pause aria-hidden className="size-4" />
            )}
            {line.paused ? t('plant.resumeLine') : t('plant.pauseLine')}
          </button>
        )}
      </div>

      {bubble && (
        <div
          data-testid={`incident-bubble-${line.line_id}`}
          className="flex flex-wrap items-center gap-2 rounded-box border-2 border-status-stopped bg-status-stopped-bg px-3 py-2 text-sm text-status-stopped-text"
        >
          <AlertTriangle aria-hidden className="size-4 shrink-0" />
          <Link
            to={`/games/${game.game_id}/stations/${bubble.stationId}`}
            className="font-semibold underline underline-offset-2"
          >
            {bubble.incidentId} · {t(`symptom.${bubble.symptom}`)}
          </Link>
          <span className="id-tag">{bubble.stationId}</span>
          {bubble.extraCount > 0 && (
            <span className="ml-auto rounded-box border border-status-stopped bg-surface px-1.5 py-0.5 font-mono text-xs text-text-primary">
              {t('diorama.moreIncidents', { count: bubble.extraCount })}
            </span>
          )}
        </div>
      )}

      {/* Illustrated SVG conveyor belt & machines (decorative visual layer; accessible links below) */}
      <div className="overflow-hidden rounded-box border-2 border-outline bg-surface-sunken">
        <svg
          viewBox="0 0 720 132"
          aria-hidden="true"
          className="block h-28 w-full sm:h-32"
          preserveAspectRatio="xMidYMid meet"
        >
          <defs>
            <clipPath id={beltClipId}>
              <rect x="30" y="64" width="660" height="44" />
            </clipPath>
          </defs>
          {/* Conveyor track */}
          <rect
            x="24"
            y="84"
            width="672"
            height="20"
            rx="10"
            fill="var(--color-belt)"
            stroke="var(--color-outline)"
            strokeWidth="3"
          />
          <line
            x1="36"
            y1="94"
            x2="684"
            y2="94"
            stroke="var(--color-belt-stripe)"
            strokeWidth="6"
            strokeDasharray="16 16"
            className={beltClass}
          />

          {/* Sandwich cookies moving along the full belt when running */}
          {visual.beltRunning && (
            <g clipPath={`url(#${beltClipId})`}>
              <g className={cookieClass}>
                {COOKIE_OFFSETS.map((offset) => (
                  <g key={offset} transform={`translate(${offset}, 72)`}>
                    <rect
                      x="0"
                      y="0"
                      width="22"
                      height="11"
                      rx="4"
                      fill="var(--color-cookie)"
                      stroke="var(--color-outline)"
                      strokeWidth="2"
                    />
                    <line
                      x1="3"
                      y1="5.5"
                      x2="19"
                      y2="5.5"
                      stroke="var(--color-cookie-cream)"
                      strokeWidth="2.5"
                    />
                  </g>
                ))}
              </g>
            </g>
          )}

          {/* 3 Illustrated stations */}
          {line.stations.map((station, idx) => {
            const x = 80 + idx * 240
            const cue = computeStationCue(game, line, station)
            const lampKey = resolveLampKey(cue)
            const lampFill = LAMP_FILL[lampKey]
            return (
              <g key={station.station_id} transform={`translate(${x}, 24)`}>
                {/* Smoke puffs when stopped (animated only during active shift, static when ended) */}
                {cue.smoke && (
                  <g className={animateCues ? 'diorama-smoke' : undefined}>
                    <circle
                      cx="40"
                      cy="-4"
                      r="9"
                      fill="var(--color-smoke)"
                      stroke="var(--color-outline)"
                      strokeWidth="2"
                    />
                    <circle
                      cx="56"
                      cy="-12"
                      r="7"
                      fill="var(--color-smoke)"
                      stroke="var(--color-outline)"
                      strokeWidth="2"
                    />
                  </g>
                )}
                {/* Visual indicator for maintenance, setup, starved, or paused station (crit 8(3)) */}
                {cue.haltedKind === 'maintenance' && (
                  <g data-station-cue="maintenance" transform="translate(0, -14)">
                    <rect
                      x="18"
                      y="0"
                      width="44"
                      height="16"
                      rx="3"
                      fill="var(--color-status-alert)"
                      stroke="var(--color-outline)"
                      strokeWidth="2"
                    />
                    <line
                      x1="28"
                      y1="8"
                      x2="52"
                      y2="8"
                      stroke="var(--color-status-alert-on)"
                      strokeWidth="3"
                    />
                    <circle cx="28" cy="8" r="3" fill="var(--color-status-alert-on)" />
                    <circle cx="52" cy="8" r="3" fill="var(--color-status-alert-on)" />
                  </g>
                )}
                {cue.haltedKind === 'setup' && (
                  <g data-station-cue="setup" transform="translate(0, -14)">
                    <rect
                      x="22"
                      y="0"
                      width="36"
                      height="16"
                      rx="3"
                      fill="var(--color-status-alert)"
                      stroke="var(--color-outline)"
                      strokeWidth="2"
                    />
                    <circle
                      cx="40"
                      cy="8"
                      r="4.5"
                      fill="none"
                      stroke="var(--color-status-alert-on)"
                      strokeWidth="2.5"
                    />
                  </g>
                )}
                {cue.haltedKind === 'starved' && (
                  <g data-station-cue="starved" transform="translate(0, -14)">
                    <polygon
                      points="40,0 52,16 28,16"
                      fill="var(--color-status-stopped)"
                      stroke="var(--color-outline)"
                      strokeWidth="2"
                    />
                    <line
                      x1="40"
                      y1="5"
                      x2="40"
                      y2="11"
                      stroke="var(--color-status-stopped-on)"
                      strokeWidth="2.5"
                    />
                  </g>
                )}
                {cue.haltedKind === 'paused' && (
                  <g data-station-cue="paused" transform="translate(0, -14)">
                    <rect
                      x="26"
                      y="0"
                      width="28"
                      height="16"
                      rx="3"
                      fill="var(--color-surface)"
                      stroke="var(--color-outline)"
                      strokeWidth="2"
                    />
                    <rect x="34" y="4" width="3.5" height="8" fill="var(--color-outline)" />
                    <rect x="42.5" y="4" width="3.5" height="8" fill="var(--color-outline)" />
                  </g>
                )}
                {/* Machine silhouette by kind */}
                {station.kind === 'forming' && (
                  <>
                    <polygon
                      points="18,4 62,4 54,24 26,24"
                      fill="var(--color-factory-roof)"
                      stroke="var(--color-outline)"
                      strokeWidth="3"
                    />
                    <rect
                      x="8"
                      y="24"
                      width="64"
                      height="42"
                      rx="4"
                      fill="var(--color-factory-wall)"
                      stroke="var(--color-outline)"
                      strokeWidth="3"
                    />
                  </>
                )}
                {station.kind === 'flowpack' && (
                  <>
                    <circle
                      cx="40"
                      cy="14"
                      r="12"
                      fill="var(--color-surface)"
                      stroke="var(--color-outline)"
                      strokeWidth="3"
                    />
                    <circle cx="40" cy="14" r="4" fill="var(--color-outline)" />
                    <rect
                      x="6"
                      y="26"
                      width="68"
                      height="40"
                      rx="4"
                      fill="var(--color-factory-wall)"
                      stroke="var(--color-outline)"
                      strokeWidth="3"
                    />
                  </>
                )}
                {station.kind === 'inspection' && (
                  <>
                    <rect
                      x="12"
                      y="18"
                      width="56"
                      height="48"
                      rx="4"
                      fill="var(--color-factory-wall)"
                      stroke="var(--color-outline)"
                      strokeWidth="3"
                    />
                    <rect
                      x="22"
                      y="30"
                      width="36"
                      height="18"
                      rx="2"
                      fill="var(--color-window-lit)"
                      stroke="var(--color-outline)"
                      strokeWidth="2"
                    />
                  </>
                )}
                {/* Status lamp on top right of machine (static when shift ended/paused) */}
                <circle
                  cx="66"
                  cy="22"
                  r="7"
                  fill={lampFill}
                  stroke="var(--color-outline)"
                  strokeWidth="2.5"
                  className={animateCues && lampKey !== 'none' ? 'diorama-lamp' : undefined}
                />
              </g>
            )
          })}
        </svg>
      </div>

      <div className="grid gap-4 xl:grid-cols-[2fr_1fr]">
        <ol className="grid gap-3 md:grid-cols-3">
          {line.stations.map((station) => (
            <StationBox
              key={station.station_id}
              gameId={game.game_id}
              station={station}
              shiftInProgress={game.shift_in_progress}
            />
          ))}
        </ol>
        <dl className="grid grid-cols-2 gap-3">
          <div className="col-span-2 rounded-box border-2 border-outline bg-surface-sunken p-3">
            <dt className="text-sm text-text-secondary">{t('kpi.oee')}</dt>
            <dd className="font-mono text-2xl font-bold tabular-nums">
              {percent(line.oee, language)}
            </dd>
            <dd>
              <dl className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-xs text-text-secondary">
                {FACTORS.map((factor) => (
                  <div key={factor} className="flex gap-1">
                    <dt>{t(`kpi.${factor}`)}</dt>
                    <dd className="font-mono tabular-nums">{percent(line[factor], language)}</dd>
                  </div>
                ))}
              </dl>
            </dd>
          </div>
          <div className="rounded-box border-2 border-outline bg-surface-sunken p-3">
            <dt className="text-sm text-text-secondary">{t('kpi.scrap')}</dt>
            <dd className="font-mono text-2xl font-bold tabular-nums">
              {percent(line.scrap_rate, language)}
            </dd>
          </div>
          <div className="rounded-box border-2 border-outline bg-surface-sunken p-3">
            <dt className="text-sm text-text-secondary">{t('kpi.produced')}</dt>
            <dd className="font-mono text-2xl font-bold tabular-nums">
              {started ? integer(line.produced, language) : NO_VALUE}
            </dd>
          </div>
        </dl>
      </div>
    </section>
  )
}

function SkyIcon({ shift, isNight }: { shift: Game['shift']; isNight: boolean }) {
  return (
    <svg viewBox="0 0 28 28" aria-hidden="true" className="size-6 shrink-0">
      {isNight || shift === 'T3' ? (
        <path
          data-testid="sky-crescent-moon"
          d="M 16 5 A 9 9 0 1 0 22 20 A 7 7 0 1 1 16 5 Z"
          fill="var(--color-window-lit)"
          stroke="var(--color-outline)"
          strokeWidth="2"
          strokeLinejoin="round"
        />
      ) : (
        <circle
          cx="14"
          cy="14"
          r="9"
          fill={shift === 'T2' ? 'var(--color-action-primary)' : 'var(--color-status-alert)'}
          stroke="var(--color-outline)"
          strokeWidth="2"
        />
      )}
    </svg>
  )
}
