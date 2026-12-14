"""
Pravi IZMIŠLJENE, namerno neuredne naslove oglasa sa poznatim tačnim odgovorom.
(Ne preuzima ništa sa KupujemProdajem; sve je generisano iz šifarnika.)

Svaki naslov dobija "šum" kakav se viđa u stvarnim oglasima:
  - marka izostavljena, skraćena (vw) ili pogrešno napisana (folcvagen, pezo)
  - model u padežu (golfa, pasata) ili sa greškom u kucanju
  - motor u raznim oblicima: "1.6 TDI", "1.6tdi", "1,6 tdi", "1.6 dizel", "320d"
  - godište ponekad fali, ponekad "2015 god."
  - reči viška: hitno, full oprema, reg do 2027, km...
  - SVE VELIKIM SLOVIMA ili ćirilicom

Tačan odgovor (kolone tacna_*) sadrži samo ono što se IZ NASLOVA može zaključiti:
ako nema ni godišta ni oznake generacije, tačna generacija je prazna (ni čovek je ne bi znao).

Pokretanje:  python skripte/generisi_oglase.py
"""
import csv
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sifarnik.sifarnik import jaka_oznaka, ucitaj  # noqa: E402

IZLAZ = Path(__file__).resolve().parent.parent / "podaci" / "oglasi_test.csv"

# Pogrešna pisanja koja NAMERNO nisu u šifarniku, da alat sam predloži da se dodaju
GRESKE_MARKI = {
    "Volkswagen": ["folcvagen", "folksvagn"], "Peugeot": ["pezo", "pežo"],
    "Mercedes-Benz": ["mercedez", "mesedes"], "Citroën": ["sitroen", "citroem"],
    "Hyundai": ["hundai", "hjundai"], "Toyota": ["tojota"], "Renault": ["renolt"],
    "Škoda": ["shkoda"], "Opel": ["opell"],
}
VISAK = ["hitno", "full oprema", "reg do 2027", "tek uvezen", "odlicno stanje", "extra stanje",
         "navigacija", "kuka", "alu felne", "prvi vlasnik", "servisna knjiga", "uvoz nemacka",
         "zamena moguca", "fiksno", "185000 km", "km 210000", "198.000km", "koza", "xenon",
         "garaziran", "top stanje", "panorama", "automatik", "6 brzina", "dpf"]
KAROSERIJE = ["karavan", "limuzina", "hecbek", "kombi", "sw", "variant", "avant", "touring"]
LAT_CIR = {"dž": "џ", "lj": "љ", "nj": "њ", "a": "а", "b": "б", "v": "в", "g": "г", "d": "д",
           "đ": "ђ", "e": "е", "ž": "ж", "z": "з", "i": "и", "j": "ј", "k": "к", "l": "л", "m": "м",
           "n": "н", "o": "о", "p": "п", "r": "р", "s": "с", "t": "т", "ć": "ћ", "u": "у", "f": "ф",
           "h": "х", "c": "ц", "č": "ч", "š": "ш"}


def u_cirilicu(t: str) -> str:
    t = t.lower()
    for lat in ("dž", "lj", "nj"):
        t = t.replace(lat, LAT_CIR[lat])
    return "".join(LAT_CIR.get(z, z) for z in t)


def greska_u_kucanju(rec: str, rnd: random.Random) -> str:
    if len(rec) < 5:
        return rec
    i = rnd.randrange(1, len(rec) - 1)
    if rnd.random() < 0.5:
        return rec[:i] + rec[i + 1] + rec[i] + rec[i + 2:]   # zamena susednih slova
    return rec[:i] + rec[i + 1:]                              # ispušteno slovo


def padez(rec: str) -> str:
    if rec[-1] in "aeiou":
        return rec[:-1] + "u"
    return rec + "a"


def oblik_motora(motor, rnd):
    """Vraća (tekst, nacin) - na koji način je motor napisan."""
    n = motor.naziv
    if motor.marka == "BMW" or motor.marka == "Mercedes-Benz" or motor.zapremina is None:
        o = rnd.choice(motor.oznake)
        return (rnd.choice([n, o, n.lower()]), "oznaka")
    zap = f"{motor.zapremina:.1f}" if len(str(motor.zapremina)) <= 3 else str(motor.zapremina)
    vrsta = n.split(" ", 1)[1]
    izbor = rnd.random()
    if vrsta in ("benzin", "dizel", "hibrid"):
        if izbor < 0.6:
            return (f"{zap} {vrsta}", "zapremina+gorivo")
        return (zap, "zapremina")
    if izbor < 0.35:
        return (n, "naziv")
    if izbor < 0.55:
        return (f"{zap}{vrsta.lower()}", "naziv")
    if izbor < 0.7:
        return (f"{zap.replace('.', ',')} {vrsta.lower()}", "naziv")
    if izbor < 0.85:
        return (f"{zap} {motor.gorivo}", "zapremina+gorivo")
    return (zap, "zapremina")


def generisi(broj: int = 400, seme: int = 42) -> list[dict]:
    rnd = random.Random(seme)
    s = ucitaj()
    redovi = []
    for br in range(1, broj + 1):
        model = rnd.choice(s.modeli)
        gen = rnd.choice(model.generacije)
        motor = rnd.choice(gen.motori)
        god = rnd.randint(gen.od, gen.do)
        marka = next(mk for mk in s.marke if mk.naziv == model.marka)
        delovi = []

        # marka
        marka_napisana = model.samo_uz_marku or rnd.random() < 0.6
        pogresna_marka = False
        if marka_napisana:
            x = rnd.random()
            if x < 0.1 and model.marka in GRESKE_MARKI:
                delovi.append(rnd.choice(GRESKE_MARKI[model.marka]))
                pogresna_marka = True
            elif x < 0.35:
                delovi.append(rnd.choice(marka.aliasi))
            else:
                delovi.append(model.marka)

        # model
        ime = model.naziv if rnd.random() < 0.7 else rnd.choice(model.aliasi)
        pocinje_prodajem = rnd.random() < 0.2
        if pocinje_prodajem and ime.isalpha() and rnd.random() < 0.5:
            ime = padez(ime.lower())
        elif ime.isalpha() and rnd.random() < 0.08:
            ime = greska_u_kucanju(ime.lower(), rnd)
        delovi.append(ime)

        # generacija (slaba oznaka mora odmah posle modela)
        gen_napisana = bool(gen.oznake) and not gen.jedina and rnd.random() < 0.45
        if gen_napisana:
            oz = rnd.choice(gen.oznake)
            delovi.append(oz.upper() if jaka_oznaka(oz) or len(oz) == 1 else oz)

        # motor
        motor_tekst, nacin = (None, None)
        if rnd.random() < 0.75:
            motor_tekst, nacin = oblik_motora(motor, rnd)
            delovi.append(motor_tekst)

        # godište
        god_napisano = rnd.random() < 0.7
        if god_napisano:
            delovi.append(rnd.choice([str(god), f"{god} god", f"{god}.", f"god. {god}", f"{god}god"]))

        # karoserija i višak
        if rnd.random() < 0.15:
            delovi.append(rnd.choice(KAROSERIJE))
        for _ in range(rnd.choice([0, 0, 1, 1, 2, 3])):
            delovi.insert(rnd.randint(len(delovi) // 2, len(delovi)), rnd.choice(VISAK))
        if pocinje_prodajem:
            delovi.insert(0, "prodajem")

        naslov = " ".join(delovi)
        if rnd.random() < 0.15:
            naslov = naslov.upper()
        elif rnd.random() < 0.06:
            naslov = u_cirilicu(naslov)

        # ---- šta se iz naslova može zaključiti (tačan odgovor) ----
        def odgovara(m):
            """Da li bi napisani oblik motora mogao da znači motor m?"""
            if nacin in ("naziv", "oznaka"):
                return m.naziv == motor.naziv
            if nacin == "zapremina+gorivo":
                return m.zapremina == motor.zapremina and m.gorivo == motor.gorivo
            return m.zapremina == motor.zapremina

        if gen.jedina or gen_napisana:
            gen_odrediva = True
        elif god_napisano:
            po_godini = [g for g in model.generacije if g.od <= god <= g.do]
            if len(po_godini) == 1:
                gen_odrediva = True
            else:
                # preklapanje generacija: odredivo samo ako napisani motor (jasno napisan,
                # ne samo zapremina) postoji u tačno jednoj od njih
                sa_motorom = [g for g in po_godini if motor_tekst and nacin != "zapremina"
                              and any(odgovara(m) for m in g.motori)]
                gen_odrediva = len(sa_motorom) == 1
        else:
            gen_odrediva = False

        motor_odrediv = False
        if motor_tekst:
            # u kojim generacijama tražimo: u tačnoj, ili u svim ako generacija nije odrediva
            gde = [gen] if gen_odrediva else model.generacije
            imena = {m.naziv for g in gde for m in g.motori if odgovara(m)}
            motor_odrediv = len(imena) == 1
        if model.samo_uz_marku and pogresna_marka:
            pass  # npr. "pezo 206": čovek zna, alat (još) ne - to je poenta merenja

        redovi.append({
            "id": br, "naslov": naslov,
            "tacna_marka": model.marka, "tacan_model": model.naziv,
            "tacna_generacija": gen.prikaz if gen_odrediva else "",
            "tacan_motor": motor.naziv if motor_odrediv else "",
            "tacno_godiste": god if god_napisano else "",
            "prava_generacija": gen.prikaz, "pravi_motor": motor.naziv,
        })
    return redovi


def main():
    redovi = generisi()
    with open(IZLAZ, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(redovi[0].keys()))
        w.writeheader()
        w.writerows(redovi)
    print(f"Upisano {len(redovi)} naslova u {IZLAZ}")


if __name__ == "__main__":
    main()
