import json, re, pathlib
def events(run_dir):
    out = []
    for line in (pathlib.Path(run_dir) / "log" / "out.jsonl").read_text(errors="replace").splitlines():
        try: out.append(json.loads(line))
        except ValueError: pass
    return out
def final_text(evs):
    res = [e for e in evs if e.get("type") == "result" and isinstance(e.get("result"), str)]
    if res: return res[-1]["result"]
    texts = [c.get("text", "") for e in evs if e.get("type") == "assistant" for c in e.get("message", {}).get("content", []) if c.get("type") == "text"]
    return texts[-1] if texts else ""
def last_json(text):
    dec = json.JSONDecoder()
    for i in range(len(text) - 1, -1, -1):
        if text[i] == "{":
            try:
                obj, end = dec.raw_decode(text[i:])
                if isinstance(obj, dict) and ("findings" in obj or "ticket_verdict" in obj) and not text[i + end:].strip().strip("`").strip():
                    return obj
            except ValueError: pass
    return None
