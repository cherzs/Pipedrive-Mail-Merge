import type { Recipient } from "../lib/pipedrive";

type RecipientTableProps = {
  recipients: Recipient[];
  selectedEmails: Set<string>;
  onToggle: (email: string) => void;
  onToggleAll: (checked: boolean) => void;
};

export default function RecipientTable({ recipients, selectedEmails, onToggle, onToggleAll }: RecipientTableProps) {
  const allChecked = recipients.length > 0 && recipients.every((item) => selectedEmails.has(item.email));

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-soft">
      <div className="mb-3 flex items-center justify-between">
        <h3 className="text-base font-semibold text-slate-900">Recipients ({recipients.length})</h3>
        <label className="flex items-center gap-2 text-sm text-slate-600">
          <input
            type="checkbox"
            checked={allChecked}
            onChange={(event) => onToggleAll(event.target.checked)}
            className="size-4 rounded border-slate-300"
          />
          Select all
        </label>
      </div>

      <div className="overflow-x-auto">
        <table className="min-w-full border-collapse text-sm">
          <thead>
            <tr className="border-b border-slate-200 text-left text-xs uppercase tracking-wider text-slate-500">
              <th className="px-2 py-2" />
              <th className="px-2 py-2">Name</th>
              <th className="px-2 py-2">Email</th>
              <th className="px-2 py-2">Company</th>
              <th className="px-2 py-2">Deal</th>
            </tr>
          </thead>
          <tbody>
            {recipients.map((recipient) => (
              <tr key={recipient.email} className="border-b border-slate-100 hover:bg-slate-50">
                <td className="px-2 py-2">
                  <input
                    type="checkbox"
                    checked={selectedEmails.has(recipient.email)}
                    onChange={() => onToggle(recipient.email)}
                    className="size-4 rounded border-slate-300"
                  />
                </td>
                <td className="px-2 py-2 text-slate-700">{recipient.name || "-"}</td>
                <td className="px-2 py-2 text-slate-700">{recipient.email}</td>
                <td className="px-2 py-2 text-slate-700">{recipient.company || "-"}</td>
                <td className="px-2 py-2 text-slate-700">{recipient.deal_name || "-"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
