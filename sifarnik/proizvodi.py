"""
"Koliko ovde ima različitih proizvoda?" - grupisanje zapisa iz više kategorija.

Automobili se prepoznaju postojećim matcherom (matcher.py) i ništa se tu ne menja.
Za telefone, gume i patike postoji mali šifarnik u tri CSV fajla:

    podaci/sifarnik/proizvodi_marke.csv   kategorija, marka, aliasi    (tiger -> Tigar ILI Onitsuka Tiger)
    podaci/sifarnik/proizvodi.csv         kategorija, marka, model, aliasi, fabrički kodovi
    podaci/sifarnik/zamene_reci.csv       kako se reč piše "po srpski" -> kako piše u šifarniku
                                          (ajfon -> iphone, maks -> max, najk -> nike, ermaks -> air max)

Pravilo koje se ne krši: zapis se SPAJA sa proizvodom samo kad je jasno o kom modelu je reč.
Ako je zapis samo brend, ako mu fali deo naziva modela, ili ako odgovara u više kategorija,
ide na ručnu proveru sa razlogom. Bolje da čovek pogleda nego da se spoje dva različita proizvoda.

Poređenje sa Javom: Proizvod i Ishod su kao male klase sa poljima (record),
a grupisi() je metoda koja vraća "izveštaj" sa dve liste: sigurni i za proveru.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path

from .normalizacija import kompaktno, napravi_ngrame, normalizuj_zapis

KOREN = Path(__file__).resolve().parent.parent
CSV_FOLDER = KOREN / "podaci" / "sifarnik"

KATEGORIJE = ["automobili", "telefoni", "gume", "patike"]


def _citaj(putanja: Path) -> list[dict]:
    with open(putanja, encoding="utf-8-sig", newline="") as f:
        return [{k.strip(): (v or "").strip() for k, v in red.items()} for red in csv.DictReader(f)]


def _lista(polje: str) -> list[str]:
    """"a|b|c" -> ["a", "b", "c"] (isti zapis aliasa kao u ostatku šifarnika)."""
    return [x.strip() for x in polje.split("|") if x.strip()]


@dataclass(eq=False)
class Proizvod:
    kategorija: str
    marka: str
    model: str
    aliasi: list[str]       # npr. ["galaxy s23", "samsung s23"]
    kodovi: list[str]       # fabrički kodovi, npr. ["SM-S911B"]

    @property
    def naziv(self) -> str:
        return f"{self.marka} {self.model}"


@dataclass
class Ishod:
    """Šta je alat zaključio za jedan zapis."""
    zapis: str
    siguran: bool = False
    proizvod: str | None = None        # naziv proizvoda kad je siguran, npr. "Samsung Galaxy S23"
    kategorija: str | None = None
    razlog: str = ""                   # zašto je siguran, ili zašto ide na proveru
    kandidati: list[str] = field(default_factory=list)


class SifarnikProizvoda:
    def __init__(self, csv_folder: Path = CSV_FOLDER):
        # reč -> zamena (obe već normalizovane), npr. "maks" -> "max"
        self.zamene = {normalizuj_zapis(r["rec"]): normalizuj_zapis(r["zamena"])
                       for r in _citaj(csv_folder / "zamene_reci.csv")}
        # alias marke (kompaktno) -> lista (kategorija, marka); "tiger" ima dve stavke
        self.marke: dict[str, list[tuple[str, str]]] = {}
        for r in _citaj(csv_folder / "proizvodi_marke.csv"):
            for alias in _lista(r["aliasi"]) + [r["marka"]]:
                lista = self.marke.setdefault(kompaktno(alias), [])
                if (r["kategorija"], r["marka"]) not in lista:
                    lista.append((r["kategorija"], r["marka"]))
        self.proizvodi = [
            Proizvod(r["kategorija"], r["marka"], r["model"], _lista(r["aliasi"]), _lista(r["kodovi"]))
            for r in _citaj(csv_folder / "proizvodi.csv")
        ]

    # -----------------------------------------------------------------------
    def tokeni(self, zapis: str) -> list[str]:
        """Normalizuje zapis i menja reči po tabeli zamena: "najk ermaks" -> ["nike", "air", "max"]."""
        izlaz = []
        for rec in normalizuj_zapis(zapis).split():
            izlaz.extend(self.zamene.get(rec, rec).split())
        return izlaz

    def prepoznaj(self, zapis: str, kategorija: str | None = None) -> Ishod:
        """Prepoznaje telefon / gumu / patike. Vraća Ishod; ako ništa ne nađe, razlog je prazan."""
        tokeni = self.tokeni(zapis)
        ngrami = napravi_ngrame(tokeni, najvise=6)  # "iphone13promax", "galaxys23ultra", "sms911b"...
        ishod = Ishod(zapis=zapis)
        dozvoljen = lambda kat: kategorija in (None, "", kat)  # noqa: E731

        # 1) Fabrički kod: najjači dokaz, ne zavisi od crtica i velikih slova ("SM-S911B" = "sms911b")
        for p in self.proizvodi:
            if dozvoljen(p.kategorija) and any(kompaktno(k) in ngrami for k in p.kodovi):
                ishod.siguran, ishod.proizvod, ishod.kategorija = True, p.naziv, p.kategorija
                ishod.razlog = f"fabrički kod {p.kodovi[0]}"
                return ishod

        # 2) Pun naziv modela. Pogodak je (proizvod, početak, kraj) u nizu reči.
        pogoci = []
        for p in self.proizvodi:
            if not dozvoljen(p.kategorija):
                continue
            for alias in p.aliasi:
                if kompaktno(alias) in ngrami:
                    od, do = ngrami[kompaktno(alias)]
                    pogoci.append((p, od, do))
        # Duži naziv pobeđuje: "galaxy s23 ultra" pokriva "galaxy s23", pa kraći otpada.
        pogoci = [a for a in pogoci
                  if not any(b is not a and b[1] <= a[1] and a[2] <= b[2] and (b[2] - b[1]) > (a[2] - a[1])
                             for b in pogoci)]
        modeli = list({id(p): p for p, _, _ in pogoci}.values())

        # Marke koje se pominju u zapisu. I ovde duže pobeđuje: u "onitsuka tiger"
        # reč "tiger" ne sme posebno da se računa kao guma Tigar.
        nadjene = [(kat, mk, od, do) for kljuc, (od, do) in ngrami.items()
                   for kat, mk in self.marke.get(kljuc, []) if dozvoljen(kat)]
        marke = []
        for kat, mk, od, do in nadjene:
            pokrivena = any(b_od <= od and do <= b_do and (b_do - b_od) > (do - od)
                            for _, _, b_od, b_do in nadjene)
            if not pokrivena and (kat, mk) not in marke:
                marke.append((kat, mk))

        if len(modeli) == 1:
            p = modeli[0]
            druge = [mk for kat, mk in marke if mk != p.marka]
            if druge and all(mk != p.marka for _, mk in marke):  # "nike winter 1": marka i model se ne slažu
                ishod.razlog = f"model {p.naziv}, ali u zapisu je i marka {druge[0]}"
                ishod.kandidati = [p.naziv]
                return ishod
            ishod.siguran, ishod.proizvod, ishod.kategorija = True, p.naziv, p.kategorija
            ishod.razlog = "pun naziv modela" + (" i marka" if marke else "")
            return ishod
        if len(modeli) > 1:
            ishod.razlog = "odgovara za više modela: " + ", ".join(p.naziv for p in modeli)
            ishod.kandidati = [p.naziv for p in modeli]
            return ishod

        # 3) Nema punog naziva modela. Da li je naziv modela započet, ali nedovršen?
        #    "nike air max" -> u šifarniku je "Air Max 90", ali broj 90 fali.
        for kat, mk in marke:
            ostatak = "".join(t for t in tokeni if not self._rec_marke(t, mk))
            if not ostatak:
                continue
            for p in self.proizvodi:
                if p.marka != mk:
                    continue
                for alias in p.aliasi:
                    pun = kompaktno(alias)
                    if pun.startswith(ostatak) and pun != ostatak:
                        fali = pun[len(ostatak):]
                        sta_fali = "broja modela" if fali.isdigit() else f"ostatka naziva („{fali}”)"
                        zapoceto = p.model[: len(p.model) - len(fali)].strip()
                        ishod.kategorija = kat
                        ishod.razlog = (f"{mk} {zapoceto}, ali bez {sta_fali} ne zna se "
                                        f"da li je {p.model}")
                        ishod.kandidati = [p.naziv]
                        return ishod

        # 4) Samo brend, bez modela
        if marke:
            kategorije = sorted({kat for kat, _ in marke})
            opis = " ili ".join(f"{mk} ({kat})" for kat, mk in marke)
            ishod.kandidati = [mk for _, mk in marke]
            if len(kategorije) > 1:
                ishod.razlog = (f"može biti {opis}; samo brend bez modela; "
                                f"treba kategorija oglasa")
            else:
                ishod.kategorija = kategorije[0]
                ishod.razlog = f"verovatno {opis}, ali samo brend bez modela"
        return ishod

    def _rec_marke(self, rec: str, marka: str) -> bool:
        """Da li je reč deo imena marke (npr. "nike" za Nike), pa je ne računamo u model."""
        return any(mk == marka for _, mk in self.marke.get(rec, []))


# ---------------------------------------------------------------------------
@dataclass
class Grupa:
    proizvod: str
    kategorija: str
    zapisi: list[str] = field(default_factory=list)


@dataclass
class Izvestaj:
    grupe: list[Grupa]          # sigurni proizvodi, svaki sa zapisima koji mu pripadaju
    za_proveru: list[Ishod]     # nesigurni i neprepoznati zapisi, sa razlogom

    @property
    def najmanje(self) -> int:
        return len(self.grupe)

    @property
    def najvise(self) -> int:
        # svaki nesiguran zapis može biti novi proizvod, a može biti i neki od sigurnih
        return len(self.grupe) + len(self.za_proveru)


def prepoznaj_zapis(zapis: str, car_matcher, sp: SifarnikProizvoda, kategorija: str | None = None) -> Ishod:
    """Jedan zapis: proba automobile (postojeći matcher) i proizvode, pa odlučuje."""
    kategorija = (kategorija or "").strip().lower() or None
    if kategorija and kategorija not in KATEGORIJE:
        return Ishod(zapis, razlog=f"nepoznata kategorija „{kategorija}”")

    auto = None
    if kategorija in (None, "automobili"):
        r = car_matcher.prepoznaj(zapis)
        if r.status != "NEPREPOZNATO":
            auto = r
    proizvod = sp.prepoznaj(zapis, kategorija) if kategorija != "automobili" else Ishod(zapis)

    if auto and (proizvod.siguran or proizvod.razlog):
        return Ishod(zapis, razlog="odgovara i automobilu i proizvodu iz druge kategorije",
                     kandidati=[f"{auto.marka} {auto.generacija or auto.model}"] + proizvod.kandidati)
    if auto:
        naziv = f"{auto.marka} {auto.generacija or auto.model}"
        if auto.status == "AUTOMATSKI":
            return Ishod(zapis, True, naziv, "automobili", "prepoznat u šifarniku automobila")
        return Ishod(zapis, False, None, "automobili", "; ".join(auto.razlozi) or "auto, ali nesiguran",
                     [naziv] + auto.kandidati)
    if proizvod.siguran or proizvod.razlog:
        return proizvod
    return Ishod(zapis, razlog="nije pronađen ni u jednoj kategoriji šifarnika")


def grupisi(zapisi: list[str | tuple[str, str]], car_matcher, sp: SifarnikProizvoda | None = None) -> Izvestaj:
    """
    Glavna funkcija. Zapis je ili tekst ("Tiger"), ili par (tekst, kategorija): ("Tiger", "gume").
    Sigurni zapisi se grupišu po proizvodu, redom kojim se prvi put pojave.
    """
    sp = sp or SifarnikProizvoda()
    grupe: dict[str, Grupa] = {}
    za_proveru = []
    for z in zapisi:
        tekst, kat = (z, None) if isinstance(z, str) else (z[0], z[1])
        ishod = prepoznaj_zapis(tekst, car_matcher, sp, kat)
        if ishod.siguran:
            grupe.setdefault(ishod.proizvod, Grupa(ishod.proizvod, ishod.kategorija)).zapisi.append(tekst)
        else:
            za_proveru.append(ishod)
    return Izvestaj(list(grupe.values()), za_proveru)


def procitaj_listu(tekst: str) -> list[str | tuple[str, str]]:
    """Jedan zapis po redu; kategorija može posle uspravne crte: "Tiger | gume"."""
    zapisi = []
    for red in tekst.splitlines():
        if not red.strip() or red.strip().startswith("#"):
            continue
        if "|" in red:
            z, k = red.split("|", 1)
            zapisi.append((z.strip(), k.strip()))
        else:
            zapisi.append(red.strip())
    return zapisi


def u_tekst(izv: Izvestaj) -> str:
    """Izveštaj kao čitljiv tekst (za terminal i README)."""
    linije = [f"Sigurnih proizvoda: {len(izv.grupe)}   Za ručnu proveru: {len(izv.za_proveru)}", ""]
    linije.append(f"SIGURNI PROIZVODI ({len(izv.grupe)})")
    for i, g in enumerate(izv.grupe, 1):
        linije.append(f"  {i}. {g.proizvod} [{g.kategorija}] <- " + ", ".join(g.zapisi))
    linije.append("")
    linije.append(f"ZA RUČNU PROVERU ({len(izv.za_proveru)})")
    for o in izv.za_proveru:
        linije.append(f"  - \"{o.zapis}\": {o.razlog}")
    linije.append("")
    if izv.za_proveru:
        linije.append(f"Odgovor: sigurno {_proizvoda(izv.najmanje)}; sa nesigurnim zapisima "
                      f"ukupno između {izv.najmanje} i {izv.najvise}.")
    else:
        linije.append(f"Odgovor: {_proizvoda(izv.najmanje)}.")
    return "\n".join(linije)


def _proizvoda(n: int) -> str:
    """Srpski padež uz broj: 1 različit proizvod, 3 različita proizvoda, 6 različitih proizvoda."""
    if n % 10 == 1 and n % 100 != 11:
        return f"{n} različit proizvod"
    if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        return f"{n} različita proizvoda"
    return f"{n} različitih proizvoda"
