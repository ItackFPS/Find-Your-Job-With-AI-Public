// Issue #345 F4: durations read like "2 h 19 min", "10 min" or "45 s", never "8340.0s".
import { describe, it, expect } from 'vitest'
import { formatDuration } from '../formatDuration'

describe('formatDuration', () => {
  it('shows seconds under a minute', () => {
    expect(formatDuration(45)).toBe('45 s')
    expect(formatDuration(0.4)).toBe('1 s')
  })

  it('shows whole minutes under an hour', () => {
    expect(formatDuration(600)).toBe('10 min')
    expect(formatDuration(312)).toBe('5 min')
    expect(formatDuration(59.7)).toBe('1 min')
  })

  it('shows hours and minutes from an hour', () => {
    expect(formatDuration(8340)).toBe('2 h 19 min')
    expect(formatDuration(7200)).toBe('2 h')
    expect(formatDuration(3599.8)).toBe('1 h')
  })

  it('shows a dash for a missing or non-positive duration', () => {
    expect(formatDuration(0)).toBe('–')
    expect(formatDuration(-3)).toBe('–')
    expect(formatDuration(null)).toBe('–')
    expect(formatDuration(undefined)).toBe('–')
  })
})
