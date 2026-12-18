import { useTranslation } from 'react-i18next'
import { Link, NavLink, useMatch } from 'react-router'
import { chooseLanguage, LANGUAGES } from '../i18n'

const LABEL = { en: 'EN', 'pt-BR': 'PT-BR' }

export function TopBar() {
  const { t, i18n } = useTranslation()
  const gameId = useMatch('/games/:gameId/*')?.params.gameId
  return (
    <header className="border-b-2 border-outline bg-surface">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 py-2 md:px-6">
        <Link to="/" aria-label={t('app.home')} className="font-display text-xl font-bold">
          {t('app.name')}
        </Link>
        {gameId && <GameNav gameId={gameId} />}
        <div role="group" aria-label={t('app.language')} className="flex">
          {LANGUAGES.map((language) => (
            <button
              key={language}
              type="button"
              lang={language}
              aria-pressed={i18n.resolvedLanguage === language}
              onClick={() => chooseLanguage(language)}
              className="-ml-0.5 min-h-11 min-w-11 border-2 border-outline px-3 font-mono text-sm font-medium first:ml-0 first:rounded-l-box last:rounded-r-box aria-pressed:bg-outline aria-pressed:text-surface"
            >
              {LABEL[language]}
            </button>
          ))}
        </div>
      </div>
    </header>
  )
}

const TAB =
  'flex min-h-11 flex-1 items-center justify-center border-2 border-outline px-4 font-semibold first:rounded-l-box last:-ml-0.5 last:rounded-r-box hover:bg-surface-sunken aria-[current=page]:bg-outline aria-[current=page]:text-surface md:flex-none'

/** On a phone the tabs take a row of their own, under the name and the language. */
function GameNav({ gameId }: { gameId: string }) {
  const { t } = useTranslation()
  return (
    <nav aria-label={t('nav.label')} className="order-last flex w-full md:order-none md:w-auto">
      <NavLink end to={`/games/${gameId}`} className={TAB}>
        {t('nav.factory')}
      </NavLink>
      <NavLink end to={`/games/${gameId}/pcp`} className={TAB}>
        {t('nav.pcp')}
      </NavLink>
    </nav>
  )
}
