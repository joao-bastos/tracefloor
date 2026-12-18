import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Info, LoaderCircle, Play } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'
import { api, ApiError, type Game } from '../api/client'
import { ErrorBanner } from '../components/ErrorBanner'
import { Incidents } from '../components/Incidents'
import { LineCard } from '../components/LineCard'
import { NO_VALUE } from '../lib/format'
import { NotFound } from './NotFound'

export function Factory() {
  const { gameId = '' } = useParams()
  const { t } = useTranslation()
  const game = useQuery({ queryKey: ['game', gameId], queryFn: () => api.game(gameId) })

  if (game.error instanceof ApiError && game.error.code === 'game_not_found') {
    return <NotFound title={t('error.gameNotFoundTitle')} text={t('error.code.game_not_found')} />
  }
  return (
    <main className="mx-auto grid max-w-7xl gap-6 px-4 pt-6 pb-28 md:px-6 md:pb-6">
      {game.isPending && <p role="status">{t('plant.loading')}</p>}
      {game.error && <ErrorBanner error={game.error} onRetry={() => void game.refetch()} />}
      {game.data && <Plant game={game.data} />}
    </main>
  )
}

function Plant({ game }: { game: Game }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const gameKey = ['game', game.game_id]
  const shiftRan = (next: Game) => {
    queryClient.setQueryData(gameKey, next)
    // A shift moves the queue and uses lots: the PCP must load them again.
    for (const key of ['orders', 'lots']) {
      void queryClient.invalidateQueries({ queryKey: [key, game.game_id] })
    }
  }
  const shift = useMutation({
    mutationFn: () => api.runShift(game.game_id),
    onSuccess: shiftRan,
  })

  // The shift may have run even though its answer was lost, so look before running another one.
  const retry = useMutation({
    mutationFn: async () => {
      const current = await api.game(game.game_id)
      const alreadyRan = current.shifts_run > game.shifts_run || current.status === 'finished'
      return alreadyRan ? current : api.runShift(game.game_id)
    },
    onSuccess: (next) => {
      shiftRan(next)
      shift.reset()
    },
  })

  const running = shift.isPending || retry.isPending
  const finished = game.status === 'finished'
  const blocked = running || finished
  const error = running ? null : (retry.error ?? shift.error)

  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-[1.625rem] leading-tight md:text-[2rem]">
            {t(`level.${game.level_id}`)}
          </h1>
          <p className="mt-1 font-mono text-sm text-text-secondary">
            <span className="font-medium text-text-primary">
              {t('plant.clock', { day: game.day, shift: game.shift ?? NO_VALUE })}
            </span>
            <span className="block">
              {t('plant.progress', { done: game.shifts_run, total: game.shift_count })}
            </span>
          </p>
        </div>
        <div className="fixed inset-x-0 bottom-0 z-10 border-t-2 border-outline bg-surface p-3 md:static md:border-0 md:bg-transparent md:p-0">
          <button
            type="button"
            className="btn btn-primary w-full md:w-auto"
            aria-disabled={blocked}
            onClick={() => {
              if (blocked) return
              retry.reset()
              shift.mutate()
            }}
          >
            {running ? (
              <LoaderCircle aria-hidden className="size-5 motion-safe:animate-spin" />
            ) : (
              <Play aria-hidden className="size-5" />
            )}
            {running ? t('plant.running') : t('plant.runShift')}
          </button>
        </div>
      </div>

      <p role="status" className="sr-only">
        {!running &&
          game.shift !== null &&
          t('plant.shiftDone', { day: game.day, shift: game.shift })}
      </p>

      {error && <ErrorBanner error={error} onRetry={() => retry.mutate()} />}
      {finished && (
        <div className="card flex flex-wrap items-center gap-x-4 gap-y-3 bg-surface-sunken">
          <Info aria-hidden className="size-6 shrink-0" />
          <p className="flex-1 basis-48">
            <strong>{t('plant.complete')}</strong>
            <span className="block text-text-secondary">{t('plant.completeHint')}</span>
          </p>
          <Link to="/" className="btn btn-secondary">
            {t('plant.allLevels')}
          </Link>
        </div>
      )}
      <Incidents game={game} />
      {game.lines.map((line) => (
        <LineCard key={line.line_id} line={line} started={game.shift !== null} />
      ))}
    </>
  )
}
