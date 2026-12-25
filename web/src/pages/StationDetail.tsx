import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ArrowLeft,
  CircleCheck,
  CirclePause,
  CircleX,
  Clock,
  Pause,
  Play,
  TriangleAlert,
  Wrench,
} from 'lucide-react'
import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'
import {
  api,
  ApiError,
  type DowntimeEvent,
  type StationDetail as StationDetailData,
} from '../api/client'
import { ErrorBanner } from '../components/ErrorBanner'
import { amount, integer, NO_VALUE, percent } from '../lib/format'
import { NotFound } from './NotFound'

const DURATIONS = [15, 30, 45, 60] as const
const REASONS = [
  'mechanical_failure',
  'material_defect',
  'changeover_setup',
  'electrical_fault',
  'sensor_drift',
  'operator_pause',
  'material_shortage',
  'planned_maintenance',
  'other',
] as const
const FACTORS = ['availability', 'performance', 'quality'] as const

const STATUS_BADGE = {
  ok: {
    Icon: CircleCheck,
    cls: 'border-transparent bg-status-ok-bg text-status-ok-text',
  },
  alert: {
    Icon: TriangleAlert,
    cls: 'border-transparent bg-status-alert text-status-alert-on',
  },
  stopped: {
    Icon: CircleX,
    cls: 'border-transparent bg-status-stopped font-bold text-status-stopped-on',
  },
  idle: {
    Icon: CirclePause,
    cls: 'border-dashed border-outline-soft bg-surface text-text-secondary',
  },
  notStarted: {
    Icon: Clock,
    cls: 'border-dashed border-outline-soft bg-surface text-text-muted',
  },
} as const

export function StationDetail() {
  const { gameId = '', stationId = '' } = useParams()
  const { t } = useTranslation()
  const query = useQuery({
    queryKey: ['station', gameId, stationId],
    queryFn: () => api.stationDetail(gameId, stationId),
  })

  if (query.error instanceof ApiError && query.error.code === 'game_not_found') {
    return <NotFound title={t('error.gameNotFoundTitle')} text={t('error.code.game_not_found')} />
  }
  if (query.error instanceof ApiError && query.error.code === 'station_not_found') {
    return (
      <NotFound
        title={t('stationDetail.notFoundTitle')}
        text={t('error.code.station_not_found')}
        backTo={`/games/${gameId}`}
        backLabel={t('stationDetail.backToFactory')}
      />
    )
  }

  return (
    <main className="mx-auto grid max-w-7xl gap-6 px-4 py-6 md:px-6">
      {query.isPending && <p role="status">{t('stationDetail.loading')}</p>}
      {query.error && <ErrorBanner error={query.error} onRetry={() => void query.refetch()} />}
      {query.data && <StationView detail={query.data} />}
    </main>
  )
}

function StationView({ detail }: { detail: StationDetailData }) {
  const { t, i18n } = useTranslation()
  const language = i18n.resolvedLanguage ?? 'en'
  const queryClient = useQueryClient()
  const [duration, setDuration] = useState<(typeof DURATIONS)[number]>(30)
  const [announcement, setAnnouncement] = useState('')
  const kpiId = useId()
  const orderId = useId()
  const maintId = useId()
  const downtimeId = useId()
  const historyId = useId()

  const finished = detail.game_status === 'finished'
  const statusKey = detail.status ?? 'notStarted'
  const { Icon: StatusIcon, cls: statusCls } = STATUS_BADGE[statusKey]
  const started = detail.current_shift_id !== null

  const refresh = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ['station', detail.game_id, detail.station_id] }),
      queryClient.invalidateQueries({ queryKey: ['game', detail.game_id] }),
    ])
  }

  const pauseLine = useMutation({
    mutationFn: (paused: boolean) => api.setLinePaused(detail.game_id, detail.line_id, paused),
    onSuccess: async (_, paused) => {
      await refresh()
      setAnnouncement(
        paused
          ? t('stationDetail.linePausedMsg', { line: detail.line_id })
          : t('stationDetail.lineResumedMsg', { line: detail.line_id }),
      )
    },
  })

  const maintenance = useMutation({
    mutationFn: (minutes: number) =>
      api.scheduleMaintenance(detail.game_id, detail.station_id, minutes),
    onSuccess: async (_, minutes) => {
      await refresh()
      setAnnouncement(
        t('stationDetail.maintenanceScheduled', { station: detail.station_id, minutes }),
      )
    },
  })

  const cell = 'px-3 py-2'

  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="grid gap-2">
          <Link
            to={`/games/${detail.game_id}`}
            className="inline-flex items-center gap-1.5 text-sm font-medium text-text-secondary underline-offset-2 hover:underline"
          >
            <ArrowLeft aria-hidden className="size-4" />
            {t('stationDetail.backToFactory')}
          </Link>
          <div className="flex flex-wrap items-center gap-2">
            <span className="id-tag">{detail.station_id}</span>
            <span className="id-tag">{detail.line_id}</span>
            <span
              className={`inline-flex items-center gap-1 rounded-box border px-2 py-0.5 font-mono text-xs font-medium ${statusCls}`}
            >
              <StatusIcon aria-hidden className="size-3.5 shrink-0" />
              {t(`station.status.${statusKey}`)}
            </span>
            {detail.live_status && (
              <span className="rounded-box border border-outline-soft bg-surface px-2 py-0.5 font-mono text-xs">
                {t(`station.live.${detail.live_status}`)}
              </span>
            )}
            {detail.maintenance_remaining_min > 0 && (
              <span className="rounded-box border border-status-alert-border bg-status-alert-bg px-2 py-0.5 font-mono text-xs text-status-alert-text">
                {t('stationDetail.maintenanceRemaining', {
                  minutes: detail.maintenance_remaining_min,
                })}
              </span>
            )}
            {detail.tuned_until_shift !== null && detail.tuned_until_shift > 0 && (
              <span className="rounded-box border border-outline-soft bg-surface-sunken px-2 py-0.5 font-mono text-xs text-text-secondary">
                {t('stationDetail.tunedUntil', { shift: detail.tuned_until_shift })}
              </span>
            )}
          </div>
          <h1 className="text-[1.625rem] leading-tight md:text-[2rem]">
            {t(`station.kind.${detail.kind}`)}
          </h1>
          {detail.current_shift_id && (
            <p className="font-mono text-sm text-text-secondary">
              {t('stationDetail.currentShift', { shift: detail.current_shift_id })}
              {detail.symptom && ` · ${t(`symptom.${detail.symptom}`)}`}
            </p>
          )}
        </div>

        {!finished && (
          <button
            type="button"
            className="btn btn-secondary min-h-11 px-4 text-sm"
            aria-pressed={detail.line_paused}
            aria-disabled={pauseLine.isPending}
            onClick={() => !pauseLine.isPending && pauseLine.mutate(!detail.line_paused)}
          >
            {detail.line_paused ? (
              <Play aria-hidden className="size-4" />
            ) : (
              <Pause aria-hidden className="size-4" />
            )}
            {detail.line_paused ? t('plant.resumeLine') : t('plant.pauseLine')}
          </button>
        )}
      </div>

      <p role="status" className="sr-only">
        {announcement}
      </p>

      {pauseLine.error && (
        <ErrorBanner error={pauseLine.error} onRetry={() => pauseLine.reset()} />
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <section aria-labelledby={kpiId} className="card grid gap-4">
          <h2 id={kpiId} className="text-xl">
            {t('stationDetail.metricsTitle', { line: detail.line_id })}
          </h2>
          <dl className="grid grid-cols-2 gap-3">
            <div className="col-span-2 rounded-box border-2 border-outline bg-surface-sunken p-3">
              <dt className="text-sm text-text-secondary">{t('kpi.oee')}</dt>
              <dd className="font-mono text-2xl font-bold tabular-nums">
                {percent(detail.oee, language)}
              </dd>
              <dd>
                <dl className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-xs text-text-secondary">
                  {FACTORS.map((factor) => (
                    <div key={factor} className="flex gap-1">
                      <dt>{t(`kpi.${factor}`)}</dt>
                      <dd className="font-mono tabular-nums">
                        {percent(detail[factor], language)}
                      </dd>
                    </div>
                  ))}
                </dl>
              </dd>
            </div>
            <div className="rounded-box border-2 border-outline bg-surface-sunken p-3">
              <dt className="text-sm text-text-secondary">{t('kpi.scrap')}</dt>
              <dd className="font-mono text-2xl font-bold tabular-nums">
                {percent(detail.scrap_rate, language)}
              </dd>
            </div>
            <div className="rounded-box border-2 border-outline bg-surface-sunken p-3">
              <dt className="text-sm text-text-secondary">{t('kpi.produced')}</dt>
              <dd className="font-mono text-2xl font-bold tabular-nums">
                {started ? integer(detail.produced, language) : NO_VALUE}
              </dd>
            </div>
          </dl>
        </section>

        <section aria-labelledby={orderId} className="card grid gap-4">
          <h2 id={orderId} className="text-xl">
            {t('stationDetail.orderAndLots')}
          </h2>
          {detail.active_order ? (
            <div className="rounded-box border-2 border-outline-soft bg-surface-sunken p-3 text-sm">
              <div className="flex flex-wrap items-center gap-2">
                <span className="id-tag">{detail.active_order.order_id}</span>
                <span className="id-tag">{detail.active_order.sku_id}</span>
                <span className="text-text-secondary">
                  {t(`pcp.orderStatus.${detail.active_order.status}`)}
                </span>
                <span className="ml-auto font-mono tabular-nums">
                  {t('pcp.queue.amount', {
                    produced: integer(detail.active_order.produced, language),
                    quantity: integer(detail.active_order.quantity, language),
                  })}
                </span>
              </div>
            </div>
          ) : (
            <p className="text-sm text-text-secondary">{t('stationDetail.noActiveOrder')}</p>
          )}

          <div className="grid gap-2">
            <h3 className="text-sm font-semibold">{t('stationDetail.activeLots')}</h3>
            <ul className="grid gap-2 sm:grid-cols-2">
              {detail.active_lots.map((slot) => (
                <li
                  key={slot.material}
                  className="flex flex-col gap-1 rounded-box border border-outline-soft bg-surface-sunken p-2.5 text-sm"
                >
                  <span className="text-xs font-semibold text-text-secondary">
                    {t(`pcp.material.${slot.material}`)}
                  </span>
                  {slot.lot_id ? (
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <Link
                        to={`/games/${detail.game_id}/lots/${slot.lot_id}`}
                        className="id-tag underline-offset-2 hover:underline"
                      >
                        {slot.lot_id}
                      </Link>
                      {slot.remaining !== null && slot.unit && (
                        <span className="font-mono text-xs tabular-nums text-text-secondary">
                          {amount(slot.remaining, language)} {t(`pcp.unit.${slot.unit}`)}
                        </span>
                      )}
                    </div>
                  ) : (
                    <span className="font-mono text-xs text-text-muted">{NO_VALUE}</span>
                  )}
                </li>
              ))}
            </ul>
          </div>
        </section>
      </div>

      {!finished && (
        <section aria-labelledby={maintId} className="card grid gap-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 id={maintId} className="text-xl">
                {t('stationDetail.maintenanceTitle')}
              </h2>
              <p className="mt-1 text-sm text-text-secondary">
                {t('stationDetail.maintenanceHint')}
              </p>
            </div>
          </div>
          <form
            className="flex flex-wrap items-end gap-3"
            onSubmit={(event) => {
              event.preventDefault()
              if (maintenance.isPending) return
              maintenance.reset()
              maintenance.mutate(duration)
            }}
          >
            <label className="grid gap-1 text-sm">
              <span className="font-semibold">{t('stationDetail.duration')}</span>
              <select
                value={duration}
                onChange={(event) =>
                  setDuration(Number(event.target.value) as (typeof DURATIONS)[number])
                }
                className="min-h-11 rounded-box border-2 border-outline bg-surface px-3 font-mono text-sm"
              >
                {DURATIONS.map((mins) => (
                  <option key={mins} value={mins}>
                    {t('stationDetail.durationOption', { minutes: mins })}
                  </option>
                ))}
              </select>
            </label>
            <button
              type="submit"
              className="btn btn-primary min-h-11"
              aria-disabled={maintenance.isPending}
            >
              <Wrench aria-hidden className="size-4" />
              {t('stationDetail.scheduleMaintenance')}
            </button>
          </form>
          {maintenance.error instanceof ApiError && (
            <p role="alert" className="text-sm font-semibold text-error-text">
              {t(`error.code.${maintenance.error.code}`)}
            </p>
          )}
        </section>
      )}

      <section aria-labelledby={downtimeId} className="card grid gap-4">
        <h2 id={downtimeId} className="text-xl">
          {t('stationDetail.downtimeTitle')}
        </h2>
        {!started ? (
          <p className="text-sm text-text-secondary">{t('stationDetail.noShiftsYet')}</p>
        ) : detail.downtime_events.length === 0 ? (
          <p className="text-sm text-text-secondary">{t('stationDetail.noDowntime')}</p>
        ) : (
          <ul className="grid gap-3">
            {detail.downtime_events.map((ev) => (
              <DowntimeClassifyRow
                key={ev.event_id}
                gameId={detail.game_id}
                stationId={detail.station_id}
                event={ev}
                onClassified={(msg) => setAnnouncement(msg)}
              />
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby={historyId} className="card grid gap-4">
        <h2 id={historyId} className="text-xl">
          {t('stationDetail.historyTitle')}
        </h2>
        {detail.history.length === 0 ? (
          <p className="text-sm text-text-secondary">{t('stationDetail.noShiftsYet')}</p>
        ) : (
          <>
            <ul aria-labelledby={historyId} className="grid text-sm md:hidden">
              {detail.history.map((row) => (
                <li
                  key={row.shift_id}
                  className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-divider py-2 first:border-0"
                >
                  <span className="id-tag">{row.shift_id}</span>
                  <span>{t(`station.status.${row.status}`)}</span>
                  <span className="ml-auto font-mono tabular-nums">
                    {t('station.downtime', { minutes: row.downtime_min })}
                  </span>
                  {row.symptom && (
                    <span className="w-full text-xs text-text-secondary">
                      {t(`symptom.${row.symptom}`)} · {percent(row.scrap_rate, language)}
                    </span>
                  )}
                </li>
              ))}
            </ul>
            <table
              aria-labelledby={historyId}
              className="hidden w-full border-collapse text-left text-sm md:table"
            >
              <thead className="bg-surface-sunken">
                <tr>
                  <th scope="col" className={cell}>
                    {t('incident.shift')}
                  </th>
                  <th scope="col" className={cell}>
                    {t('pcp.lots.status')}
                  </th>
                  <th scope="col" className={`${cell} text-right`}>
                    {t('stationDetail.downtimeCol')}
                  </th>
                  <th scope="col" className={`${cell} text-right`}>
                    {t('kpi.scrap')}
                  </th>
                  <th scope="col" className={cell}>
                    {t('incident.symptom')}
                  </th>
                </tr>
              </thead>
              <tbody>
                {detail.history.map((row) => (
                  <tr key={row.shift_id} className="border-t border-divider">
                    <th scope="row" className={`${cell} font-normal`}>
                      <span className="id-tag">{row.shift_id}</span>
                    </th>
                    <td className={cell}>{t(`station.status.${row.status}`)}</td>
                    <td className={`${cell} text-right font-mono tabular-nums`}>
                      {t('station.downtime', { minutes: row.downtime_min })}
                    </td>
                    <td className={`${cell} text-right font-mono tabular-nums`}>
                      {percent(row.scrap_rate, language)}
                    </td>
                    <td className={cell}>
                      {row.symptom ? t(`symptom.${row.symptom}`) : NO_VALUE}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        )}
      </section>
    </>
  )
}

function DowntimeClassifyRow({
  gameId,
  stationId,
  event,
  onClassified,
}: {
  gameId: string
  stationId: string
  event: DowntimeEvent
  onClassified: (msg: string) => void
}) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [reason, setReason] = useState<string>(event.operator_reason ?? 'mechanical_failure')
  const [note, setNote] = useState<string>(event.operator_note ?? '')

  const classify = useMutation({
    mutationFn: () =>
      api.classifyDowntime(gameId, event.event_id, reason, note.trim() === '' ? null : note.trim()),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['station', gameId, stationId] })
      onClassified(t('stationDetail.classifiedMsg', { event: event.event_id }))
    },
  })

  return (
    <li
      data-testid={event.event_id}
      className="grid gap-3 rounded-box border-2 border-outline-soft bg-surface-sunken p-3 text-sm"
    >
      <div className="flex flex-wrap items-center gap-2">
        <span className="id-tag">{event.event_id}</span>
        <span className="font-semibold">{t(`symptom.${event.symptom}`)}</span>
        <span className="rounded-box border border-outline-soft bg-surface px-1.5 py-0.5 font-mono text-xs">
          {t(`stationDetail.downtimeClass.${event.downtime_class}`)}
        </span>
        <span className="ml-auto font-mono text-xs tabular-nums text-text-secondary">
          {t('stationDetail.eventWindow', { start: event.start_minute, minutes: event.minutes })}
        </span>
      </div>

      {event.operator_reason && (
        <p className="text-xs text-text-secondary">
          <strong>{t('stationDetail.classifiedAs')}</strong>{' '}
          {t(`reason.${event.operator_reason}`)}
          {event.operator_note ? ` — ${event.operator_note}` : ''}
        </p>
      )}

      <form
        className="grid min-w-0 gap-2 sm:grid-cols-[1fr_1fr_auto] sm:items-end"
        onSubmit={(e) => {
          e.preventDefault()
          if (classify.isPending) return
          classify.reset()
          classify.mutate()
        }}
      >
        <label className="grid min-w-0 gap-1 text-xs">
          <span className="font-semibold">{t('stationDetail.reasonLabel')}</span>
          <select
            aria-label={t('stationDetail.reasonFor', { event: event.event_id })}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            className="min-h-11 w-full min-w-0 rounded-box border-2 border-outline bg-surface px-2 text-xs"
          >
            {REASONS.map((code) => (
              <option key={code} value={code}>
                {t(`reason.${code}`)}
              </option>
            ))}
          </select>
        </label>
        <label className="grid min-w-0 gap-1 text-xs">
          <span className="font-semibold">{t('stationDetail.noteLabel')}</span>
          <input
            type="text"
            maxLength={200}
            value={note}
            placeholder={t('stationDetail.notePlaceholder')}
            onChange={(e) => setNote(e.target.value)}
            className="min-h-11 w-full min-w-0 rounded-box border-2 border-outline bg-surface px-2 text-xs"
          />
        </label>
        <button
          type="submit"
          className="btn btn-secondary min-h-11 px-3 text-xs"
          aria-disabled={classify.isPending}
        >
          {t('stationDetail.saveClassification')}
        </button>
      </form>
      {classify.error instanceof ApiError && (
        <p role="alert" className="text-xs font-semibold text-error-text">
          {t(`error.code.${classify.error.code}`)}
        </p>
      )}
    </li>
  )
}
