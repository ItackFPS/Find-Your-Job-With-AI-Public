import type { QueryClient } from '@tanstack/react-query'

/** After an offer changed: the list beside it, and every number that counts the list's offers. */
export function refreshList(queryClient: QueryClient) {
  for (const key of ['jobs', 'jobs-count', 'job-countries', 'jobs-list-status']) {
    void queryClient.invalidateQueries({ queryKey: [key] })
  }
}
