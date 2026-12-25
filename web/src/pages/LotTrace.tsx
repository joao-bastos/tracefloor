import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, ShieldAlert } from 'lucide-react'
import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'
import { api, ApiError, type LotTrace as LotTraceData } from '../api/client'
import { ErrorBanner } from '../components/ErrorBanner'
import { amount, integer } from '../lib/format'
import { NotFound } from './NotFound'

export function LotTrace() {
  const { gameId = '', lotId = '' } = useParams()
  const { t } = useTranslation()
  const query = useQuery({
    queryKey: ['lot-trace', gameId, lotId],
    queryFn: () => api.lotTrace(gameId, lotId),
  })

  if (query.error instanceof ApiError && query.error.code === 'game_not_found') {
    return <NotFound title={t('error.gameNotFoundTitle')} text={t('error.code.game_not_found')} />
  }
  if (query.error instanceof ApiError && query.error.code === 'lot_not_found') {
    return (
      <NotFound
        title={t('lotTrace.notFoundTitle')}
        text={t('error.code.lot_not_found')}
        backTo={`/games/${gameId}/pcp`}
        backLabel={t('lotTrace.backToPcp')}
      />
    )
  }

  return (
    <main className="mx-auto grid max-w-7xl gap-6 px-4 py-6 md:px-6">
      {query.isPending && <p role="status">{t('lotTrace.loading')}</p>}
      {query.error && <ErrorBanner error={query.error} onRetry={() => void query.refetch()} />}
      {query.data && <LotTraceView trace={query.data} />}
    </main>
  )
}

function LotTraceView({ trace }: { trace: LotTraceData }) {
  const { t, i18n } = useTranslation()
  const language = i18n.resolvedLanguage ?? 'en'
  const queryClient = useQueryClient()
  const [confirming, setConfirming] = useState(false)
  const [announcement, setAnnouncement] = useState('')
  const consId = useId()
  const downId = useId()
  const incId = useId()

  const { lot } = trace
  const finished = trace.game_status === 'finished'

  const segregate = useMutation({
    mutationFn: () => api.segregateLot(trace.game_id, lot.lot_id),
    onSuccess: async () => {
      setConfirming(false)
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['lot-trace', trace.game_id, lot.lot_id] }),
        queryClient.invalidateQueries({ queryKey: ['lots', trace.game_id] }),
        queryClient.invalidateQueries({ queryKey: ['game', trace.game_id] }),
      ])
      setAnnouncement(t('pcp.lots.segregatedMsg', { lot: lot.lot_id }))
    },
  })

  const cell = 'px-3 py-2'

  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="grid gap-2">
          <Link
            to={`/games/${trace.game_id}/pcp`}
            className="inline-flex items-center gap-1.5 text-sm font-medium text-text-secondary underline-offset-2 hover:underline"
          >
            <ArrowLeft aria-hidden className="size-4" />
            {t('lotTrace.backToPcp')}
          </Link>
          <div className="flex flex-wrap items-center gap-2">
            <span className="id-tag">{lot.lot_id}</span>
            <span className="rounded-box border border-outline-soft bg-surface-sunken px-2 py-0.5 font-mono text-xs">
              {t(`pcp.lotStatus.${lot.status}`)}
            </span>
            {lot.allocated_lines.map((lid) => (
              <span
                key={lid}
                className="rounded-box border border-outline-soft bg-surface px-2 py-0.5 font-mono text-xs"
              >
                {lid}
              </span>
            ))}
          </div>
          <h1 className="text-[1.625rem] leading-tight md:text-[2rem]">
            {t('lotTrace.title', { material: t(`pcp.material.${lot.material}`) })}
          </h1>
          <p className="font-mono text-sm tabular-nums text-text-secondary">
            {t('pcp.lots.amount', {
              remaining: amount(lot.remaining, language),
              quantity: amount(lot.quantity, language),
              unit: t(`pcp.unit.${lot.unit}`),
            })}
          </p>
        </div>

        {lot.segregable && !finished && (
          <div className="flex flex-wrap items-center gap-2">
            {confirming ? (
              <>
                <button
                  type="button"
                  className="btn btn-primary min-h-11 px-4 text-sm"
                  aria-disabled={segregate.isPending}
                  onClick={() => !segregate.isPending && segregate.mutate()}
                >
                  {t('pcp.lots.confirmSegregate')}
                </button>
                <button
                  type="button"
                  className="btn btn-secondary min-h-11 px-4 text-sm"
                  onClick={() => setConfirming(false)}
                >
                  {t('pcp.recipes.cancel')}
                </button>
              </>
            ) : (
              <button
                type="button"
                className="btn btn-secondary min-h-11 px-4 text-sm"
                onClick={() => setConfirming(true)}
              >
                <ShieldAlert aria-hidden className="size-4" />
                {t('lotTrace.segregateLot')}
              </button>
            )}
          </div>
        )}
      </div>

      <p role="status" className="sr-only">
        {announcement}
      </p>

      {segregate.error && (
        <ErrorBanner error={segregate.error} onRetry={() => segregate.reset()} />
      )}

      {trace.consumptions.length === 0 ? (
        <section className="card">
          <p className="text-text-secondary">{t('lotTrace.notConsumedYet')}</p>
        </section>
      ) : (
        <>
          <section aria-labelledby={consId} className="card grid gap-4">
            <h2 id={consId} className="text-xl">
              {t('lotTrace.consumptionsTitle')}
            </h2>
            <ul aria-labelledby={consId} className="grid text-sm md:hidden">
              {trace.consumptions.map((row) => (
                <li
                  key={`${row.shift_id}-${row.line_id}-${row.order_id}`}
                  className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-divider py-2 first:border-0"
                >
                  <span className="id-tag">{row.shift_id}</span>
                  <span className="id-tag">{row.line_id}</span>
                  <span className="id-tag">{row.order_id}</span>
                  <span className="font-mono">{row.sku_id}</span>
                  <span className="ml-auto font-mono tabular-nums">
                    {amount(row.quantity, language)} {t(`pcp.unit.${lot.unit}`)}
                  </span>
                </li>
              ))}
            </ul>
            <table
              aria-labelledby={consId}
              className="hidden w-full border-collapse text-left text-sm md:table"
            >
              <thead className="bg-surface-sunken">
                <tr>
                  <th scope="col" className={cell}>
                    {t('incident.shift')}
                  </th>
                  <th scope="col" className={cell}>
                    {t('pcp.form.line')}
                  </th>
                  <th scope="col" className={cell}>
                    {t('lotTrace.order')}
                  </th>
                  <th scope="col" className={cell}>
                    {t('pcp.queue.sku')}
                  </th>
                  <th scope="col" className={`${cell} text-right`}>
                    {t('lotTrace.consumed')}
                  </th>
                  <th scope="col" className={`${cell} text-right`}>
                    {t('pcp.queue.produced')}
                  </th>
                </tr>
              </thead>
              <tbody>
                {trace.consumptions.map((row) => (
                  <tr
                    key={`${row.shift_id}-${row.line_id}-${row.order_id}`}
                    className="border-t border-divider"
                  >
                    <th scope="row" className={`${cell} font-normal`}>
                      <span className="id-tag">{row.shift_id}</span>
                    </th>
                    <td className={cell}>
                      <span className="id-tag">{row.line_id}</span>
                    </td>
                    <td className={cell}>
                      <span className="id-tag">{row.order_id}</span>
                    </td>
                    <td className={`${cell} font-mono`}>{row.sku_id}</td>
                    <td className={`${cell} text-right font-mono tabular-nums`}>
                      {amount(row.quantity, language)} {t(`pcp.unit.${lot.unit}`)}
                    </td>
                    <td className={`${cell} text-right font-mono tabular-nums`}>
                      {integer(row.order_produced, language)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>

          <section aria-labelledby={downId} className="card grid gap-4">
            <h2 id={downId} className="text-xl">
              {t('lotTrace.downtimeTitle')}
            </h2>
            {trace.related_downtime.length === 0 ? (
              <p className="text-sm text-text-secondary">{t('lotTrace.noDowntime')}</p>
            ) : (
              <ul className="grid gap-2 text-sm">
                {trace.related_downtime.map((ev) => (
                  <li
                    key={ev.event_id}
                    className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-divider py-2 first:border-0"
                  >
                    <span className="id-tag">{ev.shift_id}</span>
                    <Link
                      to={`/games/${trace.game_id}/stations/${ev.station_id}`}
                      className="id-tag underline-offset-2 hover:underline"
                    >
                      {ev.station_id}
                    </Link>
                    <span className="font-semibold">{t(`symptom.${ev.symptom}`)}</span>
                    {ev.operator_reason && (
                      <span className="rounded-box border border-outline-soft bg-surface-sunken px-1.5 py-0.5 text-xs">
                        {t(`reason.${ev.operator_reason}`)}
                      </span>
                    )}
                    <span className="ml-auto font-mono tabular-nums">
                      {t('station.downtime', { minutes: ev.minutes })}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section aria-labelledby={incId} className="card grid gap-4">
            <h2 id={incId} className="text-xl">
              {t('lotTrace.incidentsTitle')}
            </h2>
            {trace.related_incidents.length === 0 ? (
              <p className="text-sm text-text-secondary">{t('lotTrace.noIncidents')}</p>
            ) : (
              <ul className="grid gap-3 text-sm">
                {trace.related_incidents.map((inc) => (
                  <li
                    key={inc.incident_id}
                    className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-divider pt-2 first:border-0 first:pt-0"
                  >
                    <span className="id-tag">{inc.incident_id}</span>
                    <span className="id-tag">{inc.shift_id}</span>
                    <span className="font-semibold">{t(`symptom.${inc.symptom}`)}</span>
                    <span className="flex flex-wrap gap-1.5">
                      {inc.station_ids.map((sid) => (
                        <Link
                          key={sid}
                          to={`/games/${trace.game_id}/stations/${sid}`}
                          className="id-tag underline-offset-2 hover:underline"
                        >
                          {sid}
                        </Link>
                      ))}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      )}
    </>
  )
}
