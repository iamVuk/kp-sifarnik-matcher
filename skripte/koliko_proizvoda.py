"""
"Koliko ovde ima različitih proizvoda?" iz komandne linije.

    python skripte/koliko_proizvoda.py                         # lista sa slike iz KP oglasa
    python skripte/koliko_proizvoda.py "Stojadin" "Zastava 101" # zapisi kao argumenti
    python skripte/koliko_proizvoda.py --fajl moja_lista.txt    # jedan zapis po redu
    python skripte/koliko_proizvoda.py --kategorija gume "Tiger"

U fajlu kategorija može da stoji posle uspravne crte:  Tiger | gume
Kategorije: automobili, telefoni, gume, patike.

Ispiše sigurne proizvode sa zapisima koji su spojeni u njih, a posebno
zapise koje treba ručno proveriti, uz razlog.
"""
import argparse
import sys
from pathlib import Path

KOREN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOREN))

from sifarnik.matcher import Matcher  # noqa: E402
from sifarnik.proizvodi import KATEGORIJE, grupisi, procitaj_listu, u_tekst  # noqa: E402
from sifarnik.sifarnik import ucitaj  # noqa: E402

PRIMER = KOREN / "podaci" / "primer_sa_slike.txt"


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # da š, ć i „ rade i u Windows terminalu
    p = argparse.ArgumentParser(description="Koliko ima različitih proizvoda u listi zapisa.")
    p.add_argument("zapisi", nargs="*", help="zapisi, npr. \"Galaxy S23 Ultra\"")
    p.add_argument("--fajl", help="tekstualni fajl, jedan zapis po redu")
    p.add_argument("--kategorija", choices=KATEGORIJE, help="kategorija oglasa za sve zapise")
    a = p.parse_args()

    if a.zapisi:
        zapisi = list(a.zapisi)
    else:
        putanja = Path(a.fajl) if a.fajl else PRIMER
        if not a.fajl:
            print(f"(nisu dati zapisi, koristim listu sa slike: {PRIMER.relative_to(KOREN)})\n")
        zapisi = procitaj_listu(putanja.read_text(encoding="utf-8-sig"))
    if a.kategorija:  # kategorija iz komande važi za zapise koji je nemaju
        zapisi = [z if isinstance(z, tuple) else (z, a.kategorija) for z in zapisi]

    print(f"Zapisa: {len(zapisi)}")
    print(u_tekst(grupisi(zapisi, Matcher(ucitaj()))))


if __name__ == "__main__":
    main()
