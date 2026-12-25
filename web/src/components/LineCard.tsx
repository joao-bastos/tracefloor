import { Pause, Play } from 'lucide-react'
import { useId } from 'react'
import { useTranslation } from 'react-i18next'
import type { Line } from '../api/client'
import { integer, NO_VALUE, percent } from '../lib/format'
import { StationBox } from './StationBox'

export function LineCard({
  gameId,
  line,
  started,
  shiftInProgress = false,
  finished = false,
  pausing = false,
  onTogglePause,
}: {
  gameId: string
  line: Line
  started: boolean
  shiftInProgress?: boolean
  finished?: boolean
  pausing?: boolean
  onTogglePause?: (paused: boolean) => void
}) {
  const { t, i18n } = useTranslation()
  const headingId = useId()
  const language = i18n.resolvedLanguage ?? 'en'
  const factors = ['availability', 'performance', 'quality'] as const
  return (
    <section aria-labelledby={headingId} data-testid={line.line_id} className="card grid gap-4">
      <div className="flex flex-wrap items-center gap-3">
        <h2 id={headingId} className="text-2xl">
          {t('plant.line', { number: line.line_id.slice(1) })}
        </h2>
        <span className="id-tag">{line.line_id}</span>
        {line.paused && (
          <span className="rounded-box border border-dashed border-outline-soft bg-surface-sunken px-2 py-0.5 font-mono text-xs font-medium text-text-secondary">
            {t('station.live.paused')}
          </span>
        )}
        {onTogglePause && !finished && (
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
      <div className="grid gap-4 xl:grid-cols-[2fr_1fr]">
        <ol className="grid gap-3 md:grid-cols-3">
          {line.stations.map((station) => (
            <StationBox
              key={station.station_id}
              gameId={gameId}
              station={station}
              shiftInProgress={shiftInProgress}
            />
          ))}
        </ol>
        <dl className="grid grid-cols-2 gap-3">
          <div className="col-span-2 rounded-box border-2 border-outline bg-surface-sunken p-3">
            <dt className="text-sm text-text-secondary">{t('kpi.oee')}</dt>
            <dd className="font-mono text-2xl font-bold tabular-nums">{percent(line.oee, language)}</dd>
            <dd>
              <dl className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-xs text-text-secondary">
                {factors.map((factor) => (
                  <div key={factor} className="flex gap-1">
                    <dt>{t(`kpi.${factor}`)}</dt>
                    <dd className="font-mono tabular-nums">{percent(line[factor], language)}</dd>
                  </div>
                ))}
              </dl>
            </dd>
          </div>
          <Tile label={t('kpi.scrap')} value={percent(line.scrap_rate, language)} />
          <Tile
            label={t('kpi.produced')}
            value={started ? integer(line.produced, language) : NO_VALUE}
          />
        </dl>
      </div>
    </section>
  )
}

function Tile({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-box border-2 border-outline bg-surface-sunken p-3">
      <dt className="text-sm text-text-secondary">{label}</dt>
      <dd className="font-mono text-2xl font-bold tabular-nums">{value}</dd>
    </div>
  )
}
