import type { Game, Line, Station } from '../api/client'

export type BeltVisualState =
  | 'running'
  | 'paused'
  | 'stopped'
  | 'starved'
  | 'maintenance'
  | 'setup'
  | 'idle'

export interface LineVisualState {
  beltRunning: boolean
  beltState: BeltVisualState
  haltedStationId: string | null
}

const HALTING_LIVE = new Set(['stopped', 'starved', 'maintenance', 'setup', 'idle'])

/**
 * Pure deterministic visual-state precedence for one diorama conveyor line (criterion 8):
 * 1. game finished or shift not in progress -> belt stopped (idle)
 * 2. line.paused -> belt immediately paused (even before next tick)
 * 3. any station live_status in halted set -> belt stopped with that station's visual cue
 * 4. otherwise (live_status === 'running') -> belt running with cookies moving
 */
export function computeLineVisual(game: Game, line: Line): LineVisualState {
  if (game.status === 'finished' || !game.shift_in_progress) {
    return { beltRunning: false, beltState: 'idle', haltedStationId: null }
  }
  if (line.paused) {
    return { beltRunning: false, beltState: 'paused', haltedStationId: null }
  }
  const halted = line.stations.find(
    (s) => s.live_status !== null && HALTING_LIVE.has(s.live_status),
  )
  if (halted && halted.live_status && halted.live_status !== 'running') {
    return {
      beltRunning: false,
      beltState: halted.live_status,
      haltedStationId: halted.station_id,
    }
  }
  const anyRunning = line.stations.some((s) => s.live_status === 'running')
  if (anyRunning) {
    return { beltRunning: true, beltState: 'running', haltedStationId: null }
  }
  return { beltRunning: false, beltState: 'idle', haltedStationId: null }
}

export interface StationVisualCue {
  smoke: boolean
  lamp: 'stopped' | 'alert' | 'none'
  haltedKind: BeltVisualState | null
}

export function computeStationCue(game: Game, line: Line, station: Station): StationVisualCue {
  const activeTick = game.status !== 'finished' && game.shift_in_progress
  const liveStopped = activeTick && !line.paused && station.live_status === 'stopped'
  const statusStopped = station.status === 'stopped'
  const statusAlert = station.status === 'alert'

  const smoke = liveStopped || statusStopped
  const lamp: StationVisualCue['lamp'] =
    liveStopped || statusStopped ? 'stopped' : statusAlert ? 'alert' : 'none'

  let haltedKind: BeltVisualState | null = null
  if (activeTick && line.paused) {
    haltedKind = 'paused'
  } else if (activeTick && station.live_status && station.live_status !== 'running') {
    haltedKind = station.live_status
  }

  return { smoke, lamp, haltedKind }
}

export interface LineIncidentBubble {
  incidentId: string
  shiftId: string
  symptom: string
  stationId: string
  extraCount: number
}

/**
 * At most 1 incident bubble per line (most recent open incident involving a station on that line),
 * replicated on each affected line so mobile single-line tabs always show cross-line incidents
 * (criterion 9, 12).
 */
export function selectLineIncident(
  lineId: string,
  incidents: Game['open_incidents'],
): LineIncidentBubble | null {
  const prefix = `${lineId}-`
  const matching = incidents
    .map((inc) => ({
      inc,
      stationId: inc.station_ids.find((sid) => sid.startsWith(prefix)),
    }))
    .filter((entry): entry is { inc: Game['open_incidents'][number]; stationId: string } =>
      Boolean(entry.stationId),
    )

  if (matching.length === 0) return null
  const latest = matching[matching.length - 1]!
  return {
    incidentId: latest.inc.incident_id,
    shiftId: latest.inc.shift_id,
    symptom: latest.inc.symptom,
    stationId: latest.stationId,
    extraCount: matching.length - 1,
  }
}

const NOTE_KEYS = ['n0', 'n1', 'n2', 'n3', 'n4', 'n5'] as const
const SHIFT_INDEX = { T1: 0, T2: 1, T3: 2 } as const

/** Deterministic shift note key indexed strictly by (day, shift) — never reads level_id (crit 11). */
export function shiftNoteKey(day: number, shift: Game['shift']): (typeof NOTE_KEYS)[number] {
  const shiftOffset = shift ? SHIFT_INDEX[shift] : 0
  const idx = Math.abs((day - 1) * 3 + shiftOffset) % NOTE_KEYS.length
  return NOTE_KEYS[idx]!
}

/**
 * Determine which transition sound (if any) should fire between two Game snapshots (criterion 13).
 * Fires 'alert' on ok/idle -> alert, ok/idle -> stopped, AND alert -> stopped escalation.
 */
export function detectSoundTransition(prev: Game, next: Game): 'alert' | 'shift' | null {
  const prevStatus = new Map(
    prev.lines.flatMap((line) => line.stations).map((s) => [s.station_id, s.status]),
  )
  const enteredOrEscalated = next.lines
    .flatMap((line) => line.stations)
    .some((s) => {
      const before = prevStatus.get(s.station_id)
      if (s.status === 'stopped' && before !== 'stopped') return true
      if (s.status === 'alert' && before !== 'alert' && before !== 'stopped') return true
      return false
    })

  if (enteredOrEscalated) return 'alert'
  if (next.shifts_run > prev.shifts_run) return 'shift'
  return null
}
