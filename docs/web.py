"""
Veza između stranice (app.js) i Python koda iz sifarnik/.

Ovde nema nikakve logike prepoznavanja: sve odluke donose iste funkcije kao u ostatku
projekta (Matcher.prepoznaj, prepoznaj_zapis, grupisi). Ovaj fajl ih samo poziva i
rezultat pretvara u JSON koji JavaScript prikazuje.

Učenje iz ručne provere radi isto kao u lokalnoj aplikaciji (api_alias u app.py):
dodaj_alias() upiše red u podaci/sifarnik/aliasi_dodatni.csv, pa se šifarnik učita
iznova i napravi se novi Matcher. U pregledaču je taj CSV u memoriji stranice, pa
naučeno nestaje kad se stranica zatvori ili osveži.
"""
import csv
import json

from sifarnik.kvalitet import poznate_reci
from sifarnik.matcher import PRAG_AUTOMATSKI, Matcher, skini_nastavak
from sifarnik.normalizacija import normalizuj
from sifarnik.proizvodi import (KATEGORIJE, SifarnikProizvoda, grupisi, prepoznaj_zapis,
                                procitaj_listu, u_tekst)
from sifarnik.sifarnik import DODATNI_ALIASI, KOREN, dodaj_alias, ucitaj

PRIMER = KOREN / "podaci" / "primer_sa_slike.txt"
NAJKRACI_ALIAS = 2
NAJDUZI_ALIAS = 30

_sifarnik = None
_matcher = None
_proizvodi = None


def pokreni() -> str:
    """Učitava šifarnike (CSV -> SQLite -> memorija), isto kao app.py i skripte."""
    global _proizvodi
    _osvezi_sifarnik()
    _proizvodi = SifarnikProizvoda()
    return json.dumps({"kategorije": KATEGORIJE})


def _osvezi_sifarnik():
    """Isto kao Stanje.osvezi_sifarnik() u app.py: CSV -> SQLite -> novi Matcher."""
    global _sifarnik, _matcher
    _sifarnik = ucitaj(osvezi=True)
    _matcher = Matcher(_sifarnik)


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
        odgovor["nauceno"] = _korisceni_nauceni(naslov, r.marka, r.model)
    elif ishod.siguran:
        p = next(p for p in _proizvodi.proizvodi if p.naziv == ishod.proizvod)
        odgovor.update(marka=p.marka, model=p.model)
    # Ručna provera: učenje postoji za šifarnik automobila (dodaj_alias), kao u app.py.
    # Zapis koji liči na telefon, gumu ili patiku (npr. "Tiger") ne nudimo za učenje marke auta.
    lici_na_proizvod = bool(_proizvodi.prepoznaj(naslov, kat).razlog) if kat != "automobili" else False
    if not ishod.siguran and kat in (None, "automobili") and (
            ishod.kategorija == "automobili" or (ishod.kategorija is None and not lici_na_proizvod)):
        r = _matcher.prepoznaj(naslov)
        odgovor["ucenje"] = {"reci": _reci_za_alias(r), "marka": r.marka or "",
                             "model": r.model or ""}
    return json.dumps(odgovor, ensure_ascii=False)


def _reci_za_alias(r) -> list[str]:
    """Reči iz naslova koje čovek može da proglasi aliasom (npr. "pezo").

    Isto pravilo kao predlozi_reci_za_alias() u app.py.
    """
    poznate = poznate_reci(_sifarnik)
    reci = [rec for rec in dict.fromkeys(r.nepoznate_reci)
            if rec not in poznate and not any(o in poznate for o in skini_nastavak(rec))]
    reci += [rec for rec, *_ in r.fuzzy_pogoci if rec not in reci]
    return reci[:6]


def _nauceni_redovi() -> list[dict]:
    if not DODATNI_ALIASI.exists():
        return []
    with open(DODATNI_ALIASI, encoding="utf-8", newline="") as f:
        return [r for r in csv.DictReader(f) if (r.get("alias") or "").strip()]


def _opis(red: dict) -> dict:
    cilj = f"{red['marka']} {red.get('model') or ''}".strip()
    return {"alias": red["alias"], "marka": red["marka"], "model": red.get("model") or "",
            "opis": f"{red['alias']} → {cilj}"}


def _korisceni_nauceni(naslov: str, marka, model) -> list[str]:
    """Koji naučeni aliasi se pojavljuju u naslovu i vode ka prepoznatoj marki/modelu."""
    tekst = f" {normalizuj(naslov)} "
    nadjeni = []
    for red in _nauceni_redovi():
        alias = normalizuj(red["alias"])
        if alias and f" {alias} " in tekst and red["marka"] == marka \
                and (not red.get("model") or red["model"] == model):
            nadjeni.append(_opis(red)["opis"])
    return list(dict.fromkeys(nadjeni))


def nauceni() -> str:
    """Spisak aliasa naučenih u ovoj sesiji (sadržaj aliasi_dodatni.csv)."""
    return json.dumps([_opis(r) for r in _nauceni_redovi()], ensure_ascii=False)


def nauci(alias: str, marka: str, model: str = "") -> str:
    """Čovek je u ručnoj proveri rekao šta je zapis: isto kao api_alias() u app.py."""
    alias = (alias or "").strip().lower()
    marka = (marka or "").strip()
    model = (model or "").strip()
    if not alias:
        return _greska("Upiši reč koju treba naučiti.")
    if len(alias) > NAJDUZI_ALIAS:
        return _greska(f"Reč je predugačka: najviše {NAJDUZI_ALIAS} znakova.")
    if len(normalizuj(alias)) < NAJKRACI_ALIAS:
        return _greska(f"Reč mora da ima bar {NAJKRACI_ALIAS} slova ili cifre.")
    mk = next((m for m in _sifarnik.marke if m.naziv == marka), None)
    if not mk:
        return _greska("Izaberi marku iz šifarnika.")
    if model and not any(m.naziv == model for m in mk.modeli):
        return _greska("Izaberi model iz šifarnika.")
    vec = any(normalizuj(r["alias"]) == normalizuj(alias) and r["marka"] == marka
              and (r.get("model") or "") == model for r in _nauceni_redovi())
    if not vec:
        dodaj_alias(marka, alias, model)
        _osvezi_sifarnik()
    return json.dumps({"ok": True, "opis": _opis({"alias": alias, "marka": marka, "model": model})["opis"],
                       "nauceni": json.loads(nauceni())}, ensure_ascii=False)


def vrati_na_pocetno() -> str:
    """Briše naučene aliase, isto kao skripte/resetuj_demo.py, i učita početni šifarnik."""
    DODATNI_ALIASI.unlink(missing_ok=True)
    _osvezi_sifarnik()
    return nauceni()


def _greska(poruka: str) -> str:
    return json.dumps({"ok": False, "greska": poruka}, ensure_ascii=False)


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
