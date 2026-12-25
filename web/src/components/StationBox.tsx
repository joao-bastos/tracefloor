import { CircleCheck, CirclePause, CircleX, Clock, TriangleAlert } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import type { Station } from '../api/client'

// Normal states stay neutral: color is the alarm (ISA-101, web/DESIGN.md).
const LOOK = {
  ok: {
    Icon: CircleCheck,
    badge: 'border-transparent bg-status-ok-bg text-status-ok-text',
    box: 'border-outline-soft bg-surface',
  },
  alert: {
    Icon: TriangleAlert,
    badge: 'border-transparent bg-status-alert text-status-alert-on',
    box: 'border-status-alert-border bg-status-alert-bg text-status-alert-text',
  },
  stopped: {
    Icon: CircleX,
    badge: 'border-transparent bg-status-stopped font-bold text-status-stopped-on',
    box: 'border-status-stopped bg-status-stopped-bg text-status-stopped-text',
  },
  idle: {
    Icon: CirclePause,
    badge: 'border-dashed border-outline-soft bg-surface text-text-secondary',
    box: 'border-dashed border-outline-soft bg-surface',
  },
  notStarted: {
    Icon: Clock,
    badge: 'border-dashed border-outline-soft bg-surface text-text-muted',
    box: 'border-dashed border-outline-soft bg-surface',
  },
}

const LIVE_LOOK = {
  running: 'border-outline-soft bg-surface-sunken text-text-secondary',
  stopped: 'border-status-stopped bg-status-stopped-bg text-status-stopped-text font-semibold',
  setup: 'border-status-alert-border bg-status-alert-bg text-status-alert-text',
  paused: 'border-dashed border-outline-soft bg-surface-sunken text-text-secondary',
  starved: 'border-status-stopped bg-status-stopped-bg text-status-stopped-text font-semibold',
  maintenance: 'border-status-alert-border bg-status-alert-bg text-status-alert-text',
  idle: 'border-dashed border-outline-soft bg-surface text-text-muted',
}

export function StationBox({
  gameId,
  station,
  shiftInProgress = false,
}: {
  gameId: string
  station: Station
  shiftInProgress?: boolean
}) {
  const { t } = useTranslation()
  const status = station.status ?? 'notStarted'
  const { Icon, badge, box } = LOOK[status]
  const ran = status !== 'idle' && status !== 'notStarted'
  return (
    <li
      data-testid={station.station_id}
      data-status={status}
      data-live-status={station.live_status ?? undefined}
      className="flex min-w-0"
    >
      <Link
        to={`/games/${gameId}/stations/${station.station_id}`}
        className={`flex min-w-0 flex-1 flex-col gap-2 rounded-box border-2 p-3 transition-shadow hover:shadow-pressed focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring ${box}`}
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="id-tag">{station.station_id}</span>
          <span
            className={`inline-flex items-center gap-1 rounded-box border px-1.5 py-0.5 font-mono text-xs font-medium ${badge}`}
          >
            <Icon aria-hidden className="size-3.5 shrink-0" />
            {t(`station.status.${status}`)}
          </span>
        </div>
        <h3 className="font-sans text-base font-semibold">{t(`station.kind.${station.kind}`)}</h3>
        {shiftInProgress && station.live_status && (
          <span
            className={`self-start rounded-box border px-1.5 py-0.5 font-mono text-xs ${LIVE_LOOK[station.live_status]}`}
          >
            {t(`station.live.${station.live_status}`)}
          </span>
        )}
        {ran && (
          <p className="font-mono text-sm tabular-nums">
            {t('station.downtime', { minutes: station.downtime_min })}
            {station.symptom && <span className="block">{t(`symptom.${station.symptom}`)}</span>}
          </p>
        )}
      </Link>
    </li>
  )
}
