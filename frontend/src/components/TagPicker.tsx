import { useEffect, useMemo, useRef, useState, type KeyboardEventHandler } from "react";

import { fetchCustomFields, type PipedriveField } from "../lib/pipedrive";
import { classNames } from "../lib/utils";

export type TagOption = {
  key: string;
  label: string;
  category: "contact" | "deal" | "custom";
};

type TagPickerProps = {
  onPick: (tag: TagOption) => void;
};

const LAST_USED_KEY = "pipemerge_last_used_tags";

const DEFAULT_CONTACT_TAGS: TagOption[] = [
  { key: "first_name", label: "First Name", category: "contact" },
  { key: "last_name", label: "Last Name", category: "contact" },
  { key: "email", label: "Email", category: "contact" },
  { key: "phone", label: "Phone", category: "contact" },
  { key: "company", label: "Company", category: "contact" }
];

const DEFAULT_DEAL_TAGS: TagOption[] = [
  { key: "deal_name", label: "Deal Name", category: "deal" },
  { key: "deal_value", label: "Deal Value", category: "deal" },
  { key: "deal_stage", label: "Deal Stage", category: "deal" },
  { key: "close_date", label: "Close Date", category: "deal" }
];

const CATEGORY_LABEL: Record<TagOption["category"], string> = {
  contact: "📋 Contact Fields",
  deal: "💼 Deal Fields",
  custom: "⚙️ Custom Fields"
};

function readLastUsed(): string[] {
  try {
    const raw = localStorage.getItem(LAST_USED_KEY);
    if (!raw) {
      return [];
    }
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) {
      return [];
    }
    return parsed.filter((item): item is string => typeof item === "string");
  } catch {
    return [];
  }
}

function writeLastUsed(items: string[]): void {
  localStorage.setItem(LAST_USED_KEY, JSON.stringify(items.slice(0, 8)));
}

export default function TagPicker({ onPick }: TagPickerProps) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [customFields, setCustomFields] = useState<TagOption[]>([]);
  const [loadingCustom, setLoadingCustom] = useState(false);
  const [lastUsed, setLastUsed] = useState<string[]>(() => readLastUsed());
  const [activeIndex, setActiveIndex] = useState(0);

  const inputRef = useRef<HTMLInputElement | null>(null);

  const allTags = useMemo(() => {
    const merged: TagOption[] = [...DEFAULT_CONTACT_TAGS, ...DEFAULT_DEAL_TAGS, ...customFields];
    const seen = new Set<string>();

    return merged.filter((tag) => {
      const signature = `${tag.category}:${tag.key}`;
      if (seen.has(signature)) {
        return false;
      }
      seen.add(signature);
      return true;
    });
  }, [customFields]);

  const filteredTags = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    if (!normalized) {
      return allTags;
    }

    return allTags.filter((tag) => {
      return tag.key.toLowerCase().includes(normalized) || tag.label.toLowerCase().includes(normalized);
    });
  }, [allTags, query]);

  const groupedTags = useMemo(() => {
    const buckets: Record<TagOption["category"], TagOption[]> = {
      contact: [],
      deal: [],
      custom: []
    };

    filteredTags.forEach((tag) => {
      buckets[tag.category].push(tag);
    });

    return buckets;
  }, [filteredTags]);

  const lastUsedTags = useMemo(() => {
    if (!lastUsed.length) {
      return [];
    }

    const byKey = new Map(allTags.map((tag) => [tag.key, tag]));
    return lastUsed.map((key) => byKey.get(key)).filter((item): item is TagOption => Boolean(item));
  }, [allTags, lastUsed]);

  const flatSelectable = useMemo(() => {
    return [
      ...lastUsedTags,
      ...groupedTags.contact,
      ...groupedTags.deal,
      ...groupedTags.custom
    ];
  }, [groupedTags, lastUsedTags]);

  useEffect(() => {
    if (!open || customFields.length > 0 || loadingCustom) {
      return;
    }

    setLoadingCustom(true);
    fetchCustomFields()
      .then((fields: PipedriveField[]) => {
        const normalized = fields.map((field) => ({
          key: field.key,
          label: field.label,
          category: field.category
        })) as TagOption[];
        setCustomFields(normalized.filter((field) => field.category === "custom" || field.category === "contact" || field.category === "deal"));
      })
      .catch(() => {
        setCustomFields([]);
      })
      .finally(() => {
        setLoadingCustom(false);
      });
  }, [customFields.length, loadingCustom, open]);

  useEffect(() => {
    if (open) {
      window.setTimeout(() => inputRef.current?.focus(), 0);
    }
  }, [open]);

  useEffect(() => {
    setActiveIndex(0);
  }, [query, open]);

  const pickTag = (tag: TagOption) => {
    onPick(tag);
    const nextLastUsed = [tag.key, ...lastUsed.filter((key) => key !== tag.key)].slice(0, 8);
    setLastUsed(nextLastUsed);
    writeLastUsed(nextLastUsed);
    setOpen(false);
    setQuery("");
  };

  const onKeyDown: KeyboardEventHandler<HTMLInputElement> = (event) => {
    if (!flatSelectable.length) {
      return;
    }

    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActiveIndex((prev) => Math.min(prev + 1, flatSelectable.length - 1));
      return;
    }

    if (event.key === "ArrowUp") {
      event.preventDefault();
      setActiveIndex((prev) => Math.max(prev - 1, 0));
      return;
    }

    if (event.key === "Enter") {
      event.preventDefault();
      const selected = flatSelectable[activeIndex];
      if (selected) {
        pickTag(selected);
      }
      return;
    }

    if (event.key === "Escape") {
      setOpen(false);
    }
  };

  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"
      >
        Insert Tag
      </button>

      {open ? (
        <div className="absolute z-30 mt-2 w-[360px] rounded-xl border border-slate-200 bg-white p-3 shadow-soft">
          <input
            ref={inputRef}
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={onKeyDown}
            className="mb-3 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            placeholder="Search tag..."
          />

          {lastUsedTags.length ? (
            <div className="mb-3 space-y-1">
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Last Used</p>
              <div className="flex flex-wrap gap-2">
                {lastUsedTags.map((tag) => (
                  <button
                    key={`recent-${tag.key}`}
                    type="button"
                    onClick={() => pickTag(tag)}
                    className="rounded-full border border-brand-200 bg-brand-50 px-2 py-1 text-xs text-brand-700"
                  >
                    {`{{${tag.key}}}`}
                  </button>
                ))}
              </div>
            </div>
          ) : null}

          <div className="max-h-72 space-y-3 overflow-y-auto pr-1">
            {(["contact", "deal", "custom"] as const).map((category) => {
              const tags = groupedTags[category];
              if (!tags.length) {
                return null;
              }

              return (
                <div key={category} className="space-y-1">
                  <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">{CATEGORY_LABEL[category]}</p>
                  <div className="space-y-1">
                    {tags.map((tag) => {
                      const selected = flatSelectable[activeIndex]?.key === tag.key;
                      return (
                        <button
                          key={`${category}:${tag.key}`}
                          type="button"
                          onClick={() => pickTag(tag)}
                          className={classNames(
                            "flex w-full items-center justify-between rounded-lg px-2 py-1.5 text-left text-sm",
                            selected ? "bg-brand-50 text-brand-800" : "text-slate-700 hover:bg-slate-50"
                          )}
                        >
                          <span>{`{{${tag.key}}}`}</span>
                          <span className="text-xs text-slate-500">{tag.label}</span>
                        </button>
                      );
                    })}
                  </div>
                </div>
              );
            })}

            {!filteredTags.length ? <p className="text-sm text-slate-500">No tags match your search.</p> : null}
            {loadingCustom ? <p className="text-xs text-slate-500">Loading custom fields...</p> : null}
          </div>
        </div>
      ) : null}
    </div>
  );
}
