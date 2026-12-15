import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { chooseLanguage, LANGUAGES } from '../i18n'

const LABEL = { en: 'EN', 'pt-BR': 'PT-BR' }

export function TopBar() {
  const { t, i18n } = useTranslation()
  return (
    <header className="border-b-2 border-outline bg-surface">
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4 py-2 md:px-6">
        <Link to="/" aria-label={t('app.home')} className="font-display text-xl font-bold">
          {t('app.name')}
        </Link>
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
