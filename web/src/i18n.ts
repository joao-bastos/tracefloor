import i18n from 'i18next'
import LanguageDetector from 'i18next-browser-languagedetector'
import { initReactI18next } from 'react-i18next'
import en from './locales/en/common.json'
import ptBR from './locales/pt-BR/common.json'

export const LANGUAGES = ['en', 'pt-BR'] as const

i18n.on('languageChanged', (language) => {
  document.documentElement.lang = language
})

void i18n
  .use(LanguageDetector)
  .use(initReactI18next)
  .init({
    resources: { en: { common: en }, 'pt-BR': { common: ptBR } },
    defaultNS: 'common',
    supportedLngs: LANGUAGES,
    fallbackLng: 'en',
    interpolation: { escapeValue: false }, // React already escapes
    detection: {
      order: ['localStorage', 'navigator'],
      lookupLocalStorage: 'tracefloor.language',
      caches: [],
      convertDetectedLanguage: (found) => (found.toLowerCase().startsWith('pt') ? 'pt-BR' : 'en'),
    },
  })

/** Only a choice made by the person is stored; otherwise the browser's language keeps deciding. */
export function chooseLanguage(language: string): void {
  localStorage.setItem('tracefloor.language', language)
  void i18n.changeLanguage(language)
}

export default i18n
