import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";

import RecipientTable from "../components/RecipientTable";
import SendProgress from "../components/SendProgress";
import TemplateEditor, { type TemplateEditorRef } from "../components/TemplateEditor";
import { useCampaign } from "../hooks/useCampaign";
import { importRecipients, type Recipient } from "../lib/pipedrive";

export default function Compose() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const draftId = searchParams.get("draftId");

  const { createCampaign, updateCampaign, getCampaign, startSend } = useCampaign();

  const editorRef = useRef<TemplateEditorRef | null>(null);

  const [campaignName, setCampaignName] = useState("New Campaign");
  const [subject, setSubject] = useState("Hi {{first_name}}, quick idea for {{company}}");
  const [bodyHtml, setBodyHtml] = useState(
    "<p>Hi {{first_name}},</p><p>I noticed {{company}} is moving {{deal_name}} forward. We can help you accelerate follow-up response.</p><p>Best,<br/>Your Name</p>"
  );
  const [bodyText, setBodyText] = useState("");

  const [recipients, setRecipients] = useState<Recipient[]>([]);
  const [selectedEmails, setSelectedEmails] = useState<Set<string>>(new Set());
  const [loadingRecipients, setLoadingRecipients] = useState(false);
  const [saving, setSaving] = useState(false);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [lastSendStats, setLastSendStats] = useState<{ total: number; sent: number; failed: number } | null>(null);


  const selectedRecipients = useMemo(() => recipients.filter((item) => selectedEmails.has(item.email)), [recipients, selectedEmails]);

  const previewPayload = useMemo(() => {
    const recipient = selectedRecipients[0] || recipients[0];
    if (!recipient) {
      return {
        first_name: "Nadia",
        last_name: "Putri",
        name: "Nadia Putri",
        company: "Atlas Media",
        deal_name: "Q3 Expansion",
        deal_value: "150000000",
        deal_stage: "Proposal",
        close_date: "2026-05-31",
        email: "nadia@atlasmedia.co.id",
        phone: "+62-811-0000-001"
      };
    }

    return {
      first_name: recipient.first_name || "",
      last_name: recipient.last_name || "",
      name: recipient.name || "",
      company: recipient.company || "",
      deal_name: recipient.deal_name || "",
      deal_value: recipient.deal_value || "",
      deal_stage: recipient.deal_stage || "",
      close_date: recipient.close_date || "",
      email: recipient.email || "",
      phone: recipient.phone || ""
    };
  }, [recipients, selectedRecipients]);

  const toggleRecipient = (email: string) => {
    setSelectedEmails((prev) => {
      const next = new Set(prev);
      if (next.has(email)) {
        next.delete(email);
      } else {
        next.add(email);
      }
      return next;
    });
  };

  const toggleAll = (checked: boolean) => {
    if (!checked) {
      setSelectedEmails(new Set());
      return;
    }
    setSelectedEmails(new Set(recipients.map((item) => item.email)));
  };

  const loadRecipients = async (overrideSelectedIds?: string) => {
    setLoadingRecipients(true);
    setError(null);

    try {
      const result = await importRecipients({
        selected_ids: overrideSelectedIds || undefined,
        limit: 100
      });

      setRecipients(result.items);
      setSelectedEmails(new Set(result.items.map((item) => item.email)));
      setStatusMessage(`Imported ${result.items.length} recipients from ${result.source}.`);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoadingRecipients(false);
    }
  };

  useEffect(() => {
    if (draftId) {
      getCampaign(draftId).then((campaign) => {
        setCampaignName(campaign.name);
        setSubject(campaign.subject);
        setBodyHtml(campaign.body_html);
        if (campaign.body_text) setBodyText(campaign.body_text);

        const personIds = campaign.recipients
          ?.map((r: any) => r.pipedrive_person_id)
          .filter(Boolean)
          .join(",");

        if (personIds) {
          loadRecipients(personIds).catch(() => undefined);
        }
      }).catch((err) => {
        setError(`Failed to load draft: ${err.message}`);
      });
    } else {
      const selectedIds = searchParams.get("selectedIds");
      const singleId = searchParams.get("id");
      const targetIds = selectedIds || singleId;

      if (targetIds) {
        loadRecipients(targetIds).catch(() => undefined);
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [draftId]);

  const saveDraft = async (sendNow: boolean) => {
    if (!selectedRecipients.length) {
      setError("Please select at least one recipient.");
      return;
    }

    setSaving(true);
    setError(null);
    setStatusMessage(null);

    try {
      const editorHtml = editorRef.current?.getHTML() || bodyHtml;
      const editorText = editorRef.current?.getText() || bodyText;

      let campaign;
      if (draftId) {
        campaign = await updateCampaign(draftId, {
          name: campaignName,
          subject,
          body_html: editorHtml,
          body_text: editorText,
          recipients: selectedRecipients
        });
        setStatusMessage(`Draft ${campaign.name} updated.`);
      } else {
        campaign = await createCampaign({
          name: campaignName,
          subject,
          body_html: editorHtml,
          body_text: editorText,
          recipients: selectedRecipients
        });
        setStatusMessage(`Campaign ${campaign.name} saved as draft.`);
      }

      setLastSendStats({ total: selectedRecipients.length, sent: 0, failed: 0 });

      if (sendNow) {
        const sendResult = await startSend(campaign.id);
        setStatusMessage(`Campaign queued: ${sendResult.queued} emails.`);
        setTimeout(() => navigate("/dashboard"), 1500);
      } else {
        setTimeout(() => navigate("/dashboard"), 1500);
      }
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Compose Campaign</h1>
        <p className="text-sm text-slate-600">Import recipients, compose in rich editor, then queue personalized Gmail sending.</p>
      </div>

      <section className="flex flex-col justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-soft sm:flex-row sm:items-center">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">Import Recipients</h2>
          <p className="mt-1 max-w-xl text-sm text-slate-600">
            Select contacts or deals directly from Pipedrive and click the <b>PipeMerge</b> app extension to automatically import them here.
          </p>
        </div>
        <button
          onClick={() => loadRecipients().catch(() => undefined)}
          className="whitespace-nowrap rounded-lg bg-slate-900 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:bg-black hover:shadow-md active:scale-95 disabled:opacity-50 disabled:hover:translate-y-0"
          disabled={loadingRecipients}
        >
          {loadingRecipients ? "Importing..." : "Fetch Recent Contacts"}
        </button>
      </section>

      <label className="block space-y-2 rounded-2xl border border-slate-200 bg-white p-5 shadow-soft">
        <span className="text-sm font-medium text-slate-700">Campaign Name</span>
        <input
          value={campaignName}
          onChange={(event) => setCampaignName(event.target.value)}
          className="w-full rounded-lg border border-slate-300 px-3 py-2"
        />
      </label>

      <RecipientTable recipients={recipients} selectedEmails={selectedEmails} onToggle={toggleRecipient} onToggleAll={toggleAll} />

      <TemplateEditor
        ref={editorRef}
        subject={subject}
        initialHtml={bodyHtml}
        previewPayload={previewPayload}
        onSubjectChange={setSubject}
        onChange={(value) => {
          setBodyHtml(value.html);
          setBodyText(value.text);
        }}
      />

      {lastSendStats ? <SendProgress total={lastSendStats.total} sent={lastSendStats.sent} failed={lastSendStats.failed} /> : null}

      {error ? <p className="text-sm text-rose-600">{error}</p> : null}
      {statusMessage ? <p className="text-sm text-emerald-700">{statusMessage}</p> : null}

      <div className="flex flex-wrap gap-2">
        <button
          onClick={() => saveDraft(false).catch(() => undefined)}
          disabled={saving}
          className="rounded-lg border border-slate-300 bg-white px-5 py-2.5 text-sm font-semibold text-slate-700 shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:bg-slate-50 hover:shadow active:scale-95 disabled:opacity-50 disabled:hover:translate-y-0"
        >
          Save Draft
        </button>
        <button
          onClick={() => saveDraft(true).catch(() => undefined)}
          disabled={saving}
          className="rounded-lg bg-brand-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:bg-brand-700 hover:shadow-md active:scale-95 disabled:opacity-50 disabled:hover:translate-y-0"
        >
          Save and Send
        </button>
      </div>
    </div>
  );
}
