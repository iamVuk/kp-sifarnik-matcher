import shutil

from sifarnik.kvalitet import oceni_tacnost, proveri_sifarnik
from sifarnik.matcher import Matcher, Rezultat
from sifarnik.sifarnik import CSV_FOLDER, Sifarnik, napravi_bazu


def test_novi_alias_se_nauci(tmp_path):
    """Čovek u ručnoj proveri doda "pezo" -> Peugeot; posle toga naslov prolazi automatski."""
    folder = tmp_path / "sifarnik"
    shutil.copytree(CSV_FOLDER, folder, ignore=shutil.ignore_patterns("aliasi_dodatni.csv"))
    baza = tmp_path / "test.db"
    napravi_bazu(folder, baza)
    pre = Matcher(Sifarnik.iz_baze(baza)).prepoznaj("pezo 307 1.6 hdi 2006")
    assert pre.status == "NEPREPOZNATO"

    (folder / "aliasi_dodatni.csv").write_text("marka,model,alias\nPeugeot,,pezo\n", encoding="utf-8")
    napravi_bazu(folder, baza)
    posle = Matcher(Sifarnik.iz_baze(baza)).prepoznaj("pezo 307 1.6 hdi 2006")
    assert (posle.marka, posle.model, posle.status) == ("Peugeot", "307", "AUTOMATSKI")


def test_merenje_tacnosti():
    rez = [Rezultat("a", marka="VW", model="Golf", generacija="Golf 7", status="AUTOMATSKI"),
           Rezultat("b", marka="VW", model="Polo", generacija="Polo 5", status="AUTOMATSKI"),
           Rezultat("c", status="NEPREPOZNATO")]
    istina = [{"tacna_marka": "VW", "tacan_model": "Golf", "tacna_generacija": "Golf 7"},
              {"tacna_marka": "VW", "tacan_model": "Golf", "tacna_generacija": "Golf 6"},
              {"tacna_marka": "VW", "tacan_model": "Passat", "tacna_generacija": ""}]
    iz = oceni_tacnost(rez, istina)
    assert iz["nivoi"]["model"]["preciznost"] == 0.5   # od 2 ponuđena, 1 tačan
    assert iz["nivoi"]["model"]["odziv"] == round(1 / 3, 3)  # od 3 potrebna, našao 1
    assert iz["automatski"]["tacnost"] == 0.5


def test_sifarnik_nema_ozbiljnih_gresaka():
    nalazi = proveri_sifarnik()
    assert not [n for n in nalazi if n["ozbiljnost"] == "greška"]


def test_tacnost_na_rucnom_uzorku_ne_pada(m):
    """Čuvar regresije: ako izmena pokvari matcher, ovaj test pada."""
    import csv
    from pathlib import Path
    putanja = Path(__file__).resolve().parent.parent / "podaci" / "zlatni_uzorak.csv"
    istina = list(csv.DictReader(open(putanja, encoding="utf-8-sig")))
    iz = oceni_tacnost([m.prepoznaj(t["naslov"]) for t in istina], istina)
    assert iz["automatski"]["tacnost"] >= 0.95
    assert iz["automatski"]["udeo"] >= 0.75
