import createClient from 'openapi-fetch'
import type { components, paths } from './schema'

export type Game = components['schemas']['GameOut']
export type Line = components['schemas']['LineOut']
export type Station = components['schemas']['StationOut']
export type Level = components['schemas']['LevelOut']
export type Order = components['schemas']['OrderOut']
export type OrderCreate = components['schemas']['OrderCreate']
export type Lot = components['schemas']['LotOut']
export type Sku = components['schemas']['SkuOut']
export type SkuCreate = components['schemas']['SkuCreate']
export type SkuUpdate = components['schemas']['SkuUpdate']
export type BomItem = components['schemas']['BomItem']
export type DowntimeEvent = components['schemas']['DowntimeEventOut']
export type ActiveLot = components['schemas']['ActiveLotOut']
export type StationHistoryRow = components['schemas']['StationHistoryRowOut']
export type StationDetail = components['schemas']['StationDetailOut']
export type LotConsumption = components['schemas']['LotConsumptionOut']
export type LotTrace = components['schemas']['LotTraceOut']

export class ApiError extends Error {
  readonly code: string

  constructor(code: string) {
    super(code)
    this.code = code
  }
}

const client = createClient<paths>({ baseUrl: globalThis.location?.origin })

/** The code the API sent, or backend_unavailable when what came back is not from the API. */
export function errorCode(body: unknown): string {
  const code = (body as { error?: { code?: unknown } } | null | undefined)?.error?.code
  return typeof code === 'string' ? code : 'backend_unavailable'
}

async function unwrap<T>(request: Promise<{ data?: T; error?: unknown }>): Promise<T> {
  let result
  try {
    result = await request
  } catch {
    throw new ApiError('backend_unavailable')
  }
  if (result.data === undefined) throw new ApiError(errorCode(result.error))
  return result.data
}

const game = (gameId: string) => ({ params: { path: { game_id: gameId } } })

export const api = {
  levels: () => unwrap(client.GET('/api/levels')),
  createGame: (levelId: string, seed?: number) =>
    unwrap(
      client.POST('/api/games', {
        body: seed === undefined ? { level_id: levelId } : { level_id: levelId, seed },
      }),
    ),
  game: (gameId: string) => unwrap(client.GET('/api/games/{game_id}', game(gameId))),
  advanceTicks: (gameId: string, steps = 1) =>
    unwrap(client.POST('/api/games/{game_id}/ticks', { ...game(gameId), body: { steps } })),
  runShift: (gameId: string) =>
    unwrap(client.POST('/api/games/{game_id}/shifts', game(gameId))),
  orders: (gameId: string) => unwrap(client.GET('/api/games/{game_id}/orders', game(gameId))),
  planOrder: (gameId: string, order: OrderCreate) =>
    unwrap(client.POST('/api/games/{game_id}/orders', { ...game(gameId), body: order })),
  cancelOrder: (gameId: string, orderId: string) =>
    unwrap(
      client.POST('/api/games/{game_id}/orders/{order_id}/cancel', {
        params: { path: { game_id: gameId, order_id: orderId } },
      }),
    ),
  reorderOrders: (gameId: string, lineId: string, orderIds: string[]) =>
    unwrap(
      client.PUT('/api/games/{game_id}/lines/{line_id}/orders/reorder', {
        params: { path: { game_id: gameId, line_id: lineId } },
        body: { order_ids: orderIds },
      }),
    ),
  lots: (gameId: string) => unwrap(client.GET('/api/games/{game_id}/lots', game(gameId))),
  receiveLot: (gameId: string, material: string, quantity?: number) =>
    unwrap(
      client.POST('/api/games/{game_id}/lots', {
        ...game(gameId),
        body: quantity === undefined ? { material } : { material, quantity },
      }),
    ),
  segregateLot: (gameId: string, lotId: string) =>
    unwrap(
      client.POST('/api/games/{game_id}/lots/{lot_id}/segregate', {
        params: { path: { game_id: gameId, lot_id: lotId } },
      }),
    ),
  allocateLineLot: (gameId: string, lineId: string, material: string, lotId: string | null) =>
    unwrap(
      client.PUT('/api/games/{game_id}/lines/{line_id}/lots/{material}', {
        params: { path: { game_id: gameId, line_id: lineId, material } },
        body: { lot_id: lotId },
      }),
    ),
  updateSettings: (gameId: string, autoReplenish: boolean) =>
    unwrap(
      client.PATCH('/api/games/{game_id}/settings', {
        ...game(gameId),
        body: { auto_replenish: autoReplenish },
      }),
    ),
  setLinePaused: (gameId: string, lineId: string, paused: boolean) =>
    unwrap(
      client.PATCH('/api/games/{game_id}/lines/{line_id}', {
        params: { path: { game_id: gameId, line_id: lineId } },
        body: { paused },
      }),
    ),
  scheduleMaintenance: (gameId: string, stationId: string, durationMinutes: number) =>
    unwrap(
      client.POST('/api/games/{game_id}/stations/{station_id}/maintenance', {
        params: { path: { game_id: gameId, station_id: stationId } },
        body: { duration_minutes: durationMinutes },
      }),
    ),
  classifyDowntime: (
    gameId: string,
    eventId: string,
    operatorReason: string,
    operatorNote?: string | null,
  ) =>
    unwrap(
      client.PATCH('/api/games/{game_id}/downtime/{event_id}', {
        params: { path: { game_id: gameId, event_id: eventId } },
        body: { operator_reason: operatorReason, operator_note: operatorNote ?? null },
      }),
    ),
  stationDetail: (gameId: string, stationId: string) =>
    unwrap(
      client.GET('/api/games/{game_id}/stations/{station_id}', {
        params: { path: { game_id: gameId, station_id: stationId } },
      }),
    ),
  lotTrace: (gameId: string, lotId: string) =>
    unwrap(
      client.GET('/api/games/{game_id}/lots/{lot_id}/trace', {
        params: { path: { game_id: gameId, lot_id: lotId } },
      }),
    ),
  skus: (gameId: string) => unwrap(client.GET('/api/games/{game_id}/skus', game(gameId))),
  createSku: (gameId: string, body: SkuCreate) =>
    unwrap(client.POST('/api/games/{game_id}/skus', { ...game(gameId), body })),
  updateSku: (gameId: string, skuId: string, body: SkuUpdate) =>
    unwrap(
      client.PATCH('/api/games/{game_id}/skus/{sku_id}', {
        params: { path: { game_id: gameId, sku_id: skuId } },
        body,
      }),
    ),
}
