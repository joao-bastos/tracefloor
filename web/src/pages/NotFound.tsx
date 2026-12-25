import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

export function NotFound({
  title,
  text,
  backTo = '/',
  backLabel,
}: {
  title: string
  text?: string
  backTo?: string
  backLabel?: string
}) {
  const { t } = useTranslation()
  return (
    <main className="mx-auto grid max-w-7xl justify-items-start gap-4 px-4 py-6 md:px-6">
      <h1 className="text-[1.625rem] md:text-[2rem]">{title}</h1>
      {text && <p>{text}</p>}
      <Link to={backTo} className="btn btn-secondary">
        {backLabel ?? t('error.backToLevels')}
      </Link>
    </main>
  )
}
