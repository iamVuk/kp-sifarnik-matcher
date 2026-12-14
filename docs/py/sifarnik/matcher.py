"""
MATCHER: iz slobodno upisanog naslova oglasa pronalazi tačnu stavku iz šifarnika.

    "PRODAJEM GOLFA 7 1.6tdi 2015 highline"
        -> Volkswagen | Golf | Golf 7 (2012–2019) | 1.6 TDI | 2015, ocena 0.97, AUTOMATSKI

Koraci (svaki je posebna funkcija ispod, pa može da se testira i objasni zasebno):
  1. normalizacija teksta (normalizacija.py)
  2. izvlačenje činjenica pravilima (regex): godište, zapremina motora, gorivo, karoserija
  3. marka:  tačno poklapanje sa aliasom -> ili približno (fuzzy, za greške u kucanju)
  4. model:  alias / regex (npr. "320d" -> Serija 3) / jaka oznaka generacije (npr. "b6")
             / fuzzy; ako marka nije napisana, izvodi se iz modela
  5. generacija: eksplicitna oznaka ("golf 7", "e90") ili iz godišta; ako se generacije
                 preklapaju u toj godini, presuđuje motor
  6. motor: oznaka ("320d", "c220cdi") ili zapremina + vrsta goriva ("1.9 tdi", "1.9 dizel")
  7. ocena sigurnosti i status:
        AUTOMATSKI    - dovoljno sigurno da se upiše bez čoveka
        PROVERA       - nešto fali ili se ne slaže, ide u red za ručnu proveru (uz razlog)
        NEPREPOZNATO  - model nije nađen, ide u red za ručnu proveru
"""
from __future__ import annotations

import difflib
import re
from dataclasses import asdict, dataclass, field
from functools import lru_cache

from .normalizacija import napravi_ngrame, normalizuj
from .sifarnik import Generacija, Marka, Model, Motor, Sifarnik, jaka_oznaka

# Prag ispod kog ništa ne ide automatski
PRAG_AUTOMATSKI = 0.85
# Koliko slično mora biti za fuzzy poklapanje (1.0 = identično)
PRAG_FUZZY = 0.82
TEKUCA_GODINA = 2026

DIZEL = {"tdi", "sdi", "cdi", "crdi", "dci", "hdi", "bluehdi", "jtd", "jtdm", "multijet", "mjet",
         "cdti", "dti", "tdci", "d4d", "ictdi", "idtec", "ddis", "d", "dizel", "diesel", "tdi", "mzcd"}
BENZIN = {"tsi", "tfsi", "fsi", "mpi", "tce", "vti", "puretech", "ecoboost", "tgdi", "gdi",
          "twinair", "boosterjet", "benzin", "benzinac", "t", "turbo", "digt", "sce", "16v", "8v"}
HIBRID = {"hibrid", "hybrid", "hev", "phev"}

KAROSERIJA = {
    "karavan": ["karavan", "avant", "variant", "touring", "sw", "estate", "break", "caravan",
                "tourer", "sports tourer", "sportswagon", "combi", "st"],
    "limuzina": ["limuzina", "sedan", "limo"],
    "hečbek": ["hecbek", "hatchback", "hb"],
    "kupe": ["kupe", "coupe"],
    "kabriolet": ["kabriolet", "kabrio", "cabrio", "cabriolet"],
    "kombi/van": ["kombi", "van", "furgon", "teretni", "maxi"],
    "SUV": ["suv", "dzip", "dzipic"],
}

# Reči koje su česte u oglasima, a nisu ni marka ni model: njih ne poredimo "približno"
STOP_RECI = set("""
prodajem prodaja prodaje hitno povoljno extra ekstra full oprema opremom fulloprema odlican odlicno
odlicnom stanje stanju top nov nova novo model kao registrovan registrovana reg registracija do god
godiste godina km kilometara uvoz uvezen uvezena tek iz nemacke nemacka svajcarske italije francuske
sa bez na za ks kw vrata automatik automatic automatski manuelni menjac plin tng metan navigacija
navi kuka alu felne alufelne xenon led panorama koza klima digitalna servisna knjizica prvi vlasnik
garancija zamena zamenu moguca moguce cena eur evra fiksno ostecen havarisan delovima dijelovima
gume zimske letnje tempomat parking senzori kamera bluetooth sport sportline highline comfortline
trendline elegance ambiente ambition style titanium ghia trend cosmo enjoy sline paket amg gti gtd
motion quattro xdrive maksimalno ocuvan ocuvana garaziran garazirana vlasnika servis servisiran
redovno stranac strane tablice tablica placen placena carina tek stigao stigla ful facelift fejslift
brzina brzine knjiga dpf
vozilo auto automobil putnicko putnicki odjavljen nije nema ima bila bio sve uz plus top stanje
""".split())


@dataclass
class Rezultat:
    naslov: str
    marka: str | None = None
    model: str | None = None
    generacija: str | None = None        # npr. "Golf 7"
    generacija_godine: str | None = None  # npr. "2012–2019"
    motor: str | None = None             # npr. "1.6 TDI"
    godiste: int | None = None
    zapremina: float | None = None
    gorivo: str | None = None
    karoserija: str | None = None
    ocene: dict = field(default_factory=dict)   # ocena za svaki nivo 0..1
    ukupna_ocena: float = 0.0
    status: str = "NEPREPOZNATO"
    razlozi: list[str] = field(default_factory=list)      # zašto ide na ručnu proveru
    objasnjenje: list[str] = field(default_factory=list)  # koje pravilo je šta našlo
    kandidati: list[str] = field(default_factory=list)    # predlozi za čoveka
    # interno, za predloge novih aliasa (ne ide u CSV)
    fuzzy_pogoci: list[tuple] = field(default_factory=list)
    nepoznate_reci: list[str] = field(default_factory=list)
    modeli_bez_marke: list[str] = field(default_factory=list)

    def u_red(self) -> dict:
        """Ravan rečnik za CSV / tabelu."""
        return {
            "naslov": self.naslov, "marka": self.marka or "", "model": self.model or "",
            "generacija": self.generacija or "", "godine_generacije": self.generacija_godine or "",
            "motor": self.motor or "", "godiste": self.godiste or "",
            "karoserija": self.karoserija or "", "ukupna_ocena": round(self.ukupna_ocena, 2),
            "status": self.status, "razlozi": "; ".join(self.razlozi),
            "kandidati": "; ".join(self.kandidati),
        }

    def u_json(self) -> dict:
        d = asdict(self)
        d.pop("fuzzy_pogoci"); d.pop("nepoznate_reci"); d.pop("modeli_bez_marke")
        return d


# ---------------------------------------------------------------------------
# Korak 2: pravila za činjenice koje ne zavise od šifarnika
# ---------------------------------------------------------------------------
def nadji_godiste(tokeni: list[str]) -> int | None:
    """Prva četvorocifrena godina 1970-2026 koja nije deo "reg do 2027"."""
    for i, t in enumerate(tokeni):
        if re.fullmatch(r"(19[7-9]\d|20[0-2]\d)", t):
            god = int(t)
            prethodna = tokeni[i - 1] if i > 0 else ""
            if god <= TEKUCA_GODINA and prethodna not in {"reg", "registrovan", "registracija", "do"}:
                return god
    return None


def nadji_zapreminu(tokeni: list[str]) -> float | None:
    """Prva reč oblika "1.6" ili "1.25" između 0.6 i 6.5 litara."""
    for t in tokeni:
        if re.fullmatch(r"\d\.\d{1,2}", t):
            v = float(t)
            if 0.6 <= v <= 6.5:
                return v
    return None


def nadji_gorivo(tokeni: list[str], preskoci: set[int]) -> str | None:
    """Vrsta goriva iz reči kao tdi, cdi, dci (dizel), tsi, tce (benzin), hybrid..."""
    for i, t in enumerate(tokeni):
        if i in preskoci:
            continue
        if t in HIBRID:
            return "hibrid"
        if t in DIZEL:
            return "dizel"
        if t in BENZIN:
            return "benzin"
    # spojeni oblici: "d 4d" -> "d4d", "i dtec" -> "idtec"
    for a, b in zip(tokeni, tokeni[1:]):
        if a + b in DIZEL:
            return "dizel"
    return None


def nadji_karoseriju(ngrami: dict) -> str | None:
    for vrsta, reci in KAROSERIJA.items():
        if any(r.replace(" ", "") in ngrami for r in reci):
            return vrsta
    return None


def skini_nastavak(rec: str) -> list[str]:
    """
    Srpski padeži: "golfa" -> "golf", "pasata" -> "pasat", "astru" -> "astr",
    a zamenom poslednjeg samoglasnika i "polu" -> "polo", "astru" -> "astra".
    """
    oblici = []
    for nastavak in ("ovi", "ove", "om", "em", "u", "a", "e", "i", "o"):
        if rec.endswith(nastavak) and len(rec) - len(nastavak) >= 3:
            oblici.append(rec[: -len(nastavak)])
    if rec[-1] in "aeiou" and len(rec) >= 4:
        for samoglasnik in "aoe":
            if samoglasnik != rec[-1]:
                oblici.append(rec[:-1] + samoglasnik)
    return oblici


# ---------------------------------------------------------------------------
# Glavna klasa
# ---------------------------------------------------------------------------
class Matcher:
    def __init__(self, sifarnik: Sifarnik):
        self.s = sifarnik
        self._fuzzy_marka = lru_cache(maxsize=20000)(self._fuzzy_marka_bez_kesa)
        self._fuzzy_model = lru_cache(maxsize=20000)(self._fuzzy_model_bez_kesa)

    # ---------------- fuzzy (približno) poređenje ----------------
    @staticmethod
    def _najslicniji(rec: str, recnik: list[str], prag: float) -> tuple[str, float] | None:
        """Vraća najsličniji alias iz rečnika i koliko je sličan (difflib, 0..1)."""
        najbolji = None
        for kandidat in difflib.get_close_matches(rec, recnik, n=3, cutoff=prag):
            slicnost = difflib.SequenceMatcher(None, rec, kandidat).ratio()
            if najbolji is None or slicnost > najbolji[1]:
                najbolji = (kandidat, slicnost)
        return najbolji

    def _fuzzy(self, rec: str, recnik: list[str]) -> tuple[str, float, str] | None:
        """
        Vraća (alias, sličnost, način) ili None.
        Prvo padež ("golfa" -> "golf" postoji tačno), pa približno poređenje.
        Kratke reči (ispod 5 slova) ne poredimo približno: "onda" bi ličilo na "honda".
        """
        if len(rec) < 4 or not rec.isalpha() or rec in STOP_RECI:
            return None
        for oblik in skini_nastavak(rec):
            if oblik in recnik:
                return (oblik, 0.95, "padež")
        if len(rec) < 5:
            return None
        najbolji = self._najslicniji(rec, recnik, PRAG_FUZZY)
        for oblik in skini_nastavak(rec):
            p = self._najslicniji(oblik, recnik, PRAG_FUZZY)
            if p and (najbolji is None or p[1] * 0.98 > najbolji[1]):
                najbolji = (p[0], p[1] * 0.98)
        return (najbolji[0], najbolji[1], "približno") if najbolji else None

    def _fuzzy_marka_bez_kesa(self, rec):
        return self._fuzzy(rec, self.s.recnik_marki)

    def _fuzzy_model_bez_kesa(self, rec):
        return self._fuzzy(rec, self.s.recnik_modela)

    # ---------------- korak 3: marka ----------------
    def _nadji_marku(self, tokeni, ngrami, r: Rezultat) -> tuple[Marka | None, float, int]:
        pogoci = []  # (ocena, pozicija, marka)
        for kljuc, (i, j) in ngrami.items():
            for mk in self.s.marka_po_aliasu.get(kljuc, []):
                pogoci.append((1.0, i, mk, kljuc))
        if not pogoci:
            for i, t in enumerate(tokeni):
                f = self._fuzzy_marka(t)
                if f:
                    for mk in self.s.marka_po_aliasu[f[0]]:
                        pogoci.append((round(f[1], 2), i, mk, t))
                        if f[2] == "približno":
                            r.fuzzy_pogoci.append((t, f[0], mk.naziv, "", round(f[1], 2)))
        if not pogoci:
            return None, 0.0, -1
        pogoci.sort(key=lambda p: (-p[0], p[1]))
        ocena, poz, mk, rec = pogoci[0]
        kako = "tačan alias" if ocena == 1.0 else f"približno (\"{rec}\" ~ sličnost {ocena:.2f})"
        r.objasnjenje.append(f"Marka {mk.naziv}: {kako}")
        return mk, ocena, poz

    # ---------------- korak 4: model ----------------
    def _kandidati_modela(self, tokeni, ngrami, norm, marka: Marka | None, r: Rezultat):
        kandidati = []  # (ocena, pozicija_pocetak, pozicija_kraj, model, nacin, generacija_nagovestaj)
        dozvoljeni = set(id(m) for m in marka.modeli) if marka else None

        def ok(m: Model, alias: str = "") -> bool:
            if dozvoljeni is not None and id(m) not in dozvoljeni:
                return False
            # sam broj ("206", "3", "101") prihvatamo samo ako je marka prepoznata;
            # reč kao "stojadin" ili "skala" je dovoljno jasna i bez marke
            if m.samo_uz_marku and marka is None and (not alias or alias.isdigit()):
                r.modeli_bez_marke.append(m.pun_naziv)
                return False
            return True

        # a) tačan alias (radi i za "c klasa" / "cklasa" / "c-klasa" zbog n-grama)
        for kljuc, (i, j) in ngrami.items():
            for m in self.s.model_po_aliasu.get(kljuc, []):
                if ok(m, kljuc):
                    kandidati.append((1.0, i, j, m, f"alias \"{kljuc}\"", None))
        # b) regex pravila (npr. BMW "320d" -> Serija 3, Mercedes "c 220" -> C klasa)
        for m in self.s.modeli:
            for rx in getattr(m, "regexi_komp", []):
                pogodak = rx.search(norm)
                if pogodak and ok(m):
                    i = norm[: pogodak.start()].count(" ")
                    j = i + pogodak.group(0).count(" ") + 1
                    kandidati.append((1.0, i, j, m, f"pravilo \"{pogodak.group(0)}\"", None))
        # c) jaka oznaka generacije bilo gde u naslovu ("b6", "e90", "w204")
        for kljuc, (i, j) in ngrami.items():
            for g in self.s.generacija_po_kodu.get(kljuc, []):
                m = self.s.model(g.marka, g.model)
                if m and ok(m):
                    kandidati.append((0.9, i, j, m, f"oznaka generacije \"{kljuc}\"", g))
        # d) približno, za greške u kucanju i padeže ("golfa", "pasata", "oktavija")
        if not any(k[0] == 1.0 for k in kandidati):
            for i, t in enumerate(tokeni):
                f = self._fuzzy_model(t)
                if f:
                    for m in self.s.model_po_aliasu[f[0]]:
                        if ok(m, f[0]):
                            kandidati.append((round(f[1], 2), i, i + 1, m,
                                              f"{f[2]} \"{t}\" ~ \"{f[0]}\" ({f[1]:.2f})", None))
                            if f[2] == "približno":
                                r.fuzzy_pogoci.append((t, f[0], m.marka, m.naziv, round(f[1], 2)))
        return kandidati

    def _nadji_model(self, tokeni, ngrami, norm, marka, r: Rezultat):
        kandidati = self._kandidati_modela(tokeni, ngrami, norm, marka, r)
        sukob_marke = False
        if not kandidati and marka is not None:
            # Marka je nađena, ali nijedan njen model: probaj sve modele (možda je marka pogrešna)
            kandidati = self._kandidati_modela(tokeni, ngrami, norm, None, r)
            sukob_marke = bool(kandidati)
        if not kandidati:
            return None, 0.0, None, False, None
        kandidati.sort(key=lambda k: (-k[0], k[1]))
        najbolji = kandidati[0]
        ocena = najbolji[0]
        # Ako dva RAZLIČITA modela imaju istu najbolju ocenu, nismo sigurni
        rivali = {k[3].pun_naziv for k in kandidati if k[0] == ocena and k[3] is not najbolji[3]}
        if rivali:
            ocena *= 0.6
            r.kandidati.extend([najbolji[3].pun_naziv] + sorted(rivali))
            r.razlozi.append("više modela odgovara: " + ", ".join([najbolji[3].pun_naziv] + sorted(rivali)))
        r.objasnjenje.append(f"Model {najbolji[3].pun_naziv}: {najbolji[4]}")
        return najbolji[3], ocena, (najbolji[1], najbolji[2]), sukob_marke, najbolji[5]

    # ---------------- korak 6: motor ----------------
    @staticmethod
    def _oceni_motor(motor: Motor, ngrami, zapremina, gorivo) -> float:
        """
        0 = ne odgovara; ~1.05 = pun naziv napisan ("1.6 tdi"); ~1.0 = oznaka ("320d");
        0.9 = zapremina + gorivo ("1.6 dizel"); 0.75 = samo zapremina ("1.6").
        Duže poklapanje dobija sitan dodatak, da "c200cdi" pobedi "c200".
        """
        naziv = normalizuj(motor.naziv).replace(" ", "")
        if naziv in ngrami and (motor.zapremina is None or zapremina):
            return 1.05 + len(naziv) / 1000
        for o in sorted(motor.oznake, key=len, reverse=True):
            o = o.replace(" ", "")
            if any(c.isdigit() for c in o) and o in ngrami:
                return 1.0 + len(o) / 1000
        if motor.zapremina and zapremina:
            if abs(motor.zapremina - zapremina) > 0.051:
                return 0.0
            if any(o.replace(" ", "") in ngrami for o in motor.oznake if not any(c.isdigit() for c in o)):
                return 1.0
            if gorivo:
                return 0.9 if gorivo == motor.gorivo else 0.0
            return 0.75
        return 0.0

    def _motori_za(self, generacije, ngrami, zapremina, gorivo):
        """Lista (ocena, motor, generacija) za sve motore datih generacija koji odgovaraju."""
        lista = []
        for g in generacije:
            for mo in g.motori:
                o = self._oceni_motor(mo, ngrami, zapremina, gorivo)
                if o > 0:
                    lista.append((o, mo, g))
        lista.sort(key=lambda x: -x[0])
        return lista

    # ---------------- glavna funkcija ----------------
    def prepoznaj(self, naslov: str) -> Rezultat:
        r = Rezultat(naslov=naslov)
        norm = normalizuj(naslov)
        tokeni = norm.split()
        ngrami = napravi_ngrame(tokeni)

        # korak 2: pravila
        r.godiste = nadji_godiste(tokeni)
        r.zapremina = nadji_zapreminu(tokeni)
        r.karoserija = nadji_karoseriju(ngrami)
        if r.godiste:
            r.objasnjenje.append(f"Godište {r.godiste}: pravilo za četvorocifrenu godinu")
        if r.zapremina:
            r.objasnjenje.append(f"Zapremina {r.zapremina}: pravilo za broj oblika X.X")

        # korak 3 i 4: marka i model
        marka, ocena_marke, _ = self._nadji_marku(tokeni, ngrami, r)
        model, ocena_modela, poz_modela, sukob_marke, nagovestaj_gen = self._nadji_model(
            tokeni, ngrami, norm, marka, r)

        if model is None:
            r.status = "NEPREPOZNATO"
            r.marka = marka.naziv if marka else None
            r.ocene = {"marka": ocena_marke, "model": 0.0, "generacija": 0.0, "motor": 0.0}
            r.razlozi.append("model nije pronađen u šifarniku")
            r.kandidati = self._slicni_modeli(tokeni, marka)
            if r.modeli_bez_marke:
                # npr. "pezo 206": "206" postoji, ali sam broj prihvatamo samo uz poznatu marku
                bez = list(dict.fromkeys(r.modeli_bez_marke))
                r.razlozi.append("pronađen broj modela (" + ", ".join(bez) + "), ali bez prepoznate marke")
                r.kandidati = bez + [k for k in r.kandidati if k not in bez]
            r.nepoznate_reci = [t for t in tokeni if t.isalpha() and len(t) >= 3 and t not in STOP_RECI
                                and t not in self.s.marka_po_aliasu and t not in self.s.model_po_aliasu]
            r.ukupna_ocena = round(0.2 * ocena_marke, 2)
            return r

        if sukob_marke:
            r.razlozi.append(f"marka {marka.naziv} i model {model.pun_naziv} se ne slažu")
            ocena_marke = 0.3
        elif marka is None:
            ocena_marke = 0.9
            r.objasnjenje.append(f"Marka {model.marka}: izvedena iz modela (nije napisana)")
        elif ocena_marke < 1.0 and ocena_modela >= 0.9:
            ocena_marke = max(ocena_marke, 0.95)  # model potvrđuje približno nađenu marku
        r.marka, r.model = model.marka, model.naziv
        if marka is None:
            # bez navedene marke, kratke tačne oznake su malo manje sigurne
            r.nepoznate_reci = [t for t in tokeni if t.isalpha() and len(t) >= 3 and t not in STOP_RECI
                                and t not in self.s.marka_po_aliasu and t not in self.s.model_po_aliasu
                                and t not in DIZEL and t not in BENZIN]

        # korak 5: generacija - eksplicitna oznaka
        iskorisceni = set()   # pozicije reči koje su potrošene kao oznaka generacije
        eksplicitne = []
        kraj = poz_modela[1] if poz_modela else 0
        for g in model.generacije:
            for o in g.oznake:
                ok = o.replace(" ", "")
                if jaka_oznaka(o):
                    if ok in ngrami:
                        eksplicitne.append(g)
                        iskorisceni.update(range(*ngrami[ok]))
                else:
                    # slaba oznaka ("7", "h", "vii") važi samo odmah posle naziva modela
                    for duz in (1, 2):
                        if kraj + duz <= len(tokeni) and "".join(tokeni[kraj:kraj + duz]) == ok:
                            eksplicitne.append(g)
                            iskorisceni.update(range(kraj, kraj + duz))
                    # reč od 4+ slova može i ispred modela: "grande punto"
                    pocetak = poz_modela[0] if poz_modela else 0
                    if ok.isalpha() and len(ok) >= 4 and pocetak > 0 and tokeni[pocetak - 1] == ok:
                        eksplicitne.append(g)
                        iskorisceni.add(pocetak - 1)
        if nagovestaj_gen and nagovestaj_gen not in eksplicitne:
            eksplicitne.append(nagovestaj_gen)
        eksplicitne = list(dict.fromkeys(eksplicitne))

        r.gorivo = nadji_gorivo(tokeni, iskorisceni)
        sve_gen = model.generacije
        gen, ocena_gen = None, 0.0
        god = r.godiste

        def u_rasponu(g: Generacija, tolerancija=0) -> bool:
            return god is not None and g.od - tolerancija <= god <= g.do + tolerancija

        if len(eksplicitne) == 1:
            gen, ocena_gen = eksplicitne[0], 1.0
            r.objasnjenje.append(f"Generacija {gen.prikaz}: oznaka napisana u naslovu")
            if god and not u_rasponu(gen, 1):
                ocena_gen = 0.5
                r.razlozi.append(f"godište {god} nije u rasponu za {gen.prikaz} ({gen.godine})")
        elif len(eksplicitne) > 1:
            r.razlozi.append("više oznaka generacije: " + ", ".join(g.prikaz for g in eksplicitne))
            r.kandidati.extend(f"{g.prikaz} ({g.godine})" for g in eksplicitne)
        elif len(sve_gen) == 1:
            gen, ocena_gen = sve_gen[0], 0.95
            if god and not u_rasponu(gen, 1):
                ocena_gen = 0.5
                r.razlozi.append(f"godište {god} nije u rasponu za {gen.prikaz} ({gen.godine})")
        elif god:
            po_godini = [g for g in sve_gen if u_rasponu(g)] or [g for g in sve_gen if u_rasponu(g, 1)]
            if len(po_godini) == 1:
                gen, ocena_gen = po_godini[0], 0.9
                r.objasnjenje.append(f"Generacija {gen.prikaz}: izvedena iz godišta {god} ({gen.godine})")
            elif len(po_godini) > 1:
                # Preklapanje generacija: neka presudi motor
                po_motoru = {g.id: g for o, _, g in self._motori_za(po_godini, ngrami, r.zapremina, r.gorivo)
                             if o >= 0.9}
                if len(po_motoru) == 1:
                    gen, ocena_gen = list(po_motoru.values())[0], 0.85
                    r.objasnjenje.append(f"Generacija {gen.prikaz}: godište {god} je u preklapanju, presudio motor")
                else:
                    r.razlozi.append(f"godište {god} odgovara za više generacija: "
                                     + ", ".join(g.prikaz for g in po_godini))
                    r.kandidati.extend(f"{g.prikaz} ({g.godine})" for g in po_godini)
            else:
                r.razlozi.append(f"godište {god} ne odgovara nijednoj generaciji modela {model.naziv} u šifarniku")
        else:
            # nema ni oznake ni godišta: možda motor postoji samo u jednoj generaciji
            jaki = {g.id: g for o, _, g in self._motori_za(sve_gen, ngrami, r.zapremina, r.gorivo) if o >= 1.0}
            if len(jaki) == 1:
                gen, ocena_gen = list(jaki.values())[0], 0.7
                r.objasnjenje.append(f"Generacija {gen.prikaz}: samo ona ima taj motor (nesigurno)")
                r.razlozi.append("generacija pogođena samo po motoru, nema godišta")
            else:
                r.razlozi.append("nema godišta ni oznake generacije, pa generacija ne može da se odredi")
                r.kandidati.extend(f"{g.prikaz} ({g.godine})" for g in sve_gen)

        if gen:
            r.generacija, r.generacija_godine = gen.prikaz, gen.godine

        # korak 6: motor
        ocena_motora = None   # None = motor nije ni pomenut
        motori = self._motori_za([gen] if gen else sve_gen, ngrami, r.zapremina, r.gorivo)
        if motori:
            najbolja = motori[0][0]
            vrh = list(dict.fromkeys(m.naziv for o, m, g in motori if abs(o - najbolja) < 1e-9))
            if len(vrh) == 1:
                r.motor = vrh[0]
                ocena_motora = min(najbolja, 1.0)
                r.objasnjenje.append(f"Motor {r.motor}: " + ("oznaka/naziv napisan" if najbolja >= 1.0
                                     else "zapremina + gorivo" if najbolja >= 0.9 else "samo zapremina"))
            else:
                ocena_motora = 0.4
                r.objasnjenje.append("Motor: više mogućnosti (" + ", ".join(vrh) + ")")
                if gen:
                    r.kandidati.extend(f"motor {v}" for v in vrh)
        elif r.zapremina and gen:
            ocena_motora = 0.3
            r.razlozi.append(f"motor {r.zapremina}{' ' + r.gorivo if r.gorivo else ''} ne postoji za "
                             f"{gen.prikaz} u šifarniku (greška u oglasu ili rupa u šifarniku)")

        # korak 7: ocene i status
        r.ocene = {"marka": round(ocena_marke, 2), "model": round(ocena_modela, 2),
                   "generacija": round(ocena_gen, 2),
                   "motor": None if ocena_motora is None else round(ocena_motora, 2)}
        motor_za_racun = 0.6 if ocena_motora is None else ocena_motora
        r.ukupna_ocena = round(0.2 * ocena_marke + 0.35 * ocena_modela + 0.3 * ocena_gen
                               + 0.15 * motor_za_racun, 2)
        if ocena_marke < PRAG_AUTOMATSKI and not any("marka" in x for x in r.razlozi):
            r.razlozi.append(f"marka nesigurna ({ocena_marke:.2f})")
        if ocena_modela < PRAG_AUTOMATSKI and not any("model" in x for x in r.razlozi):
            r.razlozi.append(f"model nesiguran ({ocena_modela:.2f})")
        r.status = "PROVERA" if r.razlozi else "AUTOMATSKI"
        r.kandidati = list(dict.fromkeys(r.kandidati))
        return r

    def _slicni_modeli(self, tokeni, marka: Marka | None, n: int = 5) -> list[str]:
        """Za neprepoznat naslov: najsličniji modeli (labavije), kao pomoć čoveku."""
        rezultat = []
        recnik = self.s.recnik_modela
        if marka:
            recnik = sorted({a.replace(" ", "") for m in marka.modeli for a in m.aliasi})
        for t in tokeni:
            if t in STOP_RECI or len(t) < 2:
                continue
            for a in difflib.get_close_matches(t, recnik, n=2, cutoff=0.6):
                for m in self.s.model_po_aliasu.get(a, []):
                    rezultat.append(m.pun_naziv)
        if marka and not rezultat:
            rezultat = [m.pun_naziv for m in marka.modeli]
        return list(dict.fromkeys(rezultat))[:n]

    # ---------------- predlozi dok korisnik kuca ----------------
    def predlozi(self, tekst: str, n: int = 8) -> dict:
        """
        Za polje "Naslov" u formi za postavljanje oglasa: dok korisnik kuca,
        vraća listu tačnih stavki iz šifarnika koje može da izabere jednim klikom.
        """
        r = self.prepoznaj(tekst)
        stavke = []
        model = self.s.model(r.marka, r.model) if r.model else None
        if model:
            if r.generacija:
                gens = [g for g in model.generacije if g.prikaz == r.generacija]
            else:
                gens = model.generacije
                if r.godiste:
                    blizu = [g for g in gens if g.od - 1 <= r.godiste <= g.do + 1]
                    gens = blizu or gens
                gens = sorted(gens, key=lambda g: -g.od)
            for g in gens:
                motori = g.motori
                if r.motor:
                    motori = [m for m in motori if m.naziv == r.motor] or motori
                elif r.zapremina:
                    motori = [m for m in motori if m.zapremina and abs(m.zapremina - r.zapremina) < 0.051] or motori
                elif r.gorivo:
                    motori = [m for m in motori if m.gorivo == r.gorivo] or motori
                for mo in motori:
                    stavke.append({
                        "tip": "varijanta",
                        "tekst": f"{g.marka} {g.prikaz} ({g.godine}) · {mo.naziv}",
                        "marka": g.marka, "model": g.model, "generacija": g.prikaz,
                        "godine": g.godine, "motor": mo.naziv, "gorivo": mo.gorivo,
                    })
        else:
            stavke = self._predlozi_po_pocetku(tekst)
        return {"prepoznato": r.u_json(), "predlozi": stavke[:n]}

    def _predlozi_po_pocetku(self, tekst: str) -> list[dict]:
        """Kad model još nije ukucan do kraja: "volkswagen go" -> Volkswagen Golf."""
        tokeni = normalizuj(tekst).split()
        if not tokeni:
            return []
        pocetak = tokeni[-1]
        ranije = tokeni[:-1]
        marka = None
        for t in ranije:
            if t in self.s.marka_po_aliasu:
                marka = self.s.marka_po_aliasu[t][0]
        stavke = []
        modeli = marka.modeli if marka else self.s.modeli
        for m in modeli:
            if any(a.replace(" ", "").startswith(pocetak) for a in m.aliasi) and (marka or len(pocetak) >= 2):
                stavke.append({"tip": "model", "tekst": m.pun_naziv, "marka": m.marka, "model": m.naziv,
                               "unos": f"{m.marka} {m.naziv} "})
        if not marka:
            for mk in self.s.marke:
                if any(a.startswith(pocetak) for a in mk.aliasi):
                    for m in mk.modeli:
                        stavke.append({"tip": "model", "tekst": m.pun_naziv, "marka": m.marka,
                                       "model": m.naziv, "unos": f"{m.marka} {m.naziv} "})
        # bez duplikata, prvo oni čiji naziv počinje tako
        vidjeno, rezultat = set(), []
        for s in stavke:
            if s["tekst"] not in vidjeno:
                vidjeno.add(s["tekst"])
                rezultat.append(s)
        return rezultat
