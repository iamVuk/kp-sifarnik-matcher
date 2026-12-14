"""
Vrati demo na početno stanje (na primer posle isprobavanja dodavanja aliasa):
briše naučene aliase, odluke iz ručne provere i stare izveštaje.

    python skripte/resetuj_demo.py
"""
import shutil
from pathlib import Path

KOREN = Path(__file__).resolve().parent.parent
for fajl in ["podaci/sifarnik/aliasi_dodatni.csv", "podaci/odluke.csv", "podaci/sifarnik.db"]:
    (KOREN / fajl).unlink(missing_ok=True)
shutil.rmtree(KOREN / "izvestaji", ignore_errors=True)
(KOREN / "izvestaji").mkdir()
print("Demo vraćen na početno stanje.")
