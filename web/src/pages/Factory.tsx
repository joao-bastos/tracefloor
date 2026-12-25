import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { FastForward, Info, LoaderCircle, Pause, Play, SkipForward } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'
import { api, ApiError, type Game } from '../api/client'
import { ErrorBanner } from '../components/ErrorBanner'
import { FactoryDiorama } from '../components/FactoryDiorama'
import { Incidents } from '../components/Incidents'
import { LineCard } from '../components/LineCard'
import { ShiftNote } from '../components/ShiftNote'
import { NO_VALUE } from '../lib/format'
import { usePreferences } from '../lib/preferences'
import { playAlert, playClick, playShiftComplete, unlockAudio } from '../lib/sound'
import { NotFound } from './NotFound'

const MAX_AUTO_TICKS = 96
const SPEEDS = ['1x', '5x'] as const

export function Factory() {
  const { gameId = '' } = useParams()
  const { t } = useTranslation()
  const game = useQuery({ queryKey: ['game', gameId], queryFn: () => api.game(gameId) })

  if (game.error instanceof ApiError && game.error.code === 'game_not_found') {
    return <NotFound title={t('error.gameNotFoundTitle')} text={t('error.code.game_not_found')} />
  }
  return (
    <main className="mx-auto grid max-w-7xl gap-6 px-4 pt-6 pb-36 md:px-6 md:pb-6">
      {game.isPending && <p role="status">{t('plant.loading')}</p>}
      {game.error && <ErrorBanner error={game.error} onRetry={() => void game.refetch()} />}
      {game.data && <Plant game={game.data} />}
    </main>
  )
}

function Plant({ game }: { game: Game }) {
  const { t } = useTranslation()
  const { view, sound } = usePreferences()
  const soundOn = sound === 'on'
  const queryClient = useQueryClient()
  const gameKey = ['game', game.game_id]
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState<'1x' | '5x'>('1x')
  const [autoPaused, setAutoPaused] = useState(false)
  const autoTicksRef = useRef(0)
  const lastActionRef = useRef<
    | { kind: 'shift' }
    | { kind: 'tick'; steps: number }
    | { kind: 'pause'; lineId: string; paused: boolean }
  >({ kind: 'shift' })

  const syncGame = (next: Game) => {
    const prevAbnormal = new Set(
      game.lines
        .flatMap((line) => line.stations)
        .filter((s) => s.status === 'alert' || s.status === 'stopped')
        .map((s) => s.station_id),
    )
    const enteredAbnormal = next.lines
      .flatMap((line) => line.stations)
      .some((s) => (s.status === 'alert' || s.status === 'stopped') && !prevAbnormal.has(s.station_id))

    if (enteredAbnormal) {
      playAlert(soundOn)
    } else if (next.shifts_run > game.shifts_run) {
      playShiftComplete(soundOn)
    }

    queryClient.setQueryData(gameKey, next)
    for (const key of ['orders', 'lots']) {
      void queryClient.invalidateQueries({ queryKey: [key, game.game_id] })
    }
  }

  const shift = useMutation({
    mutationFn: () => {
      lastActionRef.current = { kind: 'shift' }
      return api.runShift(game.game_id)
    },
    onSuccess: syncGame,
  })

  const tick = useMutation({
    mutationFn: (steps: number) => {
      lastActionRef.current = { kind: 'tick', steps }
      return api.advanceTicks(game.game_id, steps)
    },
    onSuccess: (next) => {
      syncGame(next)
      if (next.status === 'finished') {
        setPlaying(false)
      } else if (playing && autoTicksRef.current >= MAX_AUTO_TICKS) {
        setPlaying(false)
        setAutoPaused(true)
      }
    },
    onError: () => setPlaying(false),
  })

  const pauseLine = useMutation({
    mutationFn: ({ lineId, paused }: { lineId: string; paused: boolean }) => {
      lastActionRef.current = { kind: 'pause', lineId, paused }
      return api.setLinePaused(game.game_id, lineId, paused)
    },
    onSuccess: syncGame,
  })

  // The last action may have succeeded even though its answer was lost, so check before retrying.
  const retry = useMutation({
    mutationFn: async () => {
      const action = lastActionRef.current
      if (action.kind === 'pause') {
        return api.setLinePaused(game.game_id, action.lineId, action.paused)
      }
      const current = await api.game(game.game_id)
      const alreadyAdvanced =
        current.shifts_run > game.shifts_run ||
        current.shift_minute !== game.shift_minute ||
        current.status === 'finished'
      if (alreadyAdvanced) return current
      return action.kind === 'tick'
        ? api.advanceTicks(game.game_id, action.steps)
        : api.runShift(game.game_id)
    },
    onSuccess: (next) => {
      syncGame(next)
      shift.reset()
      tick.reset()
      pauseLine.reset()
    },
  })

  // Pause auto-play whenever the tab becomes hidden (H7 / criterion 12).
  useEffect(() => {
    const onVisibility = () => {
      if (document.visibilityState === 'hidden') setPlaying(false)
    }
    document.addEventListener('visibilitychange', onVisibility)
    return () => document.removeEventListener('visibilitychange', onVisibility)
  }, [])

  // Sequential Play loop: waits for each tick response, then sleeps 1000ms (1x) or 200ms (5x).
  useEffect(() => {
    if (!playing || game.status === 'finished') return
    if (tick.isPending || shift.isPending || retry.isPending) return
    if (autoTicksRef.current >= MAX_AUTO_TICKS) return
    const delay = speed === '5x' ? 200 : 1000
    const timer = window.setTimeout(() => {
      autoTicksRef.current += 1
      tick.mutate(1)
    }, delay)
    return () => window.clearTimeout(timer)
  }, [playing, speed, game.status, game.shifts_run, game.shift_minute, tick, shift.isPending, retry.isPending])

  const runningShift = shift.isPending || retry.isPending
  const busy = runningShift || tick.isPending || pauseLine.isPending
  const finished = game.status === 'finished'
  const blocked = busy || finished
  const error = busy ? null : (retry.error ?? shift.error ?? tick.error ?? pauseLine.error)

  const togglePlay = () => {
    if (finished) return
    unlockAudio(soundOn)
    playClick(soundOn)
    if (playing) {
      setPlaying(false)
    } else {
      autoTicksRef.current = 0
      setAutoPaused(false)
      retry.reset()
      shift.reset()
      tick.reset()
      pauseLine.reset()
      setPlaying(true)
    }
  }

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
            <span className="ml-2">
              {t('plant.clockTime', { time: game.clock_time, elapsed: game.shift_minute })}
            </span>
            <span className="block">
              {game.mode === 'sandbox'
                ? t('plant.sandboxProgress', { done: game.shifts_run })
                : t('plant.progress', { done: game.shifts_run, total: game.shift_count ?? 0 })}
            </span>
          </p>
        </div>
        <div className="fixed inset-x-0 bottom-0 z-10 flex flex-wrap items-center gap-2 border-t-2 border-outline bg-surface p-3 md:static md:border-0 md:bg-transparent md:p-0">
          <button
            type="button"
            className="btn btn-secondary"
            aria-pressed={playing}
            aria-disabled={finished}
            onClick={togglePlay}
          >
            {playing ? <Pause aria-hidden className="size-4" /> : <Play aria-hidden className="size-4" />}
            {playing ? t('plant.pause') : t('plant.play')}
          </button>
          <div
            role="group"
            aria-label={t('plant.speed')}
            className="inline-flex overflow-hidden rounded-box border-2 border-outline bg-surface"
          >
            {SPEEDS.map((option) => (
              <button
                key={option}
                type="button"
                aria-pressed={speed === option}
                aria-disabled={finished}
                onClick={() => !finished && setSpeed(option)}
                className={`min-h-11 px-3 font-mono text-sm font-medium ${
                  speed === option
                    ? 'bg-outline text-surface'
                    : 'bg-surface text-text-secondary'
                } ${finished ? 'opacity-60' : ''}`}
              >
                {t(`plant.speed${option}`)}
              </button>
            ))}
          </div>
          <button
            type="button"
            className="btn btn-secondary"
            aria-disabled={blocked}
            onClick={() => {
              if (blocked) return
              unlockAudio(soundOn)
              playClick(soundOn)
              setPlaying(false)
              setAutoPaused(false)
              retry.reset()
              tick.mutate(1)
            }}
          >
            {t('plant.step15m')}
          </button>
          <button
            type="button"
            className="btn btn-secondary"
            aria-disabled={blocked}
            onClick={() => {
              if (blocked) return
              unlockAudio(soundOn)
              playClick(soundOn)
              setPlaying(false)
              setAutoPaused(false)
              retry.reset()
              tick.mutate(4)
            }}
          >
            <FastForward aria-hidden className="size-4" />
            {t('plant.step1h')}
          </button>
          <button
            type="button"
            className="btn btn-primary flex-1 md:flex-none"
            aria-disabled={blocked}
            onClick={() => {
              if (blocked) return
              unlockAudio(soundOn)
              playClick(soundOn)
              setPlaying(false)
              setAutoPaused(false)
              retry.reset()
              shift.mutate()
            }}
          >
            {runningShift ? (
              <LoaderCircle aria-hidden className="size-5 motion-safe:animate-spin" />
            ) : (
              <SkipForward aria-hidden className="size-5" />
            )}
            {runningShift
              ? t('plant.running')
              : game.shift_in_progress
                ? t('plant.finishShift')
                : t('plant.runShift')}
          </button>
        </div>
      </div>

      <p role="status" className="sr-only">
        {!busy &&
          game.shift !== null &&
          t('plant.shiftDone', { day: game.day, shift: game.shift })}
      </p>

      {error && <ErrorBanner error={error} onRetry={() => retry.mutate()} />}
      {autoPaused && (
        <div role="status" className="card flex items-center gap-3 bg-surface-sunken">
          <Info aria-hidden className="size-5 shrink-0" />
          <p className="text-sm">{t('plant.autoPaused')}</p>
        </div>
      )}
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
      {view === 'diorama' ? (
        <>
          <FactoryDiorama
            game={game}
            speed={speed}
            finished={finished}
            pausingLineId={pauseLine.isPending ? (pauseLine.variables?.lineId ?? null) : null}
            onTogglePause={(lineId, paused) => {
              unlockAudio(soundOn)
              playClick(soundOn)
              pauseLine.mutate({ lineId, paused })
            }}
          />
          <ShiftNote game={game} />
          <Incidents game={game} />
        </>
      ) : (
        <>
          <Incidents game={game} />
          {game.lines.map((line) => (
            <LineCard
              key={line.line_id}
              gameId={game.game_id}
              line={line}
              started={game.shift !== null}
              shiftInProgress={game.shift_in_progress}
              finished={finished}
              pausing={pauseLine.isPending && pauseLine.variables?.lineId === line.line_id}
              onTogglePause={(paused) => {
                unlockAudio(soundOn)
                playClick(soundOn)
                pauseLine.mutate({ lineId: line.line_id, paused })
              }}
            />
          ))}
        </>
      )}
    </>
  )
}
