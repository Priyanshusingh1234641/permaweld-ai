// Mirrors fastapi_service/services/morning_briefing_service.py's
// get_or_generate_morning_briefing() (MASTER TASK v3, Part 6).

export interface MorningBriefing {
  status: "OK";
  date: string;
  spoken_text: string;
  sections: Record<string, string[]>;
  generated_at: string;
}
