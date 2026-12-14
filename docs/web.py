"""
Veza između stranice (app.js) i Python koda iz sifarnik/.

Ovde nema nikakve logike prepoznavanja: sve odluke donose iste funkcije kao u ostatku
projekta (Matcher.prepoznaj, prepoznaj_zapis, grupisi). Ovaj fajl ih samo poziva i
rezultat pretvara u JSON koji JavaScript prikazuje.
"""
import json

from sifarnik.matcher import PRAG_AUTOMATSKI, Matcher
from sifarnik.proizvodi import (KATEGORIJE, SifarnikProizvoda, grupisi, prepoznaj_zapis,
                                procitaj_listu, u_tekst)
from sifarnik.sifarnik import KOREN, ucitaj

PRIMER = KOREN / "podaci" / "primer_sa_slike.txt"

_sifarnik = None
_matcher = None
_proizvodi = None


def pokreni() -> str:
    """Učitava šifarnike (CSV -> SQLite -> memorija), isto kao app.py i skripte."""
    global _sifarnik, _matcher, _proizvodi
    _sifarnik = ucitaj()
    _matcher = Matcher(_sifarnik)
    _proizvodi = SifarnikProizvoda()
    return json.dumps({"kategorije": KATEGORIJE})


def _kategorija(k):
    return k if k in KATEGORIJE else None


def postavi_oglas(naslov: str, kategorija: str = "") -> str:
    """Jedan naslov oglasa -> predlog proizvoda ili ručna provera, uz razlog."""
    naslov = (naslov or "").strip()
    if not naslov:
        return json.dumps(None)
    kat = _kategorija(kategorija)
    ishod = prepoznaj_zapis(naslov, _matcher, _proizvodi, kat)
    odgovor = {
        "naslov": naslov,
        "siguran": ishod.siguran,
        "kategorija": ishod.kategorija,
        "razlog": ishod.razlog,
        "kandidati": list(dict.fromkeys(ishod.kandidati)),  # bez ponavljanja
        "marka": None, "model": None, "generacija": None, "godine": None,
        "motor": None, "godiste": None, "ocena": None, "prag": PRAG_AUTOMATSKI,
    }
    if ishod.kategorija == "automobili":
        r = _matcher.prepoznaj(naslov)
        odgovor.update(marka=r.marka, model=r.model, motor=r.motor, godiste=r.godiste,
                       ocena=round(r.ukupna_ocena, 2))
        if r.generacija and r.generacija != r.model:
            odgovor.update(generacija=r.generacija, godine=r.generacija_godine)
    elif ishod.siguran:
        p = next(p for p in _proizvodi.proizvodi if p.naziv == ishod.proizvod)
        odgovor.update(marka=p.marka, model=p.model)
    return json.dumps(odgovor, ensure_ascii=False)


def deset_zapisa(kategorija: str = "") -> str:
    """Isti posao kao skripte/koliko_proizvoda.py bez argumenata (lista sa slike)."""
    zapisi = procitaj_listu(PRIMER.read_text(encoding="utf-8-sig"))
    kat = _kategorija(kategorija)
    if kat:  # kao --kategorija: važi za zapise koji je nemaju
        zapisi = [z if isinstance(z, tuple) else (z, kat) for z in zapisi]
    izv = grupisi(zapisi, _matcher, _proizvodi)
    return json.dumps({
        "zapisi": [z if isinstance(z, str) else z[0] for z in zapisi],
        "tekst": f"Zapisa: {len(zapisi)}\n" + u_tekst(izv),
        "grupe": [{"proizvod": g.proizvod, "kategorija": g.kategorija, "zapisi": g.zapisi}
                  for g in izv.grupe],
        "za_proveru": [{"zapis": o.zapis, "razlog": o.razlog} for o in izv.za_proveru],
        "najmanje": izv.najmanje,
        "najvise": izv.najvise,
    }, ensure_ascii=False)


def katalog() -> str:
    """Sve što šifarnik zna: marke i modeli po kategorijama."""
    auto = [{"marka": mk.naziv,
             "modeli": [{"naziv": m.naziv,
                         "generacije": [f"{g.prikaz} ({g.godine})" for g in m.generacije
                                        if not g.jedina]}
                        for m in mk.modeli]}
            for mk in _sifarnik.marke]
    ostalo = {}
    for kat in KATEGORIJE[1:]:
        marke = {}
        for mk_aliasi in _proizvodi.marke.values():
            for k, mk in mk_aliasi:
                if k == kat:
                    marke.setdefault(mk, [])
        for p in _proizvodi.proizvodi:
            if p.kategorija == kat:
                marke.setdefault(p.marka, []).append({"naziv": p.model, "generacije": []})
        ostalo[kat] = [{"marka": mk, "modeli": marke[mk]} for mk in sorted(marke)]
    return json.dumps({"automobili": auto, **ostalo}, ensure_ascii=False)
