type SendProgressProps = {
  total: number;
  sent: number;
  failed: number;
};

export default function SendProgress({ total, sent, failed }: SendProgressProps) {
  const processed = sent + failed;
  const percent = total > 0 ? Math.min(Math.round((processed / total) * 100), 100) : 0;

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-soft">
      <div className="mb-2 flex items-center justify-between text-sm text-slate-600">
        <span>Send progress</span>
        <span>{percent}%</span>
      </div>

      <div className="h-3 overflow-hidden rounded-full bg-slate-200">
        <div className="h-full rounded-full bg-brand-500 transition-all" style={{ width: `${percent}%` }} />
      </div>

      <div className="mt-3 flex items-center gap-4 text-xs text-slate-600">
        <span>Total: {total}</span>
        <span>Sent: {sent}</span>
        <span>Failed: {failed}</span>
      </div>
    </section>
  );
}
