"""
Pravi web verziju (folder docs/ za GitHub Pages).

Stranica u pregledaču pokreće ISTI Python kod kao i ostatak projekta (preko Pyodide-a,
Python-a koji radi u pregledaču). Pregledač ne vidi fajlove van docs/, pa ova skripta
kopira kod iz sifarnik/ i šifarnike iz podaci/ u docs/py/, sa istim rasporedom foldera:

    sifarnik/*.py              -> docs/py/sifarnik/*.py
    podaci/sifarnik/*.csv      -> docs/py/podaci/sifarnik/*.csv
    podaci/primer_sa_slike.txt -> docs/py/podaci/primer_sa_slike.txt

i upisuje spisak kopiranih fajlova u docs/py/fajlovi.json (stranica po njemu zna šta da učita).

    python skripte/napravi_web.py            # kopira (pokreni posle svake izmene koda ili CSV-a)
    python skripte/napravi_web.py --provera  # samo proverava da su kopije iste kao original

Kopije se nikad ne menjaju ručno: izvor istine su sifarnik/ i podaci/.
"""
import argparse
import filecmp
import json
import shutil
import sys
from pathlib import Path

KOREN = Path(__file__).resolve().parent.parent
CILJ = KOREN / "docs" / "py"

# Samo moduli koje stranica koristi (llm.py i kvalitet.py ne trebaju u pregledaču).
MODULI = ["__init__.py", "normalizacija.py", "sifarnik.py", "matcher.py", "proizvodi.py", "kvalitet.py"]
# aliasi_dodatni.csv su lokalne odluke iz ručne provere (nisu u git-u), pa ne idu na web.
PRESKOCI = {"aliasi_dodatni.csv"}


def fajlovi_za_web() -> list[str]:
    """Relativne putanje (od korena projekta) svih fajlova koje stranica treba."""
    putanje = [f"sifarnik/{m}" for m in MODULI]
    putanje += sorted(f"podaci/sifarnik/{p.name}" for p in (KOREN / "podaci" / "sifarnik").glob("*.csv")
                      if p.name not in PRESKOCI)
    putanje.append("podaci/primer_sa_slike.txt")
    return putanje


def proveri() -> list[str]:
    """Vraća spisak razlika između originala i kopija u docs/py/ (prazno = sve isto)."""
    razlike = []
    putanje = fajlovi_za_web()
    for rel in putanje:
        kopija = CILJ / rel
        if not kopija.exists():
            razlike.append(f"nema kopije: docs/py/{rel}")
        elif not filecmp.cmp(KOREN / rel, kopija, shallow=False):
            razlike.append(f"kopija se razlikuje od originala: docs/py/{rel}")
    spisak = CILJ / "fajlovi.json"
    if not spisak.exists() or json.loads(spisak.read_text(encoding="utf-8")) != putanje:
        razlike.append("docs/py/fajlovi.json nije ažuran")
    return razlike


def kopiraj() -> list[str]:
    putanje = fajlovi_za_web()
    if CILJ.exists():
        shutil.rmtree(CILJ)  # da ne ostane kopija fajla koji je u međuvremenu obrisan
    for rel in putanje:
        (CILJ / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(KOREN / rel, CILJ / rel)
    (CILJ / "fajlovi.json").write_text(json.dumps(putanje, indent=2) + "\n", encoding="utf-8")
    return putanje


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="Kopira kod i šifarnik u docs/py/ za web verziju.")
    p.add_argument("--provera", action="store_true", help="samo proveri da su kopije iste kao original")
    a = p.parse_args()

    if a.provera:
        razlike = proveri()
        for r in razlike:
            print("  -", r)
        if razlike:
            print("Kopije NISU ažurne. Pokreni: python skripte/napravi_web.py")
            sys.exit(1)
        print(f"U redu: svih {len(fajlovi_za_web())} kopija u docs/py/ isto je kao original.")
        return

    putanje = kopiraj()
    print(f"Kopirano {len(putanje)} fajlova u docs/py/:")
    for rel in putanje:
        print("  ", rel)


if __name__ == "__main__":
    main()
