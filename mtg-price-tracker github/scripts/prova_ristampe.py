"""Prova delle ristampe in arrivo: costruisce One Piece e Yu-Gi-Oh! fingendo che un set recente sia nuovo."""
import json, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
PREV = "https://zannabianca19.github.io/mtg-Price-tracker/data"
for g, fake in (("op", "PRB02,OP14"), ("yg", "RA04,BLMM"), ("lo", "LOR9")):
    d = tempfile.mkdtemp()
    env = dict(os.environ, PROVA_SET_NUOVO=fake)
    r = subprocess.run([sys.executable, os.path.join(HERE, "build.py"), "--game", g, "--out", d, "--prev", PREV], capture_output=True, text=True, env=env)
    print(f"===== {g} uscita {r.returncode}")
    print("\n".join(l for l in (r.stdout + r.stderr).splitlines() if "istampe" in l or "Error" in l or "rror" in l)[-2000:])
    p = os.path.join(d, g, "ristampe.json")
    if os.path.exists(p):
        for it in json.load(open(p))["items"][:3]:
            print("  ", it["set"], it["setName"], it["n"], it["cards"][:6])
