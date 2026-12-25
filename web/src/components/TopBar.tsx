import { Moon, PauseCircle, Sparkles, Sun, Volume2, VolumeX } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link, NavLink, useMatch } from 'react-router'
import { chooseLanguage, LANGUAGES } from '../i18n'
import { usePreferences, type ViewMode } from '../lib/preferences'
import { playClick, unlockAudio } from '../lib/sound'

const LABEL = { en: 'EN', 'pt-BR': 'PT-BR' }
const VIEWS: readonly ViewMode[] = ['diorama', 'plain']

export function TopBar() {
  const { t, i18n } = useTranslation()
  const gameId = useMatch('/games/:gameId/*')?.params.gameId
  const { view, theme, sound, motion, setView, setTheme, setSound, setMotion } = usePreferences()
  const soundOn = sound === 'on'
  const darkOn = theme === 'dark'
  const reducedOn = motion === 'reduced'

  return (
    <header className="border-b-2 border-outline bg-surface">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-x-3 gap-y-2 px-4 py-2 md:px-6">
        <Link to="/" aria-label={t('app.home')} className="font-display text-xl font-bold">
          {t('app.name')}
        </Link>
        {gameId && <GameNav gameId={gameId} />}
        <div className="flex flex-wrap items-center gap-2">
          <div role="group" aria-label={t('prefs.viewLabel')} className="flex">
            {VIEWS.map((option) => (
              <button
                key={option}
                type="button"
                aria-pressed={view === option}
                onClick={() => {
                  unlockAudio(soundOn)
                  playClick(soundOn)
                  setView(option)
                }}
                className="-ml-0.5 min-h-11 border-2 border-outline px-2.5 font-mono text-xs font-medium first:ml-0 first:rounded-l-box last:rounded-r-box aria-pressed:bg-outline aria-pressed:text-surface sm:px-3 sm:text-sm"
              >
                {t(`prefs.view.${option}`)}
              </button>
            ))}
          </div>
          <button
            type="button"
            aria-pressed={darkOn}
            aria-label={darkOn ? t('prefs.theme.switchLight') : t('prefs.theme.switchDark')}
            title={darkOn ? t('prefs.theme.switchLight') : t('prefs.theme.switchDark')}
            onClick={() => {
              unlockAudio(soundOn)
              playClick(soundOn)
              setTheme(darkOn ? 'light' : 'dark')
            }}
            className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-box border-2 border-outline bg-surface px-2.5 text-text-primary hover:bg-surface-sunken aria-pressed:bg-outline aria-pressed:text-surface"
          >
            {darkOn ? <Sun aria-hidden className="size-4" /> : <Moon aria-hidden className="size-4" />}
          </button>
          <button
            type="button"
            aria-pressed={reducedOn}
            aria-label={reducedOn ? t('prefs.motion.enable') : t('prefs.motion.reduce')}
            title={reducedOn ? t('prefs.motion.enable') : t('prefs.motion.reduce')}
            onClick={() => {
              unlockAudio(soundOn)
              playClick(soundOn)
              setMotion(reducedOn ? 'system' : 'reduced')
            }}
            className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-box border-2 border-outline bg-surface px-2.5 text-text-primary hover:bg-surface-sunken aria-pressed:bg-outline aria-pressed:text-surface"
          >
            {reducedOn ? (
              <PauseCircle aria-hidden className="size-4" />
            ) : (
              <Sparkles aria-hidden className="size-4" />
            )}
          </button>
          <button
            type="button"
            aria-pressed={soundOn}
            aria-label={soundOn ? t('prefs.sound.turnOff') : t('prefs.sound.turnOn')}
            title={soundOn ? t('prefs.sound.turnOff') : t('prefs.sound.turnOn')}
            onClick={() => {
              const next = !soundOn
              if (next) {
                unlockAudio(true)
                playClick(true)
              }
              setSound(next ? 'on' : 'off')
            }}
            className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-box border-2 border-outline bg-surface px-2.5 text-text-primary hover:bg-surface-sunken aria-pressed:bg-outline aria-pressed:text-surface"
          >
            {soundOn ? (
              <Volume2 aria-hidden className="size-4" />
            ) : (
              <VolumeX aria-hidden className="size-4" />
            )}
          </button>
          <div role="group" aria-label={t('app.language')} className="flex">
            {LANGUAGES.map((language) => (
              <button
                key={language}
                type="button"
                lang={language}
                aria-pressed={i18n.resolvedLanguage === language}
                onClick={() => chooseLanguage(language)}
                className="-ml-0.5 min-h-11 min-w-11 border-2 border-outline px-2.5 font-mono text-xs font-medium first:ml-0 first:rounded-l-box last:rounded-r-box aria-pressed:bg-outline aria-pressed:text-surface sm:px-3 sm:text-sm"
              >
                {LABEL[language]}
              </button>
            ))}
          </div>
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
