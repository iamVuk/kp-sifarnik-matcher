"""
Merenje tačnosti iz komandne linije (bez pregledača):

    python skripte/oceni.py

Pokrene matcher na oba skupa sa poznatim odgovorima i napravi:
  izvestaji/izvestaj_tacnosti.md     - brojke i lista grešaka, čitljivo
  izvestaji/rezultati_<skup>.csv     - svaki naslov i šta je alat prepoznao
  izvestaji/predlozi_aliasa.csv      - šta bi trebalo dodati u šifarnik
"""
import csv
import sys
from pathlib import Path

KOREN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOREN))

from sifarnik.kvalitet import oceni_tacnost, predlozi_aliasa  # noqa: E402
from sifarnik.matcher import Matcher  # noqa: E402
from sifarnik.sifarnik import ucitaj, upisi_u_bazu  # noqa: E402

SKUPOVI = [
    ("zlatni_uzorak", "Ručno proveren uzorak (70 naslova, odgovore upisao čovek)"),
    ("oglasi_test", "Test skup (400 izmišljenih naslova, generisan iz šifarnika)"),
]
IZVESTAJI = KOREN / "izvestaji"


def procenat(x):
    return "—" if x is None else f"{x * 100:.1f}%"


def main():
    IZVESTAJI.mkdir(exist_ok=True)
    m = Matcher(ucitaj())
    linije = ["# Izveštaj o tačnosti", ""]
    svi_rezultati = []
    for ime, opis in SKUPOVI:
        istina = list(csv.DictReader(open(KOREN / "podaci" / f"{ime}.csv", encoding="utf-8-sig")))
        rezultati = [m.prepoznaj(t["naslov"]) for t in istina]
        svi_rezultati += rezultati
        iz = oceni_tacnost(rezultati, istina)
        a = iz["automatski"]

        with open(IZVESTAJI / f"rezultati_{ime}.csv", "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rezultati[0].u_red().keys()))
            w.writeheader()
            w.writerows(r.u_red() for r in rezultati)

        linije += [f"## {opis}", "",
                   f"- Automatski (bez čoveka): **{a['broj']} od {iz['ukupno']}** ({procenat(a['udeo'])})",
                   f"- Od toga potpuno tačnih: **{a['potpuno_tacnih']}** ({procenat(a['tacnost'])})",
                   f"- Statusi: {iz['statusi']}", "",
                   "| Nivo | Preciznost | Odziv |", "|---|---|---|"]
        for nivo, v in iz["nivoi"].items():
            linije.append(f"| {nivo} | {procenat(v['preciznost'])} ({v['tacno_ponudjeno']}/{v['ponudjeno']}) "
                          f"| {procenat(v['odziv'])} ({v['nadjeno']}/{v['trebalo']}) |")
        linije += ["", f"Greške i propusti ({len(iz['greske'])}):", ""]
        for g in iz["greske"]:
            linije.append(f"- {g['vrsta']}: `{g['naslov']}` → dobijeno {g['dobijeno']}; tačno {g['tacno']}")
        linije.append("")
        print(f"{opis}: automatski {a['broj']}/{iz['ukupno']}, tačnih {a['potpuno_tacnih']} ({procenat(a['tacnost'])})")

    upisi_u_bazu(svi_rezultati)  # da sql/upiti.sql ima nad čim da radi
    predlozi = predlozi_aliasa(svi_rezultati, m)
    with open(IZVESTAJI / "predlozi_aliasa.csv", "w", encoding="utf-8-sig", newline="") as f:
        polja = ["alias", "marka", "model", "broj", "vrsta", "obrazlozenje", "primer"]
        w = csv.DictWriter(f, fieldnames=polja, extrasaction="ignore")
        w.writeheader()
        w.writerows(predlozi)
    linije += ["## Predlozi novih aliasa", ""] + [f"- **{p['alias']}** → {p['marka']} {p['model']} ({p['obrazlozenje']})"
                                                  for p in predlozi[:15]]
    (IZVESTAJI / "izvestaj_tacnosti.md").write_text("\n".join(linije) + "\n", encoding="utf-8")
    print("Izveštaj: izvestaji/izvestaj_tacnosti.md")


if __name__ == "__main__":
    main()
