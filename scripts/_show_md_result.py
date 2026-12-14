import json, sys, glob, os
for path in sorted(glob.glob(sys.argv[1])):
    d = json.load(open(path, encoding="utf-8"))
    tools = [t.get("tool_name") if isinstance(t, dict) else str(t) for t in (d.get("tool_calls") or [])]
    print("=" * 70)
    print(f"Q{d['id']}: {d['question']}")
    print(f"  status={d['status']}  tools={d['tool_count']} {tools}  {d['seconds']}s  charts={bool(d.get('charts'))}")
    print("-" * 70)
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 2200
    print((d.get("answer") or "")[:n])
