"""
Pokreni SQL upite iz fajla nad bazom šifarnika i ispiši rezultate kao tabele.
Ne treba poseban program, Python ima SQLite ugrađen.

    python skripte/sql.py sql/upiti.sql
    python skripte/sql.py "SELECT * FROM marke"
"""
import sqlite3
import sys
from pathlib import Path

KOREN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOREN))
from sifarnik.sifarnik import BAZA, napravi_bazu  # noqa: E402

if not BAZA.exists():
    napravi_bazu()
ulaz = sys.argv[1] if len(sys.argv) > 1 else str(KOREN / "sql" / "upiti.sql")
tekst = Path(ulaz).read_text(encoding="utf-8") if ulaz.endswith(".sql") else ulaz
con = sqlite3.connect(BAZA)
komentar = ""
for upit in tekst.split(";"):
    linije = [l for l in upit.strip().splitlines()]
    komentari = [l for l in linije if l.strip().startswith("--")]
    sql = "\n".join(l for l in linije if not l.strip().startswith("--")).strip()
    if not sql:
        continue
    print("\n" + (komentari[-1] if komentari else sql))
    kursor = con.execute(sql)
    kolone = [d[0] for d in kursor.description]
    redovi = kursor.fetchall()
    sirine = [max(len(str(x)) for x in [k] + [r[i] for r in redovi]) for i, k in enumerate(kolone)]
    sirine = [min(s, 60) for s in sirine]
    print("  ".join(k.ljust(s) for k, s in zip(kolone, sirine)))
    for r in redovi[:25]:
        print("  ".join(str(x)[:60].ljust(s) for x, s in zip(r, sirine)))
    if not redovi:
        print("(nema redova)")
