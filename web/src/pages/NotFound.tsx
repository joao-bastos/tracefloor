import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

export function NotFound({ title, text }: { title: string; text?: string }) {
  const { t } = useTranslation()
  return (
    <main className="mx-auto grid max-w-7xl justify-items-start gap-4 px-4 py-6 md:px-6">
      <h1 className="text-[1.625rem] md:text-[2rem]">{title}</h1>
      {text && <p>{text}</p>}
      <Link to="/" className="btn btn-secondary">
        {t('error.backToLevels')}
      </Link>
    </main>
  )
}
