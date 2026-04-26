import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";

import TrackingBadge from "../components/TrackingBadge";
import { useCampaign } from "../hooks/useCampaign";
import { classNames, formatDate } from "../lib/utils";

function CustomSelect({
  value,
  options,
  onChange,
  disabled
}: {
  value: string;
  options: { id: string; name: string }[];
  onChange: (val: string) => void;
  disabled?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const selectedOption = options.find((opt) => opt.id === value);

  return (
    <div className="relative w-full">
      <button
        type="button"
        disabled={disabled}
        onClick={() => setOpen((p) => !p)}
        className={classNames(
          "flex w-full items-center justify-between rounded-lg border border-slate-300 bg-white px-3 py-2 text-left text-sm shadow-sm transition-all duration-200",
          disabled ? "cursor-not-allowed opacity-50" : "hover:bg-slate-50 focus:border-brand-500 focus:outline-none focus:ring-1 focus:ring-brand-500"
        )}
      >
        <span className="block truncate text-slate-700">{selectedOption ? selectedOption.name : "Select a campaign"}</span>
        <svg
          className={classNames("size-4 text-slate-400 transition-transform duration-200", open ? "rotate-180" : "")}
          fill="none"
          stroke="currentColor"
          viewBox="0 0 24 24"
        >
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
        </svg>
      </button>

      {open && (
        <>
          <div className="fixed inset-0 z-10" onClick={() => setOpen(false)} />
          <div className="absolute z-20 mt-1 max-h-60 w-full overflow-auto rounded-lg border border-slate-200 bg-white py-1 shadow-lg focus:outline-none">
            {options.map((opt) => (
              <button
                key={opt.id}
                type="button"
                className={classNames(
                  "flex w-full cursor-pointer select-none items-center px-4 py-2 text-sm text-slate-700 transition-colors duration-150 hover:bg-brand-50 hover:text-brand-900",
                  opt.id === value ? "bg-brand-50 font-medium text-brand-900" : ""
                )}
                onClick={() => {
                  onChange(opt.id);
                  setOpen(false);
                }}
              >
                <span className="block truncate">{opt.name}</span>
                {opt.id === value && (
                  <span className="ml-auto text-brand-600">
                    <svg className="size-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                    </svg>
                  </span>
                )}
              </button>
            ))}
          </div>
        </>
      )}
    </div>
  );
}

type AnalyticsResponse = {
  campaign: {
    id: string;
    name: string;
  };
  summary: {
    total: number;
    sent: number;
    failed: number;
    opened: number;
    clicked: number;
    replied: number;
    click_through_rate: number;
    reply_rate: number;
    engagement_rate: number;
  };
  recent: Array<{
    id: string;
    recipient_email: string;
    recipient_name?: string;
    status: string;
    sent_at?: string | null;
    opened_at?: string | null;
    clicked_at?: string | null;
    error_message?: string | null;
  }>;
};

export default function Analytics() {
  const { campaigns, getAnalytics, loading } = useCampaign();
  const [searchParams, setSearchParams] = useSearchParams();

  const [analytics, setAnalytics] = useState<AnalyticsResponse | null>(null);
  const [fetching, setFetching] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const selectedCampaignId = useMemo(() => {
    return searchParams.get("campaignId") || campaigns[0]?.id || "";
  }, [campaigns, searchParams]);

  useEffect(() => {
    if (!selectedCampaignId) {
      return;
    }

    setFetching(true);
    getAnalytics(selectedCampaignId)
      .then((data) => {
        setAnalytics(data);
        setError(null);
      })
      .catch((err) => setError((err as Error).message))
      .finally(() => setFetching(false));
  }, [getAnalytics, selectedCampaignId]);

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Campaign Analytics</h1>
        <p className="text-sm text-slate-600">Track open and click engagement per recipient.</p>
      </div>

      {campaigns.length > 0 ? (
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-soft">
          <label className="space-y-2 text-sm text-slate-700">
            <span className="font-medium">Select Campaign</span>
            <CustomSelect
              value={selectedCampaignId}
              options={campaigns}
              onChange={(val) => setSearchParams({ campaignId: val })}
              disabled={loading}
            />
          </label>
        </section>
      ) : (
        <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-slate-300 bg-slate-50/50 py-16 text-center">
          <div className="mb-4 flex size-16 items-center justify-center rounded-full bg-slate-100 text-slate-400">
            <svg className="size-8" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
            </svg>
          </div>
          <h3 className="mb-1 text-lg font-semibold text-slate-900">No data available</h3>
          <p className="max-w-sm text-sm text-slate-500">
            Send a campaign first to see open and click tracking analytics.
          </p>
        </div>
      )}

      {fetching ? <p className="text-sm text-slate-500">Loading analytics...</p> : null}
      {error ? <p className="text-sm text-rose-600">{error}</p> : null}

      {analytics ? (
        <>
          <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="flex flex-col justify-center rounded-2xl border border-slate-200 bg-white p-5 shadow-soft">
              <span className="text-sm font-medium text-slate-500">Sent Emails</span>
              <span className="mt-1 text-2xl font-bold text-slate-900">
                {analytics.summary.sent} <span className="text-sm font-normal text-slate-500">/ {analytics.summary.total}</span>
              </span>
            </div>
            <div className="flex flex-col justify-center rounded-2xl border border-slate-200 bg-white p-5 shadow-soft">
              <span className="text-sm font-medium text-slate-500">Opened</span>
              <span className="mt-1 text-2xl font-bold text-slate-900">
                {analytics.summary.opened} <span className="text-sm font-normal text-slate-500">({analytics.summary.engagement_rate}%)</span>
              </span>
            </div>
            <div className="flex flex-col justify-center rounded-2xl border border-slate-200 bg-white p-5 shadow-soft">
              <span className="text-sm font-medium text-slate-500">Clicked</span>
              <span className="mt-1 text-2xl font-bold text-slate-900">
                {analytics.summary.clicked} <span className="text-sm font-normal text-slate-500">({analytics.summary.click_through_rate}%)</span>
              </span>
            </div>
            <div className="flex flex-col justify-center rounded-2xl border border-slate-200 bg-white p-5 shadow-soft">
              <span className="text-sm font-medium text-slate-500">Replied / Failed</span>
              <span className="mt-1 text-2xl font-bold text-slate-900">
                {analytics.summary.replied} <span className="text-sm font-normal text-slate-500">/ {analytics.summary.failed}</span>
              </span>
            </div>
          </section>

          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-soft">
            <h2 className="mb-3 text-lg font-semibold text-slate-900">Recent Email Activity</h2>
            <div className="overflow-x-auto">
              <table className="min-w-full text-sm">
                <thead>
                  <tr className="border-b border-slate-200 text-left text-xs uppercase tracking-wider text-slate-500">
                    <th className="px-2 py-2">Recipient</th>
                    <th className="px-2 py-2">Status</th>
                    <th className="px-2 py-2">Tracking</th>
                    <th className="px-2 py-2">Sent At</th>
                  </tr>
                </thead>
                <tbody>
                  {analytics.recent.map((item) => (
                    <tr key={item.id} className="border-b border-slate-100">
                      <td className="px-2 py-2">
                        <p className="font-medium text-slate-800">{item.recipient_name || item.recipient_email}</p>
                        <p className="text-xs text-slate-500">{item.recipient_email}</p>
                      </td>
                      <td className="px-2 py-2 text-slate-700">{item.status}</td>
                      <td className="px-2 py-2"><TrackingBadge openedAt={item.opened_at} clickedAt={item.clicked_at} /></td>
                      <td className="px-2 py-2 text-slate-700">{formatDate(item.sent_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      ) : null}
    </div>
  );
}
