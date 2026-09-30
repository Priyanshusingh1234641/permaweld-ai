import fs from "fs";
import path from "path";

const ENV_PATH = path.resolve(__dirname, "../../../.env");

// Line-based read/update that only ever touches the specific KEY= lines it's
// asked to change — everything else in the file (comments, ordering, unrelated
// keys) is left exactly as-is, unlike the original app's regex-based rewrite.
export function readEnvKeys(keys: string[]): Record<string, string> {
  const content = fs.readFileSync(ENV_PATH, "utf-8");
  const lines = content.split("\n");
  const result: Record<string, string> = {};
  for (const key of keys) {
    const line = lines.find((l) => l.startsWith(`${key}=`));
    result[key] = line ? line.slice(key.length + 1).trim() : "";
  }
  return result;
}

export function updateEnvKeys(updates: Record<string, string>) {
  const content = fs.readFileSync(ENV_PATH, "utf-8");
  const lines = content.split("\n");
  const remainingKeys = new Set(Object.keys(updates));

  const newLines = lines.map((line) => {
    for (const key of remainingKeys) {
      if (line.startsWith(`${key}=`)) {
        remainingKeys.delete(key);
        return `${key}=${updates[key]}`;
      }
    }
    return line;
  });

  for (const key of remainingKeys) {
    newLines.push(`${key}=${updates[key]}`);
  }

  fs.writeFileSync(ENV_PATH, newLines.join("\n"), "utf-8");
}

function mask(value: string, visible = 4): string {
  if (!value) return "";
  if (value.length <= visible) return "*".repeat(value.length);
  return value.slice(0, visible) + "*".repeat(Math.max(0, value.length - visible));
}

export { mask };
