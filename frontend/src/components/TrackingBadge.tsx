type TrackingBadgeProps = {
  openedAt?: string | null;
  clickedAt?: string | null;
};

export default function TrackingBadge({ openedAt, clickedAt }: TrackingBadgeProps) {
  const opened = Boolean(openedAt);
  const clicked = Boolean(clickedAt);

  if (!opened && !clicked) {
    return <span className="rounded-full bg-slate-100 px-2 py-1 text-xs text-slate-600">No activity</span>;
  }

  return (
    <div className="flex items-center gap-2">
      {opened ? <span className="rounded-full bg-emerald-100 px-2 py-1 text-xs text-emerald-700">Opened</span> : null}
      {clicked ? <span className="rounded-full bg-brand-100 px-2 py-1 text-xs text-brand-700">Clicked</span> : null}
    </div>
  );
}
