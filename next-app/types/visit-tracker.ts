// Mirrors web/src/pages/VisitTracker.tsx's local shapes exactly.
export interface VisitLogFormState {
  visit_date: string;
  client_name: string;
  location: string;
  purpose: string;
  contact_person: string;
  discussion: string;
  outcome: string;
  next_followup_date: string;
  next_action: string;
  salesperson: string;
}

export interface FollowupItem {
  "Client Name"?: string;
  "Next Action"?: string;
  "Next Follow-up Date"?: string;
  [key: string]: unknown;
}

export interface FollowupsDue {
  due: FollowupItem[];
  overdue: FollowupItem[];
}
