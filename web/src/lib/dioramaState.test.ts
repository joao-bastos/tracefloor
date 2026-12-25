import { describe, expect, it } from 'vitest'
import type { Game, Line, Station } from '../api/client'
import {
  computeLineVisual,
  computeStationCue,
  detectSoundTransition,
  selectLineIncident,
  shiftNoteKey,
} from './dioramaState'

function makeStation(id: string, overrides: Partial<Station> = {}): Station {
  return {
    station_id: id,
    kind: id.endsWith('FORM') ? 'forming' : id.endsWith('FLOW') ? 'flowpack' : 'inspection',
    status: 'ok',
    live_status: 'running',
    downtime_min: 0,
    symptom: null,
    ...overrides,
  }
}

function makeLine(id: string, overrides: Partial<Line> = {}): Line {
  return {
    line_id: id,
    paused: false,
    oee: 0.88,
    availability: 0.95,
    performance: 0.96,
    quality: 0.96,
    scrap_rate: 0.01,
    produced: 5000,
    stars: 3,
    stations: [makeStation(`${id}-FORM`), makeStation(`${id}-FLOW`), makeStation(`${id}-INSP`)],
    ...overrides,
  }
}

function makeGame(overrides: Partial<Game> = {}): Game {
  return {
    game_id: 'aabbccddeeff',
    level_id: 'sandbox',
    mode: 'sandbox',
    seed: 42,
    status: 'running',
    shift_count: null,
    shifts_run: 0,
    day: 1,
    shift: 'T1',
    shift_minute: 15,
    clock_time: '06:15',
    shift_in_progress: true,
    auto_replenish: true,
    last_shift_id: 'D001-T1',
    plant_oee: 0.88,
    shift_stars: 3,
    lines: [makeLine('L1'), makeLine('L2')],
    skus: ['SKU-CHOC'],
    open_incidents: [],
    ...overrides,
  }
}

describe('dioramaState', () => {
  it('halts belt when shift is not in progress or game is finished (even with stale running live_status)', () => {
    const line = makeLine('L1')
    expect(computeLineVisual(makeGame({ shift_in_progress: false }), line).beltRunning).toBe(false)
    expect(computeLineVisual(makeGame({ status: 'finished' }), line).beltRunning).toBe(false)
  })

  it('halts belt immediately when line.paused is true even before next tick', () => {
    const line = makeLine('L1', { paused: true })
    const vis = computeLineVisual(makeGame(), line)
    expect(vis).toEqual({ beltRunning: false, beltState: 'paused', haltedStationId: null })
  })

  it('halts belt on live stopped/starved/setup/maintenance station and runs when live_status is running even with cumulative alert', () => {
    const stoppedLine = makeLine('L1', {
      stations: [
        makeStation('L1-FORM'),
        makeStation('L1-FLOW', { live_status: 'stopped', status: 'alert' }),
        makeStation('L1-INSP'),
      ],
    })
    expect(computeLineVisual(makeGame(), stoppedLine)).toEqual({
      beltRunning: false,
      beltState: 'stopped',
      haltedStationId: 'L1-FLOW',
    })

    const alertRunningLine = makeLine('L1', {
      stations: [
        makeStation('L1-FORM'),
        makeStation('L1-FLOW', { live_status: 'running', status: 'alert' }),
        makeStation('L1-INSP'),
      ],
    })
    expect(computeLineVisual(makeGame(), alertRunningLine).beltRunning).toBe(true)
    expect(computeStationCue(makeGame(), alertRunningLine, alertRunningLine.stations[1]!)).toEqual({
      smoke: false,
      lamp: 'alert',
      haltedKind: null,
    })
  })

  it('selects at most one latest incident per line and replicates cross-line incidents on both lines', () => {
    const incidents: Game['open_incidents'] = [
      { incident_id: 'INC-0001', shift_id: 'D001-T1', station_ids: ['L1-FORM'], symptom: 'feed_gap' },
      {
        incident_id: 'INC-0002',
        shift_id: 'D002-T1',
        station_ids: ['L1-FLOW', 'L2-FLOW'],
        symptom: 'jam_seal',
      },
    ]
    expect(selectLineIncident('L1', incidents)).toEqual({
      incidentId: 'INC-0002',
      shiftId: 'D002-T1',
      symptom: 'jam_seal',
      stationId: 'L1-FLOW',
      extraCount: 1,
    })
    expect(selectLineIncident('L2', incidents)).toEqual({
      incidentId: 'INC-0002',
      shiftId: 'D002-T1',
      symptom: 'jam_seal',
      stationId: 'L2-FLOW',
      extraCount: 0,
    })
  })

  it('picks shift note deterministically from (day, shift) only', () => {
    expect(shiftNoteKey(1, 'T1')).toBe('n0')
    expect(shiftNoteKey(1, 'T2')).toBe('n1')
    expect(shiftNoteKey(2, 'T1')).toBe('n3')
    expect(shiftNoteKey(3, 'T1')).toBe('n0')
  })

  it('triggers alert sound on ok -> alert AND alert -> stopped, without repeating on steady stopped', () => {
    const okGame = makeGame()
    const alertGame = makeGame({
      lines: [
        makeLine('L1', {
          stations: [
            makeStation('L1-FORM'),
            makeStation('L1-FLOW', { status: 'alert' }),
            makeStation('L1-INSP'),
          ],
        }),
        makeLine('L2'),
      ],
    })
    const stoppedGame = makeGame({
      lines: [
        makeLine('L1', {
          stations: [
            makeStation('L1-FORM'),
            makeStation('L1-FLOW', { status: 'stopped' }),
            makeStation('L1-INSP'),
          ],
        }),
        makeLine('L2'),
      ],
    })
    expect(detectSoundTransition(okGame, alertGame)).toBe('alert')
    expect(detectSoundTransition(alertGame, stoppedGame)).toBe('alert')
    expect(detectSoundTransition(stoppedGame, stoppedGame)).toBeNull()
    expect(detectSoundTransition(okGame, makeGame({ shifts_run: 1 }))).toBe('shift')
  })
})
