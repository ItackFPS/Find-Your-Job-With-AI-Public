import { useQuery } from '@tanstack/react-query'
import { getCollectionStatus } from '../api/client'

export const COLLECTION_STATUS_QUERY_KEY = ['collection-status'] as const

/** Whether collection is paused (owner decision D7): no source is contacted until it is checked and
 *  turned back on. Undefined while loading or when the status cannot be read. */
export function useCollectionFrozen(): boolean | undefined {
  const q = useQuery({ queryKey: COLLECTION_STATUS_QUERY_KEY, queryFn: getCollectionStatus, retry: false })
  return q.data?.frozen
}

/** Whether one collector (e.g. `hellowork`) is frozen: the backend refuses its scans with a 409 while
 *  its `allowed` entry is false (issue #279). Undefined while loading, when the status cannot be read,
 *  or when the collector is not listed. */
export function useCollectorFrozen(type: string): boolean | undefined {
  const q = useQuery({ queryKey: COLLECTION_STATUS_QUERY_KEY, queryFn: getCollectionStatus, retry: false })
  const entry = q.data?.collectors.find(c => c.type === type)
  return entry ? !entry.allowed : undefined
}
