// Mirrors web/src/pages/Sales.tsx's local SalesOverview interface.
export interface SalesOverview {
  total_revenue: number;
  total_clients: number;
  total_transactions: number;
  monthly: { month: string; revenue: number }[];
  quarterly: { quarter: string; revenue: number }[];
  top_clients: { client: string; revenue: number }[];
  product_mix: { product: string; revenue: number }[];
}
