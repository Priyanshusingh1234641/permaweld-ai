import { apiGet } from "./client";
import type { PurchaseHistoryData } from "@/types/purchase-history";

// Phase 77 — reuses the identical Express route the new
// /purchase-history page calls (server/src/routes/purchaseHistory.routes.ts),
// md-only on the backend, proxying to
// fastapi_service/routers/purchase_history.py which itself calls the
// EXACT same get_purchase_history_for_party() the AI tool uses.
export function getPurchaseHistory(party: string) {
  return apiGet<PurchaseHistoryData>(`/api/purchase-history/by-party?party=${encodeURIComponent(party)}`);
}
