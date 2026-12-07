import { QueryClient } from "@tanstack/react-query"

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 60_000,
      refetchOnWindowFocus: false,
      retry: (count, error) => !(error?.status >= 400 && error?.status < 500) && count < 2,
    },
    mutations: { retry: false },
  },
})
