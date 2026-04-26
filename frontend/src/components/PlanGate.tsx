import type { ReactNode } from "react";
import { useState } from "react";

import { startCheckout } from "../lib/billing";

type PlanGateProps = {
  currentPlan: string;
  requiredPlan: "power" | "enterprise";
  children: ReactNode;
};

const PLAN_ORDER: Record<string, number> = {
  lite: 1,
  power: 2,
  enterprise: 3
};

export default function PlanGate({ currentPlan, requiredPlan, children }: PlanGateProps) {
  const allowed = (PLAN_ORDER[currentPlan] || 0) >= PLAN_ORDER[requiredPlan];
  const [checkoutError, setCheckoutError] = useState<string | null>(null);

  if (allowed) {
    return <>{children}</>;
  }

  return (
    <div className="rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
      <p className="font-semibold">This feature requires {requiredPlan} plan.</p>
      <p className="mt-1 text-amber-800">Upgrade to unlock higher quota and advanced send controls.</p>
      <button
        type="button"
        className="mt-3 rounded-lg bg-amber-600 px-3 py-2 text-xs font-semibold text-white hover:bg-amber-700"
        onClick={() => {
          setCheckoutError(null);
          startCheckout(requiredPlan).catch((err) => {
            setCheckoutError((err as Error).message || "Checkout failed. Please try again.");
          });
        }}
      >
        Upgrade Plan
      </button>
      {checkoutError ? <p className="mt-2 text-xs text-rose-700">{checkoutError}</p> : null}
    </div>
  );
}
