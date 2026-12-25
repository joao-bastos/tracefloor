import { Star } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { percent } from '../lib/format'

const SLOTS = [1, 2, 3] as const

export function StarRating({
  stars,
  oee,
  scope = 'line',
}: {
  stars: number | null | undefined
  oee: number | null | undefined
  scope?: 'plant' | 'line'
}) {
  const { t, i18n } = useTranslation()
  const language = i18n.resolvedLanguage ?? 'en'
  if (stars == null || oee == null) return null

  const formattedOee = percent(oee, language)
  return (
    <div
      data-testid={`stars-${scope}`}
      className="inline-flex flex-wrap items-center gap-1.5 rounded-box border border-outline-soft bg-surface px-2 py-1 text-text-primary"
    >
      <span
        role="img"
        aria-label={t('diorama.stars.label', { stars })}
        className="inline-flex items-center gap-0.5"
      >
        {SLOTS.map((slot) => (
          <Star
            key={slot}
            aria-hidden
            className={`size-4 ${
              slot <= stars
                ? 'fill-star-filled text-outline'
                : 'fill-star-empty text-outline-soft'
            }`}
          />
        ))}
      </span>
      <span className="font-mono text-xs font-semibold tabular-nums">
        {scope === 'plant'
          ? t('diorama.stars.plantSummary', { oee: formattedOee })
          : t('diorama.stars.lineSummary', { oee: formattedOee })}
      </span>
    </div>
  )
}
