import { useState } from "react";
import { Link } from "react-router-dom";

import SendProgress from "../components/SendProgress";
import { useCampaign } from "../hooks/useCampaign";
import { formatDate } from "../lib/utils";

const STATUS_STYLE: Record<string, string> = {
  draft: "bg-slate-100 text-slate-700",
  sending: "bg-brand-100 text-brand-700",
  completed: "bg-emerald-100 text-emerald-700",
  failed: "bg-rose-100 text-rose-700"
};

export default function Dashboard() {
  const { campaigns, loading, error, fetchCampaigns, deleteCampaign } = useCampaign();
  const [campaignToDelete, setCampaignToDelete] = useState<string | null>(null);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Campaign Dashboard</h1>
          <p className="text-sm text-slate-600">Monitor send status and performance for every campaign.</p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={() => fetchCampaigns().catch(() => undefined)}
            className="rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:bg-slate-50 hover:shadow active:scale-95"
          >
            Refresh
          </button>
          <Link
            to="/compose"
            className="rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:bg-brand-700 hover:shadow-md active:scale-95"
          >
            New Campaign
          </Link>
        </div>
      </div>

      {loading ? <p className="text-sm text-slate-500">Loading campaigns...</p> : null}
      {error ? <p className="text-sm text-rose-600">{error}</p> : null}

      <div className="grid gap-4">
        {campaigns.map((campaign) => (
          <article key={campaign.id} className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5 shadow-soft">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-lg font-semibold text-slate-900">{campaign.name}</h2>
                <p className="text-xs text-slate-500">Created: {formatDate(campaign.created_at)}</p>
              </div>
              <span className={`rounded-full px-2 py-1 text-xs font-semibold ${STATUS_STYLE[campaign.status] || STATUS_STYLE.draft}`}>
                {campaign.status}
              </span>
            </div>

            <SendProgress total={campaign.total_recipients} sent={campaign.sent_count} failed={campaign.failed_count} />

            <div className="grid grid-cols-2 gap-3 text-sm text-slate-700 sm:grid-cols-4">
              <div className="rounded-lg bg-slate-50 p-3">Opened: {campaign.open_count}</div>
              <div className="rounded-lg bg-slate-50 p-3">Clicked: {campaign.click_count}</div>
              <div className="rounded-lg bg-slate-50 p-3">Sent: {campaign.sent_count}</div>
              <div className="rounded-lg bg-slate-50 p-3">Failed: {campaign.failed_count}</div>
            </div>

            <div className="flex gap-2">
              <Link
                to={`/analytics?campaignId=${campaign.id}`}
                className="rounded-lg border border-slate-300 px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                View Analytics
              </Link>

              {campaign.status === "draft" && (
                <Link
                  to={`/compose?draftId=${campaign.id}`}
                  className="rounded-lg border border-brand-300 bg-brand-50 px-3 py-2 text-xs font-semibold text-brand-700 hover:bg-brand-100"
                >
                  Resume Draft
                </Link>
              )}

              <button
                onClick={() => setCampaignToDelete(campaign.id)}
                className="ml-auto rounded-lg px-3 py-2 text-xs font-semibold text-rose-600 transition-colors hover:bg-rose-50 hover:text-rose-700"
              >
                Delete
              </button>
            </div>
          </article>
        ))}

        {!loading && campaigns.length === 0 ? (
          <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-slate-300 bg-slate-50/50 py-16 text-center">
            <div className="mb-4 flex size-16 items-center justify-center rounded-full bg-brand-100 text-brand-600">
              <svg className="size-8" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M3 8l7.89 5.26a2 2 0 002.22 0L21 8M5 19h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
              </svg>
            </div>
            <h3 className="mb-1 text-lg font-semibold text-slate-900">No campaigns yet</h3>
            <p className="mb-6 max-w-sm text-sm text-slate-500">
              Get started by importing contacts from Pipedrive and composing your first personalized email campaign.
            </p>
            <Link
              to="/compose"
              className="rounded-lg bg-brand-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:bg-brand-700 hover:shadow-md active:scale-95"
            >
              Create First Campaign
            </Link>
          </div>
        ) : null}
      </div>

      {campaignToDelete && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 sm:p-0">
          <div className="fixed inset-0 bg-slate-900/40 backdrop-blur-sm transition-opacity" onClick={() => setCampaignToDelete(null)} />
          <div className="relative w-full max-w-md scale-100 overflow-hidden rounded-2xl bg-white p-6 text-left align-middle shadow-xl transition-all">
            <div className="flex items-center justify-center mb-4 size-12 rounded-full bg-rose-100 text-rose-600">
              <svg className="size-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
              </svg>
            </div>
            <h3 className="text-lg font-bold text-slate-900">Delete Campaign</h3>
            <p className="mt-2 text-sm text-slate-500">
              Are you sure you want to delete this campaign? All of its data, including pending emails and analytics, will be permanently removed. This action cannot be undone.
            </p>
            <div className="mt-6 flex justify-end gap-3">
              <button
                type="button"
                onClick={() => setCampaignToDelete(null)}
                className="rounded-lg px-4 py-2 text-sm font-semibold text-slate-700 transition-colors hover:bg-slate-100"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => {
                  deleteCampaign(campaignToDelete).catch(() => undefined);
                  setCampaignToDelete(null);
                }}
                className="rounded-lg bg-rose-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition-all hover:-translate-y-0.5 hover:bg-rose-700 hover:shadow-md active:scale-95"
              >
                Yes, delete campaign
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
