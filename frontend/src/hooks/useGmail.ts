import { useCallback, useEffect, useState } from "react";

import api from "../lib/api";
import { hasActiveSession } from "../lib/authStore";

type GmailStatus = {
  loading: boolean;
  connected: boolean;
  email?: string | null;
};

export function useGmail() {
  const [status, setStatus] = useState<GmailStatus>({
    loading: true,
    connected: false,
    email: null
  });
  const [error, setError] = useState<string | null>(null);

  const refreshStatus = useCallback(async () => {
    if (!hasActiveSession()) {
      setStatus({ loading: false, connected: false, email: null });
      setError(null);
      return;
    }

    try {
      const response = await api.get("/auth/me");
      const body = response.data;
      setStatus({
        loading: false,
        connected: Boolean(body.gmail_connected),
        email: body.gmail_email || null
      });
      setError(null);
    } catch (err) {
      setStatus((prev) => ({ ...prev, loading: false }));
      setError((err as Error).message);
    }
  }, []);

  const connect = useCallback(async () => {
    if (!hasActiveSession()) {
      throw new Error("Connect PipeMerge session first.");
    }

    const response = await api.get<{ auth_url: string }>("/auth/google/start");
    const popup = window.open(response.data.auth_url, "pipemerge-google-oauth", "width=520,height=680");

    if (!popup) {
      throw new Error("Popup blocked. Please allow popups and try again.");
    }
  }, []);

  useEffect(() => {
    refreshStatus().catch(() => undefined);

    const onMessage = (event: MessageEvent) => {
      if (event.data?.type === "PIPEMERGE_GMAIL_CONNECTED") {
        refreshStatus().catch(() => undefined);
      }
    };

    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  }, [refreshStatus]);

  return {
    ...status,
    error,
    refreshStatus,
    connect
  };
}
