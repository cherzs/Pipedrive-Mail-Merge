import { useCallback, useEffect, useState } from "react";

import type { Recipient } from "../lib/pipedrive";
import api from "../lib/api";
import { hasActiveSession } from "../lib/authStore";

export type Campaign = {
  id: string;
  name: string;
  status: "draft" | "sending" | "completed" | "failed" | "retrying";
  subject: string;
  body_html: string;
  body_text?: string | null;
  total_recipients: number;
  sent_count: number;
  open_count: number;
  click_count: number;
  failed_count: number;
  created_at: string;
};

export type CampaignPayload = {
  name: string;
  subject: string;
  body_html: string;
  body_text?: string;
  recipients: Recipient[];
};

export function useCampaign() {
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchCampaigns = useCallback(async () => {
    if (!hasActiveSession()) {
      setCampaigns([]);
      setLoading(false);
      setError(null);
      return;
    }

    setLoading(true);
    try {
      const response = await api.get<Campaign[]>("/campaigns");
      setCampaigns(response.data);
      setError(null);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }, []);

  const createCampaign = useCallback(
    async (payload: CampaignPayload) => {
      const response = await api.post<Campaign>("/campaigns", payload, {
        headers: {
          "Idempotency-Key": crypto.randomUUID()
        }
      });
      await fetchCampaigns();
      return response.data;
    },
    [fetchCampaigns]
  );

  const updateCampaign = useCallback(
    async (campaignId: string, payload: Partial<CampaignPayload>) => {
      const response = await api.put<Campaign>(`/campaigns/${campaignId}`, payload);
      await fetchCampaigns();
      return response.data;
    },
    [fetchCampaigns]
  );

  const startSend = useCallback(
    async (campaignId: string, deliverabilityProfile: "safe" | "balanced" | "fast" = "balanced") => {
      const response = await api.post<{ ok: boolean; queued: number; warnings?: string[] }>(
        `/campaigns/${campaignId}/send?deliverability_profile=${deliverabilityProfile}`,
        undefined,
        {
          headers: {
            "Idempotency-Key": crypto.randomUUID()
          }
        }
      );
      await fetchCampaigns();
      return response.data;
    },
    [fetchCampaigns]
  );

  const getAnalytics = useCallback(async (campaignId: string) => {
    const response = await api.get(`/campaigns/${campaignId}/analytics`);
    return response.data;
  }, []);

  const getCampaign = useCallback(async (campaignId: string) => {
    const response = await api.get(`/campaigns/${campaignId}`);
    return response.data;
  }, []);

  const deleteCampaign = useCallback(async (campaignId: string) => {
    const response = await api.delete(`/campaigns/${campaignId}`);
    await fetchCampaigns();
    return response.data;
  }, [fetchCampaigns]);

  useEffect(() => {
    fetchCampaigns().catch(() => undefined);
  }, [fetchCampaigns]);

  return {
    campaigns,
    loading,
    error,
    fetchCampaigns,
    createCampaign,
    updateCampaign,
    deleteCampaign,
    startSend,
    getAnalytics,
    getCampaign
  };
}
