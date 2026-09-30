export interface GmailStatus {
  connected: boolean;
  web_oauth_configured: boolean;
}

export interface GmailEmail {
  id: string;
  thread_id: string;
  from: string;
  subject: string;
  date: string;
  snippet: string;
  is_unread: boolean;
}

export interface GenerateReplyResult {
  reply: string;
}
