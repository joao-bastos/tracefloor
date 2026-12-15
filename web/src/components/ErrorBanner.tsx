import { CircleAlert } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { ApiError } from '../api/client'

export function ErrorBanner({ error, onRetry }: { error: Error; onRetry: () => void }) {
  const { t } = useTranslation()
  const code = error instanceof ApiError ? error.code : 'unknown'
  return (
    <div
      role="alert"
      className="card flex flex-wrap items-center gap-x-4 gap-y-3 bg-status-stopped-bg text-status-stopped-text"
    >
      <CircleAlert aria-hidden className="size-6 shrink-0" />
      <div className="min-w-0 flex-1 basis-48">
        <p className="font-semibold">{t([`error.code.${code}`, 'error.code.unknown'])}</p>
        <p className="font-mono text-xs break-words">{code}</p>
      </div>
      <button type="button" className="btn btn-secondary" onClick={onRetry}>
        {t('error.tryAgain')}
      </button>
    </div>
  )
}
