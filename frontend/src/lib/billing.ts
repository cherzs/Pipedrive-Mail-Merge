import api from "./api";

export type BillingPlan = "lite" | "power" | "enterprise";

export type BillingStatusResponse = {
  plan: BillingPlan;
  status: string;
  emails_used_today: number;
  emails_limit: number;
  renews_at: string | null;
};

export async function startCheckout(planId: Exclude<BillingPlan, "lite">): Promise<void> {
  const response = await api.post<{ checkout_url: string }>("/billing/checkout", { plan_id: planId });
  const checkoutUrl = response.data.checkout_url;
  if (!checkoutUrl) {
    throw new Error("Checkout URL is missing");
  }
  window.location.href = checkoutUrl;
}
