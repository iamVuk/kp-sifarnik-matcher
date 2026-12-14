"""
Šifarnik automobila: učitavanje iz CSV tabela u SQLite bazu i iz baze u memoriju.

Tok podataka:
    podaci/sifarnik/*.csv   (ovo se održava ručno, npr. u Excelu ili Google Sheets)
          |  napravi_bazu()
          v
    podaci/sifarnik.db      (SQLite, relacione tabele, može da se pretražuje SQL-om)
          |  Sifarnik.iz_baze()
          v
    objekti u memoriji + indeksi za brzo traženje (koristi ih matcher)

Tabele u bazi:
    marke, marka_aliasi, modeli, model_aliasi, generacije, generacija_oznake,
    motori, motor_oznake, generacija_motori (veza više-prema-više)
"""
from __future__ import annotations

import csv
import re
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

from .normalizacija import kompaktno, normalizuj

KOREN = Path(__file__).resolve().parent.parent
CSV_FOLDER = KOREN / "podaci" / "sifarnik"
BAZA = KOREN / "podaci" / "sifarnik.db"
DODATNI_ALIASI = KOREN / "podaci" / "sifarnik" / "aliasi_dodatni.csv"


# ---------------------------------------------------------------------------
# Objekti u memoriji (kao Java klase sa poljima)
# ---------------------------------------------------------------------------
@dataclass(eq=False)
class Motor:
    id: int
    marka: str
    naziv: str                 # npr. "1.6 TDI" ili "320d"
    zapremina: float | None    # u litrima, npr. 1.6
    gorivo: str                # benzin / dizel / hibrid
    oznake: list[str]          # kako ljudi pišu motor, npr. ["tdi"] ili ["320d"]


@dataclass(eq=False)
class Generacija:
    id: int
    marka: str
    model: str
    naziv: str                 # npr. "7" za Golf 7, "B6" za Passat B6
    od: int                    # godina početka proizvodnje
    do: int                    # godina kraja proizvodnje
    oznake: list[str]          # npr. ["7", "vii", "mk7"]
    motori: list[Motor] = field(default_factory=list)
    jedina: bool = False       # True ako model ima samo jednu generaciju

    @property
    def prikaz(self) -> str:
        """Lep naziv za prikaz: "Golf 7", a za model sa jednom generacijom samo "206"."""
        return self.model if self.jedina else f"{self.model} {self.naziv}"

    @property
    def godine(self) -> str:
        return f"{self.od}–{self.do}"


@dataclass(eq=False)
class Model:
    id: int
    marka: str
    naziv: str
    aliasi: list[str]
    regexi: list[str]
    samo_uz_marku: bool        # npr. "206" ili "3" prihvatamo samo ako je navedena i marka
    generacije: list[Generacija] = field(default_factory=list)

    @property
    def pun_naziv(self) -> str:
        return f"{self.marka} {self.naziv}"


@dataclass(eq=False)
class Marka:
    id: int
    naziv: str
    aliasi: list[str]
    modeli: list[Model] = field(default_factory=list)


# ---------------------------------------------------------------------------
# CSV -> SQLite
# ---------------------------------------------------------------------------
def _citaj_csv(putanja: Path) -> list[dict]:
    if not putanja.exists():
        return []
    with open(putanja, encoding="utf-8-sig", newline="") as f:
        return [{k.strip(): (v or "").strip() for k, v in red.items()} for red in csv.DictReader(f)]


def _lista(polje: str) -> list[str]:
    """ "a|b|c" -> ["a", "b", "c"], bez praznih i bez duplikata (redosled ostaje)."""
    return list(dict.fromkeys(p.strip() for p in (polje or "").split("|") if p.strip()))


SEMA = """
CREATE TABLE marke (id INTEGER PRIMARY KEY, naziv TEXT UNIQUE NOT NULL);
CREATE TABLE marka_aliasi (marka_id INTEGER REFERENCES marke(id), alias TEXT, izvor TEXT);
CREATE TABLE modeli (id INTEGER PRIMARY KEY, marka_id INTEGER REFERENCES marke(id),
                     naziv TEXT NOT NULL, regex TEXT, samo_uz_marku INTEGER DEFAULT 0,
                     UNIQUE(marka_id, naziv));
CREATE TABLE model_aliasi (model_id INTEGER REFERENCES modeli(id), alias TEXT, izvor TEXT);
CREATE TABLE generacije (id INTEGER PRIMARY KEY, model_id INTEGER REFERENCES modeli(id),
                         naziv TEXT NOT NULL, od INTEGER, do INTEGER, UNIQUE(model_id, naziv));
CREATE TABLE generacija_oznake (generacija_id INTEGER REFERENCES generacije(id), oznaka TEXT);
CREATE TABLE motori (id INTEGER PRIMARY KEY, marka_id INTEGER REFERENCES marke(id),
                     naziv TEXT NOT NULL, zapremina REAL, gorivo TEXT, UNIQUE(marka_id, naziv));
CREATE TABLE motor_oznake (motor_id INTEGER REFERENCES motori(id), oznaka TEXT);
CREATE TABLE generacija_motori (generacija_id INTEGER REFERENCES generacije(id),
                                motor_id INTEGER REFERENCES motori(id));
CREATE TABLE rezultati (naslov TEXT, marka TEXT, model TEXT, generacija TEXT, motor TEXT,
                        godiste INTEGER, karoserija TEXT, ukupna_ocena REAL, status TEXT,
                        razlozi TEXT);
"""


def napravi_bazu(csv_folder: Path = CSV_FOLDER, baza: Path = BAZA) -> list[str]:
    """
    Pravi SQLite bazu iz CSV tabela. Vraća listu upozorenja (npr. generacija
    navodi motor koji ne postoji u motori.csv) - to je prva provera kvaliteta.
    """
    upozorenja: list[str] = []
    baza = Path(baza)
    if baza.exists():
        baza.unlink()
    con = sqlite3.connect(baza)
    con.executescript(SEMA)

    marka_id: dict[str, int] = {}
    for red in _citaj_csv(csv_folder / "marke.csv"):
        cur = con.execute("INSERT INTO marke(naziv) VALUES (?)", (red["marka"],))
        marka_id[red["marka"]] = cur.lastrowid
        for a in _lista(red["aliasi"]) + [red["marka"]]:
            con.execute("INSERT INTO marka_aliasi VALUES (?,?,?)", (cur.lastrowid, normalizuj(a), "sifarnik"))

    model_id: dict[tuple[str, str], int] = {}
    for red in _citaj_csv(csv_folder / "modeli.csv"):
        if red["marka"] not in marka_id:
            upozorenja.append(f"Model {red['model']} ima nepoznatu marku {red['marka']}")
            continue
        cur = con.execute(
            "INSERT INTO modeli(marka_id, naziv, regex, samo_uz_marku) VALUES (?,?,?,?)",
            (marka_id[red["marka"]], red["model"], red.get("regex", ""),
             1 if red.get("samo_uz_marku", "").lower() == "da" else 0),
        )
        model_id[(red["marka"], red["model"])] = cur.lastrowid
        for a in _lista(red["aliasi"]) + [red["model"]]:
            con.execute("INSERT INTO model_aliasi VALUES (?,?,?)", (cur.lastrowid, normalizuj(a), "sifarnik"))

    motor_id: dict[tuple[str, str], int] = {}
    for red in _citaj_csv(csv_folder / "motori.csv"):
        if red["marka"] not in marka_id:
            upozorenja.append(f"Motor {red['motor']} ima nepoznatu marku {red['marka']}")
            continue
        zap = float(red["zapremina"]) if red["zapremina"] else None
        cur = con.execute(
            "INSERT INTO motori(marka_id, naziv, zapremina, gorivo) VALUES (?,?,?,?)",
            (marka_id[red["marka"]], red["motor"], zap, red["gorivo"]),
        )
        motor_id[(red["marka"], red["motor"])] = cur.lastrowid
        for o in _lista(red["oznake"]):
            con.execute("INSERT INTO motor_oznake VALUES (?,?)", (cur.lastrowid, normalizuj(o)))

    for red in _citaj_csv(csv_folder / "generacije.csv"):
        kljuc = (red["marka"], red["model"])
        if kljuc not in model_id:
            upozorenja.append(f"Generacija {red['generacija']} za nepoznat model {kljuc}")
            continue
        cur = con.execute(
            "INSERT INTO generacije(model_id, naziv, od, do) VALUES (?,?,?,?)",
            (model_id[kljuc], red["generacija"], int(red["od"]), int(red["do"])),
        )
        for o in _lista(red["oznake"]):
            con.execute("INSERT INTO generacija_oznake VALUES (?,?)", (cur.lastrowid, normalizuj(o)))
        for m in _lista(red["motori"]):
            if (red["marka"], m) not in motor_id:
                upozorenja.append(f"{red['marka']} {red['model']} {red['generacija']}: motor '{m}' ne postoji u motori.csv")
                continue
            con.execute("INSERT INTO generacija_motori VALUES (?,?)", (cur.lastrowid, motor_id[(red["marka"], m)]))

    # Aliasi koje je čovek dodao kroz ekran "Ručna provera" (učenje šifarnika)
    for red in _citaj_csv(Path(csv_folder) / "aliasi_dodatni.csv"):
        alias = normalizuj(red.get("alias", ""))
        if not alias:
            continue
        if red.get("model"):
            mid = model_id.get((red["marka"], red["model"]))
            if mid:
                con.execute("INSERT INTO model_aliasi VALUES (?,?,?)", (mid, alias, "dodat"))
        elif red.get("marka") in marka_id:
            con.execute("INSERT INTO marka_aliasi VALUES (?,?,?)", (marka_id[red["marka"]], alias, "dodat"))

    con.commit()
    con.close()
    return upozorenja


# ---------------------------------------------------------------------------
# SQLite -> memorija
# ---------------------------------------------------------------------------
class Sifarnik:
    """Ceo šifarnik u memoriji, sa indeksima (rečnicima) za brzo traženje."""

    def __init__(self, marke: list[Marka]):
        self.marke = marke
        self.modeli = [m for mk in marke for m in mk.modeli]
        self.generacije = [g for m in self.modeli for g in m.generacije]
        self._napravi_indekse()

    @classmethod
    def iz_baze(cls, baza: Path = BAZA) -> "Sifarnik":
        con = sqlite3.connect(baza)
        con.row_factory = sqlite3.Row

        def aliasi(sql, id_):
            return [r[0] for r in con.execute(sql, (id_,))]

        motori: dict[int, Motor] = {}
        for r in con.execute(
            "SELECT mo.id, ma.naziv AS marka, mo.naziv, mo.zapremina, mo.gorivo "
            "FROM motori mo JOIN marke ma ON ma.id = mo.marka_id"
        ):
            motori[r["id"]] = Motor(r["id"], r["marka"], r["naziv"], r["zapremina"], r["gorivo"],
                                    aliasi("SELECT oznaka FROM motor_oznake WHERE motor_id=?", r["id"]))

        marke = []
        for rm in con.execute("SELECT id, naziv FROM marke ORDER BY id"):
            marka = Marka(rm["id"], rm["naziv"],
                          aliasi("SELECT DISTINCT alias FROM marka_aliasi WHERE marka_id=?", rm["id"]))
            for rmod in con.execute("SELECT * FROM modeli WHERE marka_id=? ORDER BY id", (rm["id"],)):
                model = Model(rmod["id"], marka.naziv, rmod["naziv"],
                              aliasi("SELECT DISTINCT alias FROM model_aliasi WHERE model_id=?", rmod["id"]),
                              [x for x in (rmod["regex"] or "").split("||") if x],
                              bool(rmod["samo_uz_marku"]))
                gens = list(con.execute("SELECT * FROM generacije WHERE model_id=? ORDER BY od", (rmod["id"],)))
                for rg in gens:
                    g = Generacija(rg["id"], marka.naziv, model.naziv, rg["naziv"], rg["od"], rg["do"],
                                   aliasi("SELECT oznaka FROM generacija_oznake WHERE generacija_id=?", rg["id"]),
                                   jedina=len(gens) == 1)
                    g.motori = [motori[r[0]] for r in con.execute(
                        "SELECT motor_id FROM generacija_motori WHERE generacija_id=?", (rg["id"],))]
                    model.generacije.append(g)
                marka.modeli.append(model)
            marke.append(marka)
        con.close()
        return cls(marke)

    def _napravi_indekse(self):
        """
        Indeksi su obični rečnici: ključ je alias u kompaktnom obliku (bez razmaka),
        vrednost je lista objekata na koje taj alias pokazuje. Ovo je kao HashMap u Javi:
        traženje je trenutno, bez prolaska kroz celu listu.
        """
        self.marka_po_aliasu: dict[str, list[Marka]] = {}
        for mk in self.marke:
            for a in mk.aliasi:
                self.marka_po_aliasu.setdefault(a.replace(" ", ""), []).append(mk)

        self.model_po_aliasu: dict[str, list[Model]] = {}
        for m in self.modeli:
            for a in m.aliasi:
                lista = self.model_po_aliasu.setdefault(a.replace(" ", ""), [])
                if m not in lista:
                    lista.append(m)
            m.regexi_komp = [re.compile(r) for r in m.regexi]

        # "Jake" oznake generacija (slovo + broj, npr. b6, e90, mk7, w204) mogu da
        # stoje bilo gde u naslovu i same otkrivaju model.
        self.generacija_po_kodu: dict[str, list[Generacija]] = {}
        for g in self.generacije:
            for o in g.oznake:
                if jaka_oznaka(o):
                    self.generacija_po_kodu.setdefault(o.replace(" ", ""), []).append(g)

        # Rečnici za "fuzzy" (približno) poređenje: samo aliasi od slova, dužine 4+
        self.recnik_marki = sorted({a for a in self.marka_po_aliasu if a.isalpha() and len(a) >= 4})
        self.recnik_modela = sorted({a for a in self.model_po_aliasu if a.isalpha() and len(a) >= 4})

    def model(self, marka: str, naziv: str) -> Model | None:
        for m in self.modeli:
            if m.marka == marka and m.naziv == naziv:
                return m
        return None

    def generacija(self, marka: str, model: str, naziv: str) -> Generacija | None:
        m = self.model(marka, model)
        if m:
            for g in m.generacije:
                if g.naziv == naziv:
                    return g
        return None


def jaka_oznaka(oznaka: str) -> bool:
    """Oznaka je "jaka" ako ima i slova i cifre (b6, e90, mk7, 8p), pa je retko slučajna."""
    o = oznaka.replace(" ", "")
    return len(o) >= 2 and any(c.isalpha() for c in o) and any(c.isdigit() for c in o)


def ucitaj(osvezi: bool = True) -> Sifarnik:
    """
    Napravi SQLite bazu iz CSV fajlova i učitaj šifarnik u memoriju.
    Baza se pravi iznova pri svakom učitavanju (traje delić sekunde), pa su CSV fajlovi
    uvek "izvor istine": izmena CSV-a u Excelu -> sledeće pokretanje vidi promenu.
    """
    if osvezi or not BAZA.exists():
        napravi_bazu()
    return Sifarnik.iz_baze()


def dodaj_alias(marka: str, alias: str, model: str = "") -> None:
    """Upisuje novi alias u aliasi_dodatni.csv (ljudska odluka iz ručne provere)."""
    novi = not DODATNI_ALIASI.exists()
    with open(DODATNI_ALIASI, "a", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        if novi:
            w.writerow(["marka", "model", "alias"])
        w.writerow([marka, model, alias])


def upisi_u_bazu(rezultati, baza: Path = BAZA):
    """Tabela 'rezultati' u SQLite, za pisanje SQL upita (vidi sql/upiti.sql)."""
    con = sqlite3.connect(baza)
    con.execute("DELETE FROM rezultati")
    con.executemany(
        "INSERT INTO rezultati VALUES (?,?,?,?,?,?,?,?,?,?)",
        [(r.naslov, r.marka, r.model, r.generacija, r.motor, r.godiste, r.karoserija,
          round(r.ukupna_ocena, 3), r.status, "; ".join(r.razlozi)) for r in rezultati])
    con.commit()
    con.close()
