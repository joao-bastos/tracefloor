import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowDown, ArrowUp, LoaderCircle, Plus } from 'lucide-react'
import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useParams } from 'react-router'
import { api, ApiError, type Game, type Lot, type Order, type Sku } from '../api/client'
import { ErrorBanner } from '../components/ErrorBanner'
import { LotsSection } from '../components/LotsSection'
import { RecipesSection } from '../components/RecipesSection'
import { integer, NO_VALUE } from '../lib/format'
import { queueOf } from '../lib/queue'
import { NotFound } from './NotFound'

/** The errors that belong to one field of the form; any other error is a banner. */
const FIELD_OF_ERROR = {
  sku_not_found: 'sku',
  line_not_found: 'line',
  invalid_quantity: 'quantity',
} as const

type Field = (typeof FIELD_OF_ERROR)[keyof typeof FIELD_OF_ERROR]

function fieldOf(error: Error | null): Field | null {
  if (!(error instanceof ApiError)) return null
  return FIELD_OF_ERROR[error.code as keyof typeof FIELD_OF_ERROR] ?? null
}

export function Pcp() {
  const { gameId = '' } = useParams()
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const game = useQuery({ queryKey: ['game', gameId], queryFn: () => api.game(gameId) })
  const orders = useQuery({ queryKey: ['orders', gameId], queryFn: () => api.orders(gameId) })
  const lots = useQuery({ queryKey: ['lots', gameId], queryFn: () => api.lots(gameId) })
  const skus = useQuery({ queryKey: ['skus', gameId], queryFn: () => api.skus(gameId) })
  const queries = [game, orders, lots, skus]

  if (queries.some((query) => query.error instanceof ApiError && query.error.code === 'game_not_found')) {
    return <NotFound title={t('error.gameNotFoundTitle')} text={t('error.code.game_not_found')} />
  }
  const error = queries.find((query) => query.error)?.error
  // A change may have been made even when its answer was lost: show what the server holds now.
  const reload = () => {
    for (const key of ['game', 'orders', 'lots', 'skus']) {
      void queryClient.invalidateQueries({ queryKey: [key, gameId] })
    }
  }

  return (
    <main className="mx-auto grid max-w-7xl gap-6 px-4 py-6 md:px-6">
      <div>
        <h1 className="text-[1.625rem] leading-tight md:text-[2rem]">{t('pcp.title')}</h1>
        {game.data && (
          <p className="mt-1 font-mono text-sm text-text-secondary">
            {t(`level.${game.data.level_id}`)} ·{' '}
            {t('plant.clock', { day: game.data.day, shift: game.data.shift ?? NO_VALUE })}
          </p>
        )}
      </div>
      {queries.some((query) => query.isPending) && !error && (
        <p role="status">{t('pcp.loading')}</p>
      )}
      {error && <ErrorBanner error={error} onRetry={reload} />}
      {game.data && orders.data && lots.data && skus.data && (
        <Planning
          game={game.data}
          orders={orders.data}
          lots={lots.data}
          skus={skus.data}
          onRetry={reload}
        />
      )}
    </main>
  )
}

function Planning(props: {
  game: Game
  orders: Order[]
  lots: Lot[]
  skus: Sku[]
  onRetry: () => void
}) {
  const { game, orders, lots, skus, onRetry } = props
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [announcement, setAnnouncement] = useState('')
  // On a phone one line's queue shows at a time, picked by its tab (web/DESIGN.md).
  const [shownLine, setShownLine] = useState(game.lines[0]?.line_id ?? '')
  const refresh = () => queryClient.invalidateQueries({ queryKey: ['orders', game.game_id] })

  const cancel = useMutation({
    mutationFn: (orderId: string) => api.cancelOrder(game.game_id, orderId),
    onSuccess: async (order) => {
      await refresh()
      setAnnouncement(t('pcp.queue.cancelled', { order: order.order_id }))
    },
  })

  const reorder = useMutation({
    mutationFn: ({ lineId, orderIds }: { lineId: string; orderIds: string[] }) =>
      api.reorderOrders(game.game_id, lineId, orderIds),
    onSuccess: async (_, vars) => {
      await refresh()
      setAnnouncement(t('pcp.queue.reordered', { line: vars.lineId }))
    },
  })

  const queueError = cancel.error ?? reorder.error

  return (
    <>
      <p role="status" className="sr-only">
        {announcement}
      </p>
      {queueError && (
        <ErrorBanner
          error={queueError}
          onRetry={() => {
            cancel.reset()
            reorder.reset()
            onRetry()
          }}
        />
      )}
      <div className="grid items-start gap-6 xl:grid-cols-[1fr_2fr]">
        <OrderForm game={game} onPlanned={setAnnouncement} onRetry={onRetry} />
        <div className="grid items-start gap-6 md:grid-cols-2">
          <div role="group" aria-label={t('pcp.queue.lines')} className="flex md:hidden">
            {game.lines.map(({ line_id }) => (
              <button
                key={line_id}
                type="button"
                aria-pressed={shownLine === line_id}
                onClick={() => setShownLine(line_id)}
                className="-ml-0.5 flex min-h-11 flex-1 items-center justify-center border-2 border-outline bg-surface px-4 font-semibold first:ml-0 first:rounded-l-box last:rounded-r-box aria-pressed:bg-outline aria-pressed:text-surface"
              >
                {t('plant.line', { number: line_id.slice(1) })}
              </button>
            ))}
          </div>
          {game.lines.map((line) => (
            <Queue
              key={line.line_id}
              shownOnPhone={shownLine === line.line_id}
              lineId={line.line_id}
              orders={queueOf(orders, line.line_id)}
              finished={game.status === 'finished'}
              cancelling={cancel.isPending ? cancel.variables : undefined}
              reordering={reorder.isPending}
              onCancel={(orderId) => {
                if (cancel.isPending) return
                cancel.reset()
                cancel.mutate(orderId)
              }}
              onReorder={(orderIds) => {
                if (reorder.isPending) return
                reorder.reset()
                reorder.mutate({ lineId: line.line_id, orderIds })
              }}
            />
          ))}
        </div>
      </div>
      <LotsSection game={game} lots={lots} onAnnounce={setAnnouncement} onRetry={onRetry} />
      <RecipesSection
        gameId={game.game_id}
        finished={game.status === 'finished'}
        skus={skus}
        onAnnounce={setAnnouncement}
        onRetry={onRetry}
      />
    </>
  )
}

function OrderForm(props: {
  game: Game
  onPlanned: (message: string) => void
  onRetry: () => void
}) {
  const { game, onPlanned, onRetry } = props
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const headingId = useId()
  const [sku, setSku] = useState(game.skus[0] ?? '')
  const [line, setLine] = useState(game.lines[0]?.line_id ?? '')
  const [quantity, setQuantity] = useState('')

  const plan = useMutation({
    // An empty field is 0, so the server answers with the same invalid_quantity as for 0.
    mutationFn: () =>
      api.planOrder(game.game_id, { sku_id: sku, line_id: line, quantity: Number(quantity) }),
    onSuccess: async (order) => {
      await queryClient.invalidateQueries({ queryKey: ['orders', game.game_id] })
      setQuantity('')
      onPlanned(t('pcp.form.planned', { order: order.order_id, line: order.line_id }))
    },
  })

  const finished = game.status === 'finished'
  const field = fieldOf(plan.error)
  const bannerError = plan.error && !field ? plan.error : null
  // Each field: its control's attributes, and the server's message under it when it is wrong.
  const parts = (name: Field) => {
    const wrong = field === name
    const errorId = `${headingId}-${name}-error`
    return {
      id: `${headingId}-${name}`,
      control: {
        id: `${headingId}-${name}`,
        'aria-invalid': wrong || undefined,
        'aria-describedby': wrong ? errorId : undefined,
        className: `min-h-11 w-full rounded-box border-2 bg-surface px-3 ${
          wrong ? 'border-status-stopped' : 'border-outline'
        }`,
      },
      error: wrong && (
        <p id={errorId} className="text-sm font-semibold text-error-text">
          {t(`error.code.${(plan.error as ApiError).code}`)}
        </p>
      ),
    }
  }
  const skuField = parts('sku')
  const lineField = parts('line')
  const quantityField = parts('quantity')

  return (
    <section aria-labelledby={headingId} className="card grid gap-4">
      <div>
        <h2 id={headingId} className="text-xl">
          {t('pcp.form.title')}
        </h2>
        <p className="mt-1 text-sm text-text-secondary">
          {finished ? t('pcp.form.closed') : t('pcp.form.hint')}
        </p>
      </div>
      {bannerError && (
        <ErrorBanner
          error={bannerError}
          onRetry={() => {
            plan.reset()
            onRetry()
          }}
        />
      )}
      <form
        noValidate
        className="grid gap-4"
        onSubmit={(event) => {
          event.preventDefault()
          if (plan.isPending || finished) return
          plan.reset()
          plan.mutate()
        }}
      >
        <fieldset disabled={finished} className="grid gap-4 sm:grid-cols-2 xl:grid-cols-1">
          <div className="grid gap-1">
            <label htmlFor={skuField.id} className="font-semibold">
              {t('pcp.form.sku')}
            </label>
            <select {...skuField.control} value={sku} onChange={(event) => setSku(event.target.value)}>
              {game.skus.map((skuId) => (
                <option key={skuId} value={skuId}>
                  {skuId}
                </option>
              ))}
            </select>
            {skuField.error}
          </div>
          <div className="grid gap-1">
            <label htmlFor={lineField.id} className="font-semibold">
              {t('pcp.form.line')}
            </label>
            <select
              {...lineField.control}
              value={line}
              onChange={(event) => setLine(event.target.value)}
            >
              {game.lines.map(({ line_id }) => (
                <option key={line_id} value={line_id}>
                  {t('plant.line', { number: line_id.slice(1) })} ({line_id})
                </option>
              ))}
            </select>
            {lineField.error}
          </div>
          <div className="grid gap-1 sm:col-span-2 xl:col-span-1">
            <label htmlFor={quantityField.id} className="font-semibold">
              {t('pcp.form.quantity')}
            </label>
            <input
              {...quantityField.control}
              type="number"
              inputMode="numeric"
              min={1}
              step={1}
              value={quantity}
              onChange={(event) => setQuantity(event.target.value)}
            />
            {quantityField.error}
          </div>
        </fieldset>
        <button
          type="submit"
          className="btn btn-primary justify-self-start"
          aria-disabled={plan.isPending || finished}
        >
          {plan.isPending ? (
            <LoaderCircle aria-hidden className="size-5 motion-safe:animate-spin" />
          ) : (
            <Plus aria-hidden className="size-5" />
          )}
          {plan.isPending ? t('pcp.form.submitting') : t('pcp.form.submit')}
        </button>
      </form>
    </section>
  )
}

function Queue(props: {
  shownOnPhone: boolean
  lineId: string
  orders: Order[]
  finished: boolean
  cancelling: string | undefined
  reordering: boolean
  onCancel: (orderId: string) => void
  onReorder: (orderIds: string[]) => void
}) {
  const { shownOnPhone, lineId, orders, finished, cancelling, reordering, onCancel, onReorder } =
    props
  const { t, i18n } = useTranslation()
  const language = i18n.resolvedLanguage ?? 'en'
  const headingId = useId()
  const reorderableIds = orders.filter((o) => o.reorderable).map((o) => o.order_id)

  const move = (orderId: string, delta: -1 | 1) => {
    const idx = reorderableIds.indexOf(orderId)
    const nextIdx = idx + delta
    if (idx < 0 || nextIdx < 0 || nextIdx >= reorderableIds.length) return
    const next = [...reorderableIds]
    const current = next[idx]
    const target = next[nextIdx]
    if (current === undefined || target === undefined) return
    next[idx] = target
    next[nextIdx] = current
    onReorder(next)
  }

  return (
    <section
      aria-labelledby={headingId}
      data-testid={`queue-${lineId}`}
      className={`card gap-3 md:grid ${shownOnPhone ? 'grid' : 'hidden'}`}
    >
      <div className="flex items-center gap-3">
        <h2 id={headingId} className="text-xl">
          {t('pcp.queue.title', { number: lineId.slice(1) })}
        </h2>
        <span className="id-tag">{lineId}</span>
      </div>
      {orders.length === 0 ? (
        <p className="text-text-secondary">{t('pcp.queue.empty')}</p>
      ) : (
        <ol className="grid gap-3">
          {orders.map((order) => {
            const rIdx = reorderableIds.indexOf(order.order_id)
            return (
              <li
                key={order.order_id}
                data-testid={order.order_id}
                className="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-box border-2 border-outline-soft p-3"
              >
                <span className="id-tag">{order.order_id}</span>
                <span className="font-mono text-sm">{order.sku_id}</span>
                <span
                  className={`rounded-box border px-1.5 py-0.5 text-xs font-medium ${
                    order.status === 'planned'
                      ? 'border-dashed border-outline-soft'
                      : 'border-outline-soft bg-surface-sunken'
                  }`}
                >
                  {t(`pcp.orderStatus.${order.status}`)}
                </span>
                <span className="text-sm">
                  <span className="text-text-secondary">{t('pcp.queue.produced')} </span>
                  <span className="font-mono tabular-nums">
                    {t('pcp.queue.amount', {
                      produced: integer(order.produced, language),
                      quantity: integer(order.quantity, language),
                    })}
                  </span>
                </span>
                {order.reorderable && !finished && reorderableIds.length > 1 && (
                  <span className="inline-flex items-center gap-1">
                    <button
                      type="button"
                      className="btn btn-secondary min-h-11 px-2 text-xs"
                      aria-label={t('pcp.queue.moveUp', { order: order.order_id })}
                      aria-disabled={reordering || rIdx <= 0}
                      onClick={() => !reordering && rIdx > 0 && move(order.order_id, -1)}
                    >
                      <ArrowUp aria-hidden className="size-4" />
                    </button>
                    <button
                      type="button"
                      className="btn btn-secondary min-h-11 px-2 text-xs"
                      aria-label={t('pcp.queue.moveDown', { order: order.order_id })}
                      aria-disabled={reordering || rIdx >= reorderableIds.length - 1}
                      onClick={() =>
                        !reordering && rIdx < reorderableIds.length - 1 && move(order.order_id, 1)
                      }
                    >
                      <ArrowDown aria-hidden className="size-4" />
                    </button>
                  </span>
                )}
                {order.cancellable && (
                  <button
                    type="button"
                    className="btn btn-secondary ml-auto min-h-11 px-3 text-sm"
                    aria-label={t('pcp.queue.cancelOrder', { order: order.order_id })}
                    aria-disabled={cancelling !== undefined}
                    onClick={() => onCancel(order.order_id)}
                  >
                    {cancelling === order.order_id && (
                      <LoaderCircle aria-hidden className="size-4 motion-safe:animate-spin" />
                    )}
                    {t('pcp.queue.cancel')}
                  </button>
                )}
              </li>
            )
          })}
        </ol>
      )}
    </section>
  )
}
