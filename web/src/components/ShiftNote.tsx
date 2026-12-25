import { StickyNote } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import type { Game } from '../api/client'
import { shiftNoteKey } from '../lib/dioramaState'

export function ShiftNote({ game }: { game: Game }) {
  const { t } = useTranslation()
  const key = shiftNoteKey(game.day, game.shift)
  return (
    <aside
      data-testid="shift-note"
      aria-label={t('diorama.note.title')}
      className="flex items-start gap-3 rounded-box border-2 border-outline bg-note-bg p-3 text-sm text-note-text shadow-pressed"
    >
      <StickyNote aria-hidden className="mt-0.5 size-4 shrink-0" />
      <p>
        <strong className="mr-1.5 font-display">{t('diorama.note.title')}:</strong>
        <span>{t(`diorama.note.${key}`)}</span>
      </p>
    </aside>
  )
}
