import { AxiosError, type InternalAxiosRequestConfig } from "axios"

export const axiosConfig = { headers: {} } as InternalAxiosRequestConfig

/** An AxiosError with a response, as the API client throws for a non-2xx status. */
export function httpError(status: number, data: unknown = {}) {
  return new AxiosError("x", undefined, axiosConfig, null, {
    status,
    statusText: "",
    headers: {},
    config: axiosConfig,
    data,
  })
}

/** An AxiosError with no response, as for an unreachable server. */
export function networkError() {
  return new AxiosError("Network Error", "ERR_NETWORK", axiosConfig)
}
