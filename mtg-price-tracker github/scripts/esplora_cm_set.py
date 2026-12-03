import json, urllib.request
with urllib.request.urlopen(urllib.request.Request("https://mtgjson.com/api/v5/SetList.json", headers={"User-Agent": "tcgfork/1.0"}), timeout=120) as r:
    d = json.loads(r.read())["data"]
have = [s for s in d if s.get("mcmName")]
print("MAPPA", json.dumps({s["code"].lower(): s["mcmName"] for s in have if s["mcmName"] != s["name"]}, ensure_ascii=False, sort_keys=True))
