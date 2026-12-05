import { describe, it, expect } from 'vitest'
import { render, screen } from '@testing-library/react'
import { StatusBadge } from '../StatusBadge'

describe('StatusBadge', () => {
  it.each([['completed', 'Terminé'], ['failed', 'Échec'], ['running', 'En cours']])('renders the %s status used by the backend', (status, label) => {
    render(<StatusBadge status={status} />)
    expect(screen.getByText(label)).toBeInTheDocument()
  })

  it.each([['pausing', 'Mise en pause'], ['paused', 'En pause'], ['interrupted', 'Interrompu']])('gives the %s scanner state its own color', (status, label) => {
    render(<StatusBadge status={status} />)
    expect(screen.getByText(label).style.color).not.toBe('var(--color-muted)')
  })

  it('falls back gracefully for an unrecognized status rather than crashing', () => {
    render(<StatusBadge status="something_else" />)
    expect(screen.getByText('something_else')).toBeInTheDocument()
  })
})
