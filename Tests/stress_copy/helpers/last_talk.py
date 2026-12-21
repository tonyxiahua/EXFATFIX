import json, sys
for p in sys.argv[2:]:
    out = []
    for l in open(p, encoding="utf-8"):
        try: d = json.loads(l)
        except ValueError: continue
        m = d.get("message") or {}
        if d.get("type") == "assistant" and isinstance(m.get("content"), list):
            for c in m["content"]:
                if c.get("type") == "text" and c["text"].strip(): out.append((d.get("timestamp", "")[11:19], c["text"].strip()))
                elif c.get("type") == "tool_use": out.append((d.get("timestamp", "")[11:19], "· " + str(c["input"].get("description") or c["input"].get("file_path") or "")[:140]))
    print("=====", p.split("/")[-1]); [print(t, x[:500]) for t, x in out[-int(sys.argv[1]):]]
