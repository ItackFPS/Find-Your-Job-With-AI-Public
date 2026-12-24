import { useEffect, useRef } from 'react'

export interface ReviewKeys {
  onMove?: (delta: 1 | -1) => void   // j or ArrowDown, k or ArrowUp
  onOriginal?: () => void            // o
  onApply?: () => void               // a
}

const TYPING = 'input, select, textarea, [contenteditable="true"]'

/** The keys for reviewing offers. Ignored while typing, with a modifier, and when a key is held. */
export function useReviewKeys(handlers: ReviewKeys) {
  const latest = useRef(handlers)
  useEffect(() => { latest.current = handlers })
  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if (e.defaultPrevented || e.repeat || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey) return
      if (e.target instanceof Element && e.target.closest(TYPING)) return
      const { onMove, onOriginal, onApply } = latest.current
      const key = e.key.toLowerCase()
      const action = key === 'j' || key === 'arrowdown' ? onMove && (() => onMove(1))
        : key === 'k' || key === 'arrowup' ? onMove && (() => onMove(-1))
          : key === 'o' ? onOriginal
            : key === 'a' ? onApply : undefined
      if (!action) return
      e.preventDefault()   // the arrows would scroll the page as well
      action()
    }
    document.addEventListener('keydown', onKeyDown)
    return () => document.removeEventListener('keydown', onKeyDown)
  }, [])
}
