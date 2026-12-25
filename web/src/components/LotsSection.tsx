import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Plus, ShieldAlert, X } from 'lucide-react'
import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { api, ApiError, type Game, type Lot } from '../api/client'
import { amount } from '../lib/format'
import { ErrorBanner } from './ErrorBanner'

const MATERIALS = ['DOUGH', 'FILL', 'FILM', 'BOX'] as const

export function LotsSection(props: {
  game: Game
  lots: Lot[]
  onAnnounce: (message: string) => void
  onRetry: () => void
}) {
  const { game, lots, onAnnounce, onRetry } = props
  const { t, i18n } = useTranslation()
  const language = i18n.resolvedLanguage ?? 'en'
  const queryClient = useQueryClient()
  const headingId = useId()
  const finished = game.status === 'finished'
  const [receiving, setReceiving] = useState(false)
  const [material, setMaterial] = useState<(typeof MATERIALS)[number]>('DOUGH')
  const [quantity, setQuantity] = useState('')
  const [confirmSegregate, setConfirmSegregate] = useState<string | null>(null)

  const refreshLots = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ['lots', game.game_id] }),
      queryClient.invalidateQueries({ queryKey: ['game', game.game_id] }),
    ])
  }

  const receive = useMutation({
    mutationFn: () => {
      const trimmed = quantity.trim()
      const parsed = trimmed === '' ? undefined : Number(trimmed)
      return api.receiveLot(game.game_id, material, parsed)
    },
    onSuccess: async (lot) => {
      await refreshLots()
      setQuantity('')
      setReceiving(false)
      onAnnounce(t('pcp.lots.received', { lot: lot.lot_id }))
    },
  })

  const toggleReplenish = useMutation({
    mutationFn: (enabled: boolean) => api.updateSettings(game.game_id, enabled),
    onSuccess: (next) => {
      queryClient.setQueryData(['game', game.game_id], next)
      onAnnounce(
        next.auto_replenish ? t('pcp.lots.autoReplenishOn') : t('pcp.lots.autoReplenishOff'),
      )
    },
  })

  const segregate = useMutation({
    mutationFn: (lotId: string) => api.segregateLot(game.game_id, lotId),
    onSuccess: async (lot) => {
      await refreshLots()
      setConfirmSegregate(null)
      onAnnounce(t('pcp.lots.segregatedMsg', { lot: lot.lot_id }))
    },
  })

  const allocate = useMutation({
    mutationFn: ({
      lineId,
      mat,
      lotId,
    }: {
      lineId: string
      mat: string
      lotId: string | null
    }) => api.allocateLineLot(game.game_id, lineId, mat, lotId),
    onSuccess: async (res) => {
      await refreshLots()
      onAnnounce(
        res.lot_id
          ? t('pcp.lots.allocatedMsg', { lot: res.lot_id, line: res.line_id })
          : t('pcp.lots.fifoMsg', { material: t(`pcp.material.${res.material}`), line: res.line_id }),
      )
    },
  })

  const opError = receive.error ?? toggleReplenish.error ?? segregate.error ?? allocate.error
  const cell = 'px-3 py-2'
  const lotAmount = (lot: Lot) =>
    t('pcp.lots.amount', {
      remaining: amount(lot.remaining, language),
      quantity: amount(lot.quantity, language),
      unit: t(`pcp.unit.${lot.unit}`),
    })

  const currentAllocation = (lineId: string, mat: string): string => {
    const found = lots.find(
      (lot) => lot.material === mat && lot.allocated_lines.includes(lineId),
    )
    return found?.lot_id ?? ''
  }

  return (
    <section aria-labelledby={headingId} className="card grid gap-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id={headingId} className="text-xl">
            {t('pcp.lots.title')}
          </h2>
          <p className="mt-1 text-sm text-text-secondary">{t('pcp.lots.hint')}</p>
        </div>
        {!finished && (
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              className="btn btn-secondary text-sm"
              aria-pressed={game.auto_replenish}
              aria-disabled={toggleReplenish.isPending}
              onClick={() =>
                !toggleReplenish.isPending && toggleReplenish.mutate(!game.auto_replenish)
              }
            >
              {game.auto_replenish
                ? t('pcp.lots.autoReplenishEnabled')
                : t('pcp.lots.autoReplenishDisabled')}
            </button>
            {!receiving && (
              <button
                type="button"
                className="btn btn-secondary text-sm"
                onClick={() => setReceiving(true)}
              >
                <Plus aria-hidden className="size-4" />
                {t('pcp.lots.receive')}
              </button>
            )}
          </div>
        )}
      </div>

      {opError && (
        <ErrorBanner
          error={opError}
          onRetry={() => {
            receive.reset()
            toggleReplenish.reset()
            segregate.reset()
            allocate.reset()
            onRetry()
          }}
        />
      )}

      {receiving && !finished && (
        <form
          noValidate
          className="grid min-w-0 gap-3 rounded-box border-2 border-outline bg-surface-sunken p-4 sm:grid-cols-3 sm:items-end"
          onSubmit={(event) => {
            event.preventDefault()
            if (receive.isPending) return
            receive.reset()
            receive.mutate()
          }}
        >
          <label className="grid min-w-0 gap-1 text-sm">
            <span className="font-semibold">{t('pcp.lots.material')}</span>
            <select
              value={material}
              onChange={(event) => setMaterial(event.target.value as (typeof MATERIALS)[number])}
              className="min-h-11 w-full min-w-0 rounded-box border-2 border-outline bg-surface px-3 text-sm"
            >
              {MATERIALS.map((mat) => (
                <option key={mat} value={mat}>
                  {t(`pcp.material.${mat}`)}
                </option>
              ))}
            </select>
          </label>
          <label className="grid min-w-0 gap-1 text-sm">
            <span className="font-semibold">{t('pcp.lots.receiveQuantity')}</span>
            <input
              type="number"
              step="any"
              min={0}
              value={quantity}
              placeholder={t('pcp.lots.defaultQuantity')}
              onChange={(event) => setQuantity(event.target.value)}
              className="min-h-11 w-full min-w-0 rounded-box border-2 border-outline bg-surface px-3 font-mono text-sm"
            />
          </label>
          <div className="flex flex-wrap gap-2">
            <button type="submit" className="btn btn-primary" aria-disabled={receive.isPending}>
              {t('pcp.lots.receiveSubmit')}
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => setReceiving(false)}
            >
              <X aria-hidden className="size-4" />
              {t('pcp.recipes.cancel')}
            </button>
          </div>
          {receive.error instanceof ApiError && (
            <p role="alert" className="text-sm font-semibold text-error-text sm:col-span-3">
              {t(`error.code.${receive.error.code}`)}
            </p>
          )}
        </form>
      )}

      {!finished && (
        <div className="grid gap-3 rounded-box border-2 border-outline-soft bg-surface-sunken p-3">
          <h3 className="text-sm font-semibold">{t('pcp.lots.allocationsTitle')}</h3>
          <div className="grid gap-3 md:grid-cols-2">
            {game.lines.map((line) => (
              <div key={line.line_id} className="grid min-w-0 gap-2">
                <p className="font-mono text-xs font-semibold text-text-secondary">
                  {t('plant.line', { number: line.line_id.slice(1) })} ({line.line_id})
                </p>
                <div className="grid min-w-0 grid-cols-2 gap-2">
                  {MATERIALS.map((mat) => {
                    const available = lots.filter(
                      (lot) =>
                        lot.material === mat &&
                        (lot.status === 'released' || lot.status === 'in_use') &&
                        lot.remaining > 0,
                    )
                    const current = currentAllocation(line.line_id, mat)
                    return (
                      <label key={mat} className="grid min-w-0 gap-1 text-xs">
                        <span className="font-medium text-text-secondary">
                          {t(`pcp.material.${mat}`)}
                        </span>
                        <select
                          aria-label={t('pcp.lots.allocateLabel', {
                            line: line.line_id,
                            material: t(`pcp.material.${mat}`),
                          })}
                          value={current}
                          disabled={allocate.isPending}
                          onChange={(event) =>
                            allocate.mutate({
                              lineId: line.line_id,
                              mat,
                              lotId: event.target.value === '' ? null : event.target.value,
                            })
                          }
                          className="min-h-11 w-full min-w-0 rounded-box border-2 border-outline bg-surface px-2 font-mono text-xs"
                        >
                          <option value="">{t('pcp.lots.fifoAuto')}</option>
                          {available.map((lot) => (
                            <option key={lot.lot_id} value={lot.lot_id}>
                              {lot.lot_id}
                            </option>
                          ))}
                        </select>
                      </label>
                    )
                  })}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      <ul aria-labelledby={headingId} className="grid text-sm md:hidden">
        {lots.map((lot) => (
          <li
            key={lot.lot_id}
            data-testid={lot.lot_id}
            className="flex flex-wrap items-center gap-x-3 gap-y-2 border-t border-divider py-2 first:border-0"
          >
            <Link
              to={`/games/${game.game_id}/lots/${lot.lot_id}`}
              className="id-tag underline-offset-2 hover:underline"
            >
              {lot.lot_id}
            </Link>
            <span>{t(`pcp.lotStatus.${lot.status}`)}</span>
            {lot.allocated_lines.map((lid) => (
              <span
                key={lid}
                className="rounded-box border border-outline-soft bg-surface-sunken px-1.5 py-0.5 font-mono text-xs"
              >
                {lid}
              </span>
            ))}
            <span className="ml-auto font-mono tabular-nums">{lotAmount(lot)}</span>
            {lot.segregable && !finished && (
              <SegregateControl
                lotId={lot.lot_id}
                confirming={confirmSegregate === lot.lot_id}
                pending={segregate.isPending}
                onAsk={() => setConfirmSegregate(lot.lot_id)}
                onCancel={() => setConfirmSegregate(null)}
                onConfirm={() => segregate.mutate(lot.lot_id)}
              />
            )}
          </li>
        ))}
      </ul>

      <table
        aria-labelledby={headingId}
        className="hidden w-full border-collapse text-left text-sm md:table"
      >
        <thead className="bg-surface-sunken">
          <tr>
            <th scope="col" className={cell}>
              {t('pcp.lots.lot')}
            </th>
            <th scope="col" className={cell}>
              {t('pcp.lots.material')}
            </th>
            <th scope="col" className={cell}>
              {t('pcp.lots.status')}
            </th>
            <th scope="col" className={`${cell} text-right`}>
              {t('pcp.lots.remaining')}
            </th>
            {!finished && (
              <th scope="col" className={`${cell} text-right`}>
                {t('pcp.lots.actions')}
              </th>
            )}
          </tr>
        </thead>
        <tbody>
          {lots.map((lot) => (
            <tr key={lot.lot_id} data-testid={lot.lot_id} className="border-t border-divider">
              <th scope="row" className={`${cell} font-normal`}>
                <Link
              to={`/games/${game.game_id}/lots/${lot.lot_id}`}
              className="id-tag underline-offset-2 hover:underline"
            >
              {lot.lot_id}
            </Link>
                {lot.allocated_lines.map((lid) => (
                  <span
                    key={lid}
                    className="ml-1.5 rounded-box border border-outline-soft bg-surface-sunken px-1.5 py-0.5 font-mono text-xs"
                  >
                    {lid}
                  </span>
                ))}
              </th>
              <td className={cell}>{t(`pcp.material.${lot.material}`)}</td>
              <td className={cell}>{t(`pcp.lotStatus.${lot.status}`)}</td>
              <td className={`${cell} text-right font-mono tabular-nums`}>{lotAmount(lot)}</td>
              {!finished && (
                <td className={`${cell} text-right`}>
                  {lot.segregable && (
                    <SegregateControl
                      lotId={lot.lot_id}
                      confirming={confirmSegregate === lot.lot_id}
                      pending={segregate.isPending}
                      onAsk={() => setConfirmSegregate(lot.lot_id)}
                      onCancel={() => setConfirmSegregate(null)}
                      onConfirm={() => segregate.mutate(lot.lot_id)}
                    />
                  )}
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  )
}

function SegregateControl(props: {
  lotId: string
  confirming: boolean
  pending: boolean
  onAsk: () => void
  onCancel: () => void
  onConfirm: () => void
}) {
  const { lotId, confirming, pending, onAsk, onCancel, onConfirm } = props
  const { t } = useTranslation()
  if (confirming) {
    return (
      <span className="inline-flex flex-wrap items-center gap-1.5">
        <button
          type="button"
          className="btn btn-primary min-h-11 px-3 text-xs"
          aria-disabled={pending}
          onClick={() => !pending && onConfirm()}
        >
          {t('pcp.lots.confirmSegregate')}
        </button>
        <button type="button" className="btn btn-secondary min-h-11 px-3 text-xs" onClick={onCancel}>
          {t('pcp.recipes.cancel')}
        </button>
      </span>
    )
  }
  return (
    <button
      type="button"
      className="btn btn-secondary min-h-11 px-3 text-xs"
      aria-label={t('pcp.lots.segregateLot', { lot: lotId })}
      onClick={onAsk}
    >
      <ShieldAlert aria-hidden className="size-3.5" />
      {t('pcp.lots.segregate')}
    </button>
  )
}
