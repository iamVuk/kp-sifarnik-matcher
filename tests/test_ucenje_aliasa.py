"""Učenje iz ručne provere preko iste funkcije koju koriste app.py i web verzija (dodaj_alias)."""
import shutil

import sifarnik.sifarnik as sif
from sifarnik.matcher import Matcher
from sifarnik.sifarnik import CSV_FOLDER, Sifarnik, dodaj_alias, napravi_bazu


def _matcher(folder, baza):
    napravi_bazu(folder, baza)
    return Matcher(Sifarnik.iz_baze(baza))


def test_dodaj_alias_pa_vrati_na_pocetno(tmp_path, monkeypatch):
    """pezo 207 ne prolazi -> čovek potvrdi pezo = Peugeot -> pezo 207 i 307 prolaze -> brisanje vraća početno."""
    folder = tmp_path / "sifarnik"
    shutil.copytree(CSV_FOLDER, folder, ignore=shutil.ignore_patterns("aliasi_dodatni.csv"))
    baza = tmp_path / "test.db"
    monkeypatch.setattr(sif, "DODATNI_ALIASI", folder / "aliasi_dodatni.csv")

    assert _matcher(folder, baza).prepoznaj("pezo 207").status == "NEPREPOZNATO"

    dodaj_alias("Peugeot", "pezo")
    m = _matcher(folder, baza)
    for naslov, model in [("pezo 207", "207"), ("pezo 307", "307")]:
        r = m.prepoznaj(naslov)
        assert (r.marka, r.model, r.status) == ("Peugeot", model, "AUTOMATSKI")

    (folder / "aliasi_dodatni.csv").unlink()   # isto što radi skripte/resetuj_demo.py
    assert _matcher(folder, baza).prepoznaj("pezo 207").status == "NEPREPOZNATO"


def test_alias_za_model(tmp_path, monkeypatch):
    folder = tmp_path / "sifarnik"
    shutil.copytree(CSV_FOLDER, folder, ignore=shutil.ignore_patterns("aliasi_dodatni.csv"))
    baza = tmp_path / "test.db"
    monkeypatch.setattr(sif, "DODATNI_ALIASI", folder / "aliasi_dodatni.csv")

    assert _matcher(folder, baza).prepoznaj("golfic 7 2015").status == "NEPREPOZNATO"
    dodaj_alias("Volkswagen", "golfic", "Golf")
    r = _matcher(folder, baza).prepoznaj("golfic 7 2015")
    assert (r.marka, r.model) == ("Volkswagen", "Golf")
