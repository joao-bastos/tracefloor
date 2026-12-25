import { useMutation, useQueryClient } from '@tanstack/react-query'
import { LoaderCircle, Pencil, Plus, Save, X } from 'lucide-react'
import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, ApiError, type BomItem, type Sku } from '../api/client'
import { ErrorBanner } from './ErrorBanner'

type BomDraft = { DOUGH: string; FILL: string; FILM: string; BOX: string }

const BOM_MATERIALS = ['DOUGH', 'FILL', 'FILM', 'BOX'] as const

const DEFAULT_BOM_DRAFT: BomDraft = {
  DOUGH: '0.06',
  FILL: '0.03',
  FILM: '1',
  BOX: '0.041667',
}

function buildBom(draft: BomDraft): BomItem[] {
  return [
    { material: 'DOUGH', quantity: Number(draft.DOUGH), unit: 'kg', basis: 'per_pack' },
    { material: 'FILL', quantity: Number(draft.FILL), unit: 'kg', basis: 'per_pack' },
    { material: 'FILM', quantity: Number(draft.FILM), unit: 'roll', basis: 'per_shift_roll' },
    { material: 'BOX', quantity: Number(draft.BOX), unit: 'unit', basis: 'per_pack' },
  ]
}

function draftFromSku(sku: Sku): BomDraft {
  const byMat = Object.fromEntries(sku.bom.map((item) => [item.material, String(item.quantity)]))
  return {
    DOUGH: byMat.DOUGH ?? DEFAULT_BOM_DRAFT.DOUGH,
    FILL: byMat.FILL ?? DEFAULT_BOM_DRAFT.FILL,
    FILM: byMat.FILM ?? DEFAULT_BOM_DRAFT.FILM,
    BOX: byMat.BOX ?? DEFAULT_BOM_DRAFT.BOX,
  }
}

export function RecipesSection(props: {
  gameId: string
  finished: boolean
  skus: Sku[]
  onAnnounce: (message: string) => void
  onRetry: () => void
}) {
  const { gameId, finished, skus, onAnnounce, onRetry } = props
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const headingId = useId()
  const [editingId, setEditingId] = useState<string | null>(null)
  const [creating, setCreating] = useState(false)

  const refresh = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ['skus', gameId] }),
      queryClient.invalidateQueries({ queryKey: ['game', gameId] }),
    ])
  }

  return (
    <section aria-labelledby={headingId} className="card grid gap-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id={headingId} className="text-xl">
            {t('pcp.recipes.title')}
          </h2>
          <p className="mt-1 text-sm text-text-secondary">{t('pcp.recipes.hint')}</p>
        </div>
        {!finished && !creating && (
          <button type="button" className="btn btn-secondary" onClick={() => setCreating(true)}>
            <Plus aria-hidden className="size-4" />
            {t('pcp.recipes.createTitle')}
          </button>
        )}
      </div>
      {creating && (
        <CreateSkuForm
          gameId={gameId}
          finished={finished}
          onCreated={async (created) => {
            await refresh()
            setCreating(false)
            onAnnounce(t('pcp.recipes.created', { sku: created.sku_id }))
          }}
          onCancel={() => setCreating(false)}
          onRetry={onRetry}
        />
      )}
      <ul className="grid min-w-0 gap-3 md:grid-cols-2 xl:grid-cols-3">
        {skus.map((sku) => (
          <li
            key={sku.sku_id}
            data-testid={`recipe-${sku.sku_id}`}
            className="grid min-w-0 gap-2 rounded-box border-2 border-outline-soft p-3"
          >
            {editingId === sku.sku_id ? (
              <EditSkuForm
                gameId={gameId}
                sku={sku}
                finished={finished}
                onDone={async (saved) => {
                  await refresh()
                  setEditingId(null)
                  onAnnounce(t('pcp.recipes.updated', { sku: saved.sku_id }))
                }}
                onCancel={() => setEditingId(null)}
                onRetry={onRetry}
              />
            ) : (
              <>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="id-tag">{sku.sku_id}</span>
                  <span className="font-semibold">{sku.name}</span>
                  <span className="rounded-box border border-outline-soft bg-surface-sunken px-1.5 py-0.5 font-mono text-xs">
                    {t(`pcp.recipes.origin.${sku.origin}`)}
                  </span>
                  {!finished && (
                    <button
                      type="button"
                      className="btn btn-secondary ml-auto min-h-11 px-3 text-sm"
                      aria-label={t('pcp.recipes.editRecipe', { name: sku.name })}
                      onClick={() => setEditingId(sku.sku_id)}
                    >
                      <Pencil aria-hidden className="size-4" />
                      {t('pcp.recipes.edit')}
                    </button>
                  )}
                </div>
                <p className="font-mono text-xs text-text-secondary tabular-nums">
                  {t('pcp.recipes.summary', {
                    rate: sku.ideal_rate_ppm,
                    setup: sku.setup_minutes,
                  })}
                </p>
                <ul className="flex flex-wrap gap-2 font-mono text-xs">
                  {sku.bom.map((item) => (
                    <li
                      key={item.material}
                      className="rounded-box border border-divider bg-surface-sunken px-2 py-1 tabular-nums"
                    >
                      {t('pcp.recipes.bomItem', {
                        material: t(`pcp.material.${item.material}`),
                        quantity: item.quantity,
                        unit: t(`pcp.unit.${item.unit}`),
                      })}
                    </li>
                  ))}
                </ul>
              </>
            )}
          </li>
        ))}
      </ul>
    </section>
  )
}

function CreateSkuForm(props: {
  gameId: string
  finished: boolean
  onCreated: (sku: Sku) => Promise<void>
  onCancel: () => void
  onRetry: () => void
}) {
  const { gameId, finished, onCreated, onCancel, onRetry } = props
  const { t } = useTranslation()
  const formId = useId()
  const [skuId, setSkuId] = useState('')
  const [name, setName] = useState('')
  const [rate, setRate] = useState('100')
  const [setup, setSetup] = useState('15')
  const [bom, setBom] = useState<BomDraft>(DEFAULT_BOM_DRAFT)

  const create = useMutation({
    mutationFn: () =>
      api.createSku(gameId, {
        sku_id: skuId.trim(),
        name: name.trim(),
        ideal_rate_ppm: Number(rate),
        setup_minutes: Number(setup),
        bom: buildBom(bom),
      }),
    onSuccess: async (created) => {
      setSkuId('')
      setName('')
      setRate('100')
      setSetup('15')
      setBom(DEFAULT_BOM_DRAFT)
      await onCreated(created)
    },
  })

  const fieldError =
    create.error instanceof ApiError &&
    ['invalid_sku', 'sku_already_exists', 'invalid_bom'].includes(create.error.code)
      ? create.error.code
      : null
  const bannerError = create.error && !fieldError ? create.error : null

  return (
    <form
      noValidate
      className="grid min-w-0 content-start gap-3 rounded-box border-2 border-outline bg-surface-sunken p-4"
      onSubmit={(event) => {
        event.preventDefault()
        if (create.isPending || finished) return
        create.reset()
        create.mutate()
      }}
    >
      <h3 className="text-lg font-semibold">{t('pcp.recipes.createTitle')}</h3>
      {bannerError && (
        <ErrorBanner
          error={bannerError}
          onRetry={() => {
            create.reset()
            onRetry()
          }}
        />
      )}
      <fieldset disabled={finished} className="grid min-w-0 gap-3">
        <label className="grid min-w-0 gap-1 text-sm">
          <span className="font-semibold">{t('pcp.recipes.code')}</span>
          <input
            id={`${formId}-skuId`}
            type="text"
            value={skuId}
            placeholder={t('pcp.recipes.codePlaceholder')}
            onChange={(event) => setSkuId(event.target.value)}
            className="min-h-11 w-full min-w-0 rounded-box border-2 border-outline bg-surface px-3 font-mono text-sm"
          />
        </label>
        <label className="grid min-w-0 gap-1 text-sm">
          <span className="font-semibold">{t('pcp.recipes.name')}</span>
          <input
            id={`${formId}-name`}
            type="text"
            value={name}
            onChange={(event) => setName(event.target.value)}
            className="min-h-11 w-full min-w-0 rounded-box border-2 border-outline bg-surface px-3 text-sm"
          />
        </label>
        <div className="grid min-w-0 grid-cols-2 gap-2">
          <label className="grid min-w-0 gap-1 text-sm">
            <span className="font-semibold">{t('pcp.recipes.rate')}</span>
            <input
              type="number"
              min={10}
              max={500}
              step={1}
              value={rate}
              onChange={(event) => setRate(event.target.value)}
              className="min-h-11 w-full min-w-0 rounded-box border-2 border-outline bg-surface px-3 font-mono text-sm"
            />
          </label>
          <label className="grid min-w-0 gap-1 text-sm">
            <span className="font-semibold">{t('pcp.recipes.setup')}</span>
            <input
              type="number"
              min={0}
              max={120}
              step={1}
              value={setup}
              onChange={(event) => setSetup(event.target.value)}
              className="min-h-11 w-full min-w-0 rounded-box border-2 border-outline bg-surface px-3 font-mono text-sm"
            />
          </label>
        </div>
        <BomInputs bom={bom} onChange={setBom} />
      </fieldset>
      {fieldError && (
        <p role="alert" className="text-sm font-semibold text-error-text">
          {t(`error.code.${fieldError}`)}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <button
          type="submit"
          className="btn btn-primary"
          aria-disabled={create.isPending || finished}
        >
          {create.isPending ? (
            <LoaderCircle aria-hidden className="size-4 motion-safe:animate-spin" />
          ) : (
            <Plus aria-hidden className="size-4" />
          )}
          {t('pcp.recipes.createSubmit')}
        </button>
        <button type="button" className="btn btn-secondary" onClick={onCancel}>
          <X aria-hidden className="size-4" />
          {t('pcp.recipes.cancel')}
        </button>
      </div>
    </form>
  )
}

function EditSkuForm(props: {
  gameId: string
  sku: Sku
  finished: boolean
  onDone: (sku: Sku) => Promise<void>
  onCancel: () => void
  onRetry: () => void
}) {
  const { gameId, sku, finished, onDone, onCancel, onRetry } = props
  const { t } = useTranslation()
  const [name, setName] = useState(sku.name)
  const [rate, setRate] = useState(String(sku.ideal_rate_ppm))
  const [setup, setSetup] = useState(String(sku.setup_minutes))
  const [bom, setBom] = useState<BomDraft>(() => draftFromSku(sku))

  const save = useMutation({
    mutationFn: () =>
      api.updateSku(gameId, sku.sku_id, {
        name: name.trim(),
        ideal_rate_ppm: Number(rate),
        setup_minutes: Number(setup),
        bom: buildBom(bom),
      }),
    onSuccess: async (updated) => {
      await onDone(updated)
    },
  })

  const fieldError =
    save.error instanceof ApiError && ['invalid_sku', 'invalid_bom'].includes(save.error.code)
      ? save.error.code
      : null
  const bannerError = save.error && !fieldError ? save.error : null

  return (
    <form
      noValidate
      className="grid gap-3"
      onSubmit={(event) => {
        event.preventDefault()
        if (save.isPending || finished) return
        save.reset()
        save.mutate()
      }}
    >
      <div className="flex items-center gap-2">
        <span className="id-tag">{sku.sku_id}</span>
        <span className="text-sm font-semibold">{t('pcp.recipes.editing')}</span>
      </div>
      {bannerError && (
        <ErrorBanner
          error={bannerError}
          onRetry={() => {
            save.reset()
            onRetry()
          }}
        />
      )}
      <div className="grid min-w-0 gap-2 sm:grid-cols-3">
        <label className="grid min-w-0 gap-1 text-sm">
          <span className="font-semibold">{t('pcp.recipes.name')}</span>
          <input
            type="text"
            value={name}
            onChange={(event) => setName(event.target.value)}
            className="min-h-11 w-full min-w-0 rounded-box border-2 border-outline bg-surface px-3 text-sm"
          />
        </label>
        <label className="grid min-w-0 gap-1 text-sm">
          <span className="font-semibold">{t('pcp.recipes.rate')}</span>
          <input
            type="number"
            min={10}
            max={500}
            step={1}
            value={rate}
            onChange={(event) => setRate(event.target.value)}
            className="min-h-11 w-full min-w-0 rounded-box border-2 border-outline bg-surface px-3 font-mono text-sm"
          />
        </label>
        <label className="grid min-w-0 gap-1 text-sm">
          <span className="font-semibold">{t('pcp.recipes.setup')}</span>
          <input
            type="number"
            min={0}
            max={120}
            step={1}
            value={setup}
            onChange={(event) => setSetup(event.target.value)}
            className="min-h-11 w-full min-w-0 rounded-box border-2 border-outline bg-surface px-3 font-mono text-sm"
          />
        </label>
      </div>
      <BomInputs bom={bom} onChange={setBom} />
      {fieldError && (
        <p role="alert" className="text-sm font-semibold text-error-text">
          {t(`error.code.${fieldError}`)}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <button type="submit" className="btn btn-primary" aria-disabled={save.isPending}>
          <Save aria-hidden className="size-4" />
          {t('pcp.recipes.save')}
        </button>
        <button type="button" className="btn btn-secondary" onClick={onCancel}>
          <X aria-hidden className="size-4" />
          {t('pcp.recipes.cancel')}
        </button>
      </div>
    </form>
  )
}

function BomInputs({ bom, onChange }: { bom: BomDraft; onChange: (next: BomDraft) => void }) {
  const { t } = useTranslation()
  return (
    <div className="grid min-w-0 grid-cols-2 gap-2">
      {BOM_MATERIALS.map((mat) => (
        <label key={mat} className="grid min-w-0 gap-1 text-xs">
          <span className="font-semibold">{t(`pcp.recipes.bomLabel.${mat}`)}</span>
          <input
            type="number"
            step="any"
            min={0}
            value={bom[mat]}
            onChange={(event) => onChange({ ...bom, [mat]: event.target.value })}
            className="min-h-11 w-full min-w-0 rounded-box border-2 border-outline bg-surface px-2 font-mono text-sm"
          />
        </label>
      ))}
    </div>
  )
}
