import fs from "fs";
import path from "path";

const HISTORY_FILE = path.resolve(__dirname, "../../../login_history.json");

interface LoginHistoryEntry {
  timestamp: string;
  date: string;
  time: string;
  username: string;
  name: string;
  role: string;
  status: "success" | "failed";
}

function loadHistory(): LoginHistoryEntry[] {
  if (!fs.existsSync(HISTORY_FILE)) return [];
  try {
    return JSON.parse(fs.readFileSync(HISTORY_FILE, "utf-8"));
  } catch {
    return [];
  }
}

export function recordLogin(username: string, role: string, name: string, status: "success" | "failed") {
  const now = new Date();
  const history = loadHistory();
  history.push({
    timestamp: now.toISOString().slice(0, 19).replace("T", " "),
    date: now.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" }).replace(/ /g, "-"),
    time: now.toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: true }),
    username, name, role, status,
  });
  fs.writeFileSync(HISTORY_FILE, JSON.stringify(history.slice(-500), null, 2), "utf-8");
}

export function getHistory(): LoginHistoryEntry[] {
  return loadHistory();
}

export function clearHistory() {
  fs.writeFileSync(HISTORY_FILE, "[]", "utf-8");
}
