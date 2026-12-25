import { useMutation, useQuery } from '@tanstack/react-query'
import { Lock } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'
import { api, type Level } from '../api/client'
import { EntryDioramaBanner } from '../components/EntryDioramaBanner'
import { ErrorBanner } from '../components/ErrorBanner'
import { usePreferences } from '../lib/preferences'

export function Entry() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { view } = usePreferences()
  const [sandboxSeed, setSandboxSeed] = useState('')
  const [seedError, setSeedError] = useState(false)
  const levels = useQuery({ queryKey: ['levels'], queryFn: api.levels })
  const start = useMutation({
    mutationFn: (vars: { levelId: string; seed?: number }) => api.createGame(vars.levelId, vars.seed),
    onSuccess: (game) => navigate(`/games/${game.game_id}`),
  })

  const startSandbox = () => {
    if (start.isPending) return
    const trimmed = sandboxSeed.trim()
    if (trimmed === '') {
      setSeedError(false)
      start.mutate({ levelId: 'sandbox' })
      return
    }
    const parsed = Number(trimmed)
    if (!Number.isInteger(parsed) || parsed < 0) {
      setSeedError(true)
      return
    }
    setSeedError(false)
    start.mutate({ levelId: 'sandbox', seed: parsed })
  }

  return (
    <main className="mx-auto grid max-w-7xl gap-6 px-4 py-6 md:px-6">
      {view === 'diorama' && <EntryDioramaBanner />}
      <div>
        <h1 className="text-[1.625rem] leading-tight md:text-[2rem]">{t('entry.title')}</h1>
        <p className="mt-1 text-text-secondary">{t('entry.intro')}</p>
      </div>
      {start.error && (
        <ErrorBanner error={start.error} onRetry={() => start.mutate(start.variables)} />
      )}
      <section aria-labelledby="sandbox-heading" className="card grid gap-4 md:flex md:items-end md:justify-between">
        <div className="grid gap-1">
          <h2 id="sandbox-heading" className="text-xl">
            {t('entry.sandbox.title')}
          </h2>
          <p className="max-w-2xl text-text-secondary">{t('entry.sandbox.description')}</p>
        </div>
        <div className="grid gap-2">
          <div className="flex flex-wrap items-end gap-3">
            <label className="grid gap-1 text-sm">
              <span className="font-medium text-text-secondary">{t('entry.sandbox.seed')}</span>
              <input
                type="number"
                min={0}
                step={1}
                value={sandboxSeed}
                placeholder={t('entry.sandbox.seedPlaceholder')}
                aria-invalid={seedError}
                onChange={(event) => {
                  setSandboxSeed(event.target.value)
                  if (seedError) setSeedError(false)
                }}
                className="min-h-11 w-32 rounded-box border-2 border-outline bg-surface px-3 font-mono text-sm"
              />
            </label>
            <button
              type="button"
              className="btn btn-primary"
              aria-disabled={start.isPending}
              onClick={startSandbox}
            >
              {start.isPending ? t('entry.sandbox.starting') : t('entry.sandbox.start')}
            </button>
          </div>
          {seedError && (
            <p role="alert" className="text-sm font-semibold text-error-text">
              {t('entry.sandbox.invalidSeed')}
            </p>
          )}
        </div>
      </section>
      {levels.isPending && <p role="status">{t('entry.loading')}</p>}
      {levels.error && <ErrorBanner error={levels.error} onRetry={() => void levels.refetch()} />}
      {levels.data && (
        <section className="grid gap-4">
          <p className="font-mono text-sm text-text-secondary">
            {t('entry.available', {
              open: levels.data.filter((level) => level.available).length,
              total: levels.data.length,
            })}
          </p>
          <ol className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
            {levels.data.map((level) => (
              <LevelCard
                key={level.level_id}
                level={level}
                starting={start.isPending}
                onStart={() => start.mutate({ levelId: level.level_id })}
              />
            ))}
          </ol>
        </section>
      )}
    </main>
  )
}

function LevelCard(props: { level: Level; starting: boolean; onStart: () => void }) {
  const { level, starting, onStart } = props
  const { t } = useTranslation()
  const name = t(`level.${level.level_id}`)
  if (!level.available) {
    return (
      <li className="card flex flex-col gap-3 bg-surface-sunken text-text-muted">
        <h2 className="text-xl">{name}</h2>
        <p className="mt-auto flex items-center gap-2">
          <Lock aria-hidden className="size-4" />
          {t('entry.locked')}
        </p>
      </li>
    )
  }
  return (
    <li className="card flex flex-col gap-3">
      <h2 className="text-xl">{name}</h2>
      <p className="flex flex-wrap gap-x-4 text-text-secondary">
        <span>{t('entry.shifts', { count: level.shifts ?? 0 })}</span>
        <span>{t('entry.difficulty', { value: level.difficulty })}</span>
      </p>
      <button
        type="button"
        className="btn btn-primary mt-auto self-start"
        aria-label={starting ? undefined : t('entry.startLevel', { level: name })}
        aria-disabled={starting}
        onClick={() => !starting && onStart()}
      >
        {starting ? t('entry.starting') : t('entry.start')}
      </button>
    </li>
  )
}
