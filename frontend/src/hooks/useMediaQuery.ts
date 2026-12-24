import { useCallback, useSyncExternalStore } from 'react'

const list = (query: string) => (typeof window.matchMedia === 'function' ? window.matchMedia(query) : null)

/** Whether a CSS media query matches now, following changes. False where `matchMedia` is missing. */
export function useMediaQuery(query: string): boolean {
  const subscribe = useCallback((onChange: () => void) => {
    const media = list(query)
    media?.addEventListener('change', onChange)
    return () => media?.removeEventListener('change', onChange)
  }, [query])
  return useSyncExternalStore(subscribe, () => list(query)?.matches ?? false)
}
