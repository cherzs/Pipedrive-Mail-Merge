import api from "./api";

export type Recipient = {
  id?: string;
  email: string;
  name?: string;
  first_name?: string;
  last_name?: string;
  phone?: string;
  company?: string;
  deal_name?: string;
  deal_value?: string;
  deal_stage?: string;
  close_date?: string;
  pipedrive_person_id?: string;
  pipedrive_deal_id?: string;
  custom_fields?: Record<string, string>;
};

export type RecipientImportFilter = {
  pipeline_id?: number;
  stage_id?: number;
  label?: string;
  selected_ids?: string;
  limit?: number;
};

export type PipedriveField = {
  category: "contact" | "deal" | "custom";
  key: string;
  label: string;
};

function createIdempotencyKey(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `import-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

export async function importRecipients(filter: RecipientImportFilter): Promise<{
  items: Recipient[];
  source: "sample" | "pipedrive";
}> {
  const response = await api.post("/campaigns/import-recipients", filter, {
    headers: {
      "Idempotency-Key": createIdempotencyKey()
    }
  });
  return response.data;
}

export async function fetchCustomFields(): Promise<PipedriveField[]> {
  const response = await api.get<PipedriveField[]>("/campaigns/pipedrive/custom-fields");
  return response.data;
}
