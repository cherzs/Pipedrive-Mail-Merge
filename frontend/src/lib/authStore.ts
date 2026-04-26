export type SessionTokens = {
  accessToken: string;
  refreshToken: string;
  accessExpiresAt: string;
  refreshExpiresAt?: string;
};

type SessionState = {
  tokens: SessionTokens | null;
};

type SessionListener = (state: SessionState) => void;

const SESSION_STORAGE_KEY = "pipemerge.session.tokens";
const SESSION_MAX_AGE_MS = 60 * 60 * 1000; // keep frontend session for 1 hour

const state: SessionState = {
  tokens: null
};

const listeners = new Set<SessionListener>();

function notify(): void {
  listeners.forEach((listener) => listener(state));
}

function persist(tokens: SessionTokens | null): void {
  if (typeof window === "undefined") {
    return;
  }
  if (!tokens) {
    window.localStorage.removeItem(SESSION_STORAGE_KEY);
    return;
  }
  window.localStorage.setItem(
    SESSION_STORAGE_KEY,
    JSON.stringify({
      tokens,
      savedAt: Date.now()
    })
  );
}

function hydrate(): void {
  if (typeof window === "undefined") {
    return;
  }
  const raw = window.localStorage.getItem(SESSION_STORAGE_KEY);
  if (!raw) {
    return;
  }
  try {
    const parsed = JSON.parse(raw) as { tokens?: SessionTokens; savedAt?: number };
    if (!parsed.tokens || !parsed.savedAt || Date.now() - parsed.savedAt > SESSION_MAX_AGE_MS) {
      window.localStorage.removeItem(SESSION_STORAGE_KEY);
      return;
    }
    state.tokens = parsed.tokens;
  } catch {
    window.localStorage.removeItem(SESSION_STORAGE_KEY);
  }
}

function ensureFresh(): void {
  if (typeof window === "undefined") {
    return;
  }
  const raw = window.localStorage.getItem(SESSION_STORAGE_KEY);
  if (!raw) {
    state.tokens = null;
    return;
  }
  try {
    const parsed = JSON.parse(raw) as { tokens?: SessionTokens; savedAt?: number };
    if (!parsed.tokens || !parsed.savedAt || Date.now() - parsed.savedAt > SESSION_MAX_AGE_MS) {
      state.tokens = null;
      window.localStorage.removeItem(SESSION_STORAGE_KEY);
      return;
    }
    state.tokens = parsed.tokens;
  } catch {
    state.tokens = null;
    window.localStorage.removeItem(SESSION_STORAGE_KEY);
  }
}

hydrate();

export function subscribeSession(listener: SessionListener): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function setSession(tokens: SessionTokens): void {
  state.tokens = tokens;
  persist(tokens);
  notify();
}

export function clearSession(): void {
  state.tokens = null;
  persist(null);
  notify();
}

export function getSession(): SessionTokens | null {
  ensureFresh();
  return state.tokens;
}

export function getAccessToken(): string | null {
  ensureFresh();
  return state.tokens?.accessToken || null;
}

export function getRefreshToken(): string | null {
  ensureFresh();
  return state.tokens?.refreshToken || null;
}

export function getAccessExpiryDate(): Date | null {
  ensureFresh();
  if (!state.tokens?.accessExpiresAt) {
    return null;
  }

  const parsed = new Date(state.tokens.accessExpiresAt);
  if (Number.isNaN(parsed.getTime())) {
    return null;
  }

  return parsed;
}

export function hasActiveSession(): boolean {
  ensureFresh();
  return Boolean(state.tokens?.accessToken && state.tokens?.refreshToken);
}
