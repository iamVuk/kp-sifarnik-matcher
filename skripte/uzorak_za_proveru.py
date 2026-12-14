"""
Izvuče nasumičnih 30 rezultata iz test skupa u CSV sa praznom kolonom "tacno (da/ne)".
Otvara se u Excelu i za svaki red se upisuje da ili ne. Tako se alat proverava ručno,
nezavisno od brojki koje je sam izračunao.

    python skripte/uzorak_za_proveru.py
"""
import csv
import random
import sys
from pathlib import Path

KOREN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOREN))

from sifarnik.matcher import Matcher  # noqa: E402
from sifarnik.sifarnik import ucitaj  # noqa: E402

m = Matcher(ucitaj())
naslovi = [r["naslov"] for r in csv.DictReader(open(KOREN / "podaci" / "oglasi_test.csv", encoding="utf-8-sig"))]
random.seed(7)
izlaz = KOREN / "izvestaji" / "uzorak_za_rucnu_proveru.csv"
izlaz.parent.mkdir(exist_ok=True)
with open(izlaz, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["naslov", "marka", "generacija", "motor", "status", "tacno (da/ne)", "napomena"])
    for n in random.sample(naslovi, 30):
        r = m.prepoznaj(n)
        w.writerow([n, r.marka or "", r.generacija or r.model or "", r.motor or "", r.status, "", ""])
print(f"Napravljen {izlaz.relative_to(KOREN)} - otvori u Excelu i popuni kolonu 'tacno (da/ne)'.")
