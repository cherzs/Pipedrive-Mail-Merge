import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { useGmail } from "../hooks/useGmail";
import { usePipedrive } from "../hooks/usePipedrive";
import api, { applySessionFromAuthResponse, initializeAuthRefreshScheduler } from "../lib/api";
import { getSession, hasActiveSession } from "../lib/authStore";
import { startCheckout, type BillingStatusResponse } from "../lib/billing";

const PLAN_COPY: Record<string, string> = {
  lite: "20 emails/day",
  power: "500 emails/day",
  enterprise: "Unlimited emails/day"
};



export default function Settings() {
  const pipedrive = usePipedrive();
  const gmail = useGmail();
  const [searchParams] = useSearchParams();

  const [billingStatus, setBillingStatus] = useState<BillingStatusResponse | null>(null);
  const [upgradingPlan, setUpgradingPlan] = useState<"power" | "enterprise" | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);


  const session = getSession();

  const pipedriveUserId = useMemo(() => String(pipedrive.context?.user?.id || ""), [pipedrive.context?.user?.id]);
  const pipedriveCompanyId = useMemo(() => String(pipedrive.context?.company?.id || ""), [pipedrive.context?.company?.id]);

  const connectPipedrive = () => {
    window.location.href = import.meta.env.VITE_PIPEDRIVE_OAUTH_URL || `${api.defaults.baseURL}/auth/pipedrive/authorize`;
  };

  const [userProfile, setUserProfile] = useState<any>(null);

  const fetchProfileAndBilling = async () => {
    if (!hasActiveSession()) {
      setBillingStatus(null);
      setUserProfile(null);
      return;
    }
    try {
      const [billingRes, profileRes] = await Promise.all([
        api.get<BillingStatusResponse>("/billing/status"),
        api.get("/auth/me")
      ]);
      setBillingStatus(billingRes.data);
      setUserProfile(profileRes.data);
    } catch {
      setBillingStatus(null);
      setUserProfile(null);
    }
  };

  const upgradePlan = async (planId: "power" | "enterprise") => {
    setError(null);
    setUpgradingPlan(planId);
    try {
      await startCheckout(planId);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setUpgradingPlan(null);
    }
  };

  useEffect(() => {
    if (session) {
      initializeAuthRefreshScheduler();
      fetchProfileAndBilling().catch(() => undefined);
    }
  }, [session?.accessToken]);

  const usagePercentage =
    billingStatus && billingStatus.emails_limit > 0
      ? Math.min(Math.round((billingStatus.emails_used_today / billingStatus.emails_limit) * 100), 100)
      : 0;

  const reauthReason = searchParams.get("reason");

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Settings</h1>
        <p className="text-sm text-slate-600">Connect your Pipedrive user, Gmail OAuth, and billing plan.</p>
      </div>
      {reauthReason ? (
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-700">
          Session expired. Reconnect required to continue sending and importing recipients.
        </div>
      ) : null}



      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-soft">
        <h2 className="text-lg font-semibold text-slate-900">Pipedrive Session</h2>
        {userProfile && userProfile.pipedrive_name ? (
          <div className="mt-4 flex items-center gap-4 rounded-xl border border-slate-200 bg-slate-50 p-4">
            <div className="flex size-12 items-center justify-center rounded-full bg-brand-100 text-lg font-bold text-brand-700">
              {userProfile.pipedrive_name.charAt(0).toUpperCase()}
            </div>
            <div>
              <p className="font-semibold text-slate-900">{userProfile.pipedrive_name}</p>
              <p className="text-sm text-slate-600">{userProfile.pipedrive_email}</p>
            </div>
          </div>
        ) : (
          <p className="mt-1 text-sm text-slate-600">
            {userProfile
              ? `Connected as User ID: ${userProfile.pipedrive_user_id}. Please reconnect to fetch your profile.`
              : pipedrive.isInsidePipedrive
                ? "App is running inside Pipedrive context."
                : "Not connected to Pipedrive yet."}
          </p>
        )}
        <button
          className="mt-4 rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:bg-brand-700 hover:shadow-md active:scale-95"
          onClick={connectPipedrive}
        >
          {userProfile ? "Reconnect Pipedrive" : "Connect Pipedrive"}
        </button>
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-soft">
        <h2 className="text-lg font-semibold text-slate-900">Gmail OAuth</h2>
        <p className="mt-1 text-sm text-slate-600">Status: {gmail.loading ? "Checking..." : gmail.connected ? "Connected" : "Not Connected"}</p>
        <button
          className="mt-4 rounded-lg bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:bg-black hover:shadow-md active:scale-95 disabled:opacity-50 disabled:hover:translate-y-0"
          onClick={() => gmail.connect().catch((err) => setError((err as Error).message))}
          disabled={!hasActiveSession()}
        >
          Connect Gmail
        </button>
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-soft">
        <h2 className="text-lg font-semibold text-slate-900">Billing & Usage</h2>
        {billingStatus ? (
          <div className="mt-3 space-y-2 text-sm text-slate-700">
            <p>
              Current plan:{" "}
              <span className="rounded-full bg-slate-900 px-2 py-1 text-xs font-semibold uppercase tracking-wide text-white">
                {billingStatus.plan}
              </span>{" "}
              ({PLAN_COPY[billingStatus.plan] || "custom"})
            </p>
            <p>Billing status: <span className="font-semibold capitalize">{billingStatus.status}</span></p>
            <p>
              Renewal date:{" "}
              {billingStatus.renews_at ? new Date(billingStatus.renews_at).toLocaleString() : "Not scheduled"}
            </p>

            <div className="pt-2">
              <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Usage today</p>
              {billingStatus.emails_limit < 0 ? (
                <p className="text-sm text-slate-700">
                  {billingStatus.emails_used_today} sent today (unlimited plan)
                </p>
              ) : (
                <>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200">
                    <div className="h-full rounded-full bg-brand-600" style={{ width: `${usagePercentage}%` }} />
                  </div>
                  <p className="mt-1 text-sm text-slate-700">
                    {billingStatus.emails_used_today}/{billingStatus.emails_limit} emails ({usagePercentage}%)
                  </p>
                </>
              )}
            </div>

            <div className="flex gap-2 pt-3">
              <button
                type="button"
                className="rounded-lg bg-brand-600 px-3 py-2 text-xs font-semibold text-white shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:bg-brand-700 hover:shadow active:scale-95 disabled:opacity-60 disabled:hover:translate-y-0"
                onClick={() => upgradePlan("power").catch(() => undefined)}
                disabled={!hasActiveSession() || upgradingPlan !== null}
              >
                {upgradingPlan === "power" ? "Redirecting..." : "Upgrade to Power"}
              </button>
              <button
                type="button"
                className="rounded-lg bg-slate-900 px-3 py-2 text-xs font-semibold text-white shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:bg-black hover:shadow active:scale-95 disabled:opacity-60 disabled:hover:translate-y-0"
                onClick={() => upgradePlan("enterprise").catch(() => undefined)}
                disabled={!hasActiveSession() || upgradingPlan !== null}
              >
                {upgradingPlan === "enterprise" ? "Redirecting..." : "Upgrade to Enterprise"}
              </button>
            </div>
          </div>
        ) : (
          <p className="mt-2 text-sm text-slate-500">Connect session to load billing status.</p>
        )}
      </section>

      {status ? <p className="text-sm text-emerald-700">{status}</p> : null}
      {error || gmail.error ? <p className="text-sm text-rose-600">{error || gmail.error}</p> : null}
    </div>
  );
}
