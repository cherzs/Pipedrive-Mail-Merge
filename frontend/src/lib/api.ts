import axios, { AxiosError, type InternalAxiosRequestConfig } from "axios";

import { clearSession, getAccessExpiryDate, getAccessToken, getRefreshToken, setSession, type SessionTokens } from "./authStore";
import { getApiBaseUrl } from "./utils";

type RefreshResponse = {
  access_token: string;
  refresh_token: string;
  access_expires_at: string;
  refresh_expires_at?: string;
};

const api = axios.create({
  baseURL: getApiBaseUrl()
});

const refreshClient = axios.create({
  baseURL: getApiBaseUrl()
});

let refreshTimer: number | null = null;
let refreshingPromise: Promise<void> | null = null;

function extractApiErrorMessage(error: AxiosError): string {
  const detail = (error.response?.data as { detail?: string } | undefined)?.detail;
  if (typeof detail === "string" && detail.trim()) {
    return detail;
  }
  if (error.code === "ERR_NETWORK") {
    return "Network error. Check backend connection and CORS settings.";
  }
  return error.message || "Unexpected API error";
}

function redirectToPipedriveOAuth(): void {
  const oauthUrl = import.meta.env.VITE_PIPEDRIVE_OAUTH_URL || "/settings?reauth=1&reason=session_expired";
  window.location.href = oauthUrl;
}

function clearRefreshTimer(): void {
  if (refreshTimer !== null) {
    window.clearTimeout(refreshTimer);
    refreshTimer = null;
  }
}

function scheduleRefresh(): void {
  clearRefreshTimer();

  const expiry = getAccessExpiryDate();
  if (!expiry) {
    return;
  }

  const refreshAtMs = expiry.getTime() - Date.now() - 60_000;
  const delayMs = Math.max(refreshAtMs, 0);

  refreshTimer = window.setTimeout(() => {
    refreshAccessToken().catch(() => {
      clearSession();
      redirectToPipedriveOAuth();
    });
  }, delayMs);
}

export function applySessionFromAuthResponse(payload: {
  access_token?: string;
  refresh_token?: string;
  access_expires_at?: string;
  refresh_expires_at?: string;
}): void {
  if (!payload.access_token || !payload.refresh_token || !payload.access_expires_at) {
    return;
  }

  const nextTokens: SessionTokens = {
    accessToken: payload.access_token,
    refreshToken: payload.refresh_token,
    accessExpiresAt: payload.access_expires_at,
    refreshExpiresAt: payload.refresh_expires_at
  };
  setSession(nextTokens);
  scheduleRefresh();
}

export async function refreshAccessToken(): Promise<void> {
  if (refreshingPromise) {
    return refreshingPromise;
  }

  const refreshToken = getRefreshToken();
  if (!refreshToken) {
    throw new Error("Missing refresh token");
  }

  refreshingPromise = (async () => {
    const response = await refreshClient.post<RefreshResponse>("/auth/refresh", {
      refresh_token: refreshToken
    });

    applySessionFromAuthResponse(response.data);
  })().finally(() => {
    refreshingPromise = null;
  });

  return refreshingPromise;
}

api.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const accessToken = getAccessToken();
  if (accessToken) {
    config.headers = config.headers || {};
    config.headers.Authorization = `Bearer ${accessToken}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const status = error.response?.status;
    const original = error.config as (InternalAxiosRequestConfig & { _retry?: boolean }) | undefined;

    if (status === 401 && original && !original._retry) {
      original._retry = true;
      try {
        await refreshAccessToken();
        const newAccessToken = getAccessToken();
        if (newAccessToken) {
          original.headers = original.headers || {};
          original.headers.Authorization = `Bearer ${newAccessToken}`;
        }
        return api(original);
      } catch {
        clearSession();
        redirectToPipedriveOAuth();
      }
    }
    if (error.response?.status === 402) {
      return Promise.reject(new Error("Quota limit reached. Upgrade plan or wait for quota reset."));
    }
    if (error.response?.status === 400 || error.response?.status === 422 || error.response?.status === 500) {
      return Promise.reject(new Error(extractApiErrorMessage(error)));
    }
    return Promise.reject(error);
  }
);

export function initializeAuthRefreshScheduler(): void {
  scheduleRefresh();
}

export default api;
