import { useId } from 'react'
import { useTranslation } from 'react-i18next'
import type { Game } from '../api/client'

export function Incidents({ game }: { game: Game }) {
  const { t } = useTranslation()
  const headingId = useId()
  return (
    <section aria-labelledby={headingId} className="card grid gap-3">
      <h2 id={headingId} className="text-xl">
        {t('incident.title')}
      </h2>
      {game.open_incidents.length === 0 ? (
        <p className="text-text-secondary">
          {t('incident.empty')} {game.status === 'running' && t('incident.emptyHint')}
        </p>
      ) : (
        <ul className="grid gap-3">
          {game.open_incidents.map((incident) => (
            <li
              key={incident.incident_id}
              className="flex flex-wrap items-baseline gap-x-6 gap-y-2 border-t border-divider pt-3"
            >
              <span className="id-tag">{incident.incident_id}</span>
              <dl className="flex flex-wrap gap-x-6 gap-y-2">
                <Fact label={t('incident.symptom')}>
                  <span className="font-semibold">{t(`symptom.${incident.symptom}`)}</span>
                </Fact>
                <Fact label={t('incident.stations')}>
                  {incident.station_ids.map((stationId) => (
                    <span key={stationId} className="id-tag">
                      {stationId}
                    </span>
                  ))}
                </Fact>
                <Fact label={t('incident.shift')}>
                  <span className="id-tag">{incident.shift_id}</span>
                </Fact>
              </dl>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

function Fact({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-wrap items-baseline gap-2">
      <dt className="text-sm text-text-secondary">{label}</dt>
      <dd className="flex flex-wrap gap-2">{children}</dd>
    </div>
  )
}
