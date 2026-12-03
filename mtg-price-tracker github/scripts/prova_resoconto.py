"""Prova del resoconto sui dati pubblicati (scarica meta e market di ogni gioco, poi lancia resoconto.py)."""
import os, subprocess, sys, urllib.request
B = "https://zannabianca19.github.io/mtg-Price-tracker/data"
d = "/tmp/rd"
for g in ["mtg", "pk", "yg", "op", "lo", "rb", "fb", "dg", "sw", "db", "vg", "so", "gd"]:
    os.makedirs(f"{d}/{g}", exist_ok=True)
    for n in ("meta.json", "market.json"):
        with urllib.request.urlopen(f"{B}/{g}/{n}", timeout=120) as r, open(f"{d}/{g}/{n}", "wb") as f:
            f.write(r.read())
subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), "resoconto.py"), "--data", d], check=True)
print("JSON", open(f"{d}/resoconto.json").read())
