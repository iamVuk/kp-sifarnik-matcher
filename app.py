"""
Demo aplikacija: pokreni sa

    python app.py

i otvori se pregledač na http://localhost:8765

Koristi samo standardnu Python biblioteku (http.server), pa ne treba ništa da se instalira.
Ovaj fajl je "backend": prima zahteve iz pregledača (static/app.js) i vraća JSON.
Poređenje sa Javom: ovo je kao mali servlet - jedna klasa, metode do_GET i do_POST,
i "ruter" koji po putanji (/api/...) zove odgovarajuću funkciju.
"""
from __future__ import annotations

import csv
import io
import json
import sys
import threading
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from sifarnik import llm
from sifarnik.kvalitet import oceni_tacnost, poznate_reci, predlozi_aliasa, proveri_sifarnik, statistika_sifarnika
from sifarnik.matcher import Matcher, skini_nastavak
from sifarnik.proizvodi import KATEGORIJE, SifarnikProizvoda, grupisi, procitaj_listu
from sifarnik.sifarnik import KOREN, dodaj_alias, ucitaj, upisi_u_bazu

PORT = 8765
STATIC = KOREN / "static"
IZVESTAJI = KOREN / "izvestaji"
ODLUKE = KOREN / "podaci" / "odluke.csv"
SKUPOVI = {  # gotovi skupovi naslova za demo
    "test": KOREN / "podaci" / "oglasi_test.csv",
    "zlatni": KOREN / "podaci" / "zlatni_uzorak.csv",
}


class Stanje:
    """Ono što server pamti između zahteva (u memoriji, dok radi)."""

    def __init__(self):
        self.brava = threading.Lock()   # da dva zahteva ne menjaju šifarnik u isto vreme
        self.matcher = Matcher(ucitaj())
        self.proizvodi = SifarnikProizvoda()  # telefoni, gume, patike (za "Koliko proizvoda?")
        self.poslednji_rezultati = []   # rezultati poslednje batch obrade
        self.poslednji_redovi = []      # ulazni redovi (sa tačnim odgovorima, ako ih ima)
        self.poslednji_izvor = None
        self.reseno = set()             # naslovi za koje je čovek već doneo odluku

    def osvezi_sifarnik(self):
        with self.brava:
            self.matcher = Matcher(ucitaj(osvezi=True))


STANJE = Stanje()


# ---------------------------------------------------------------------------
# Funkcije koje rade posao (svaka odgovara jednom /api/... pozivu)
# ---------------------------------------------------------------------------
def api_predlozi(q: str) -> dict:
    """Polje "Naslov oglasa": prepoznavanje i predlozi dok korisnik kuca."""
    return STANJE.matcher.predlozi(q)


def api_batch(telo: dict) -> dict:
    """Obradi ceo CSV: gotov skup (test/zlatni) ili tekst fajla koji je korisnik izabrao."""
    izvor = telo.get("izvor", "test")
    if izvor in SKUPOVI:
        tekst = SKUPOVI[izvor].read_text(encoding="utf-8-sig")
    else:
        tekst = telo.get("csv_tekst", "")
    redovi = list(csv.DictReader(io.StringIO(tekst.lstrip("﻿"))))
    if not redovi or "naslov" not in redovi[0]:
        return {"greska": "CSV mora imati kolonu 'naslov' (jedan naslov oglasa po redu)."}

    m = STANJE.matcher
    pocetak = datetime.now()
    rezultati = [m.prepoznaj(r["naslov"]) for r in redovi]
    trajanje = (datetime.now() - pocetak).total_seconds()

    STANJE.poslednji_rezultati = rezultati
    STANJE.poslednji_redovi = redovi
    STANJE.poslednji_izvor = izvor
    STANJE.reseno = set()

    fajl = sacuvaj_rezultate(rezultati)

    odgovor = {
        "izvor": izvor,
        "ukupno": len(rezultati),
        "trajanje_s": round(trajanje, 3),
        "statusi": {s: sum(1 for r in rezultati if r.status == s)
                    for s in ("AUTOMATSKI", "PROVERA", "NEPREPOZNATO")},
        "fajl": fajl,
        "redovi": [r.u_red() for r in rezultati],
        "tacnost": None,
    }
    # Ako CSV ima kolone sa tačnim odgovorima, odmah izmeri tačnost.
    if "tacan_model" in redovi[0]:
        iz = oceni_tacnost(rezultati, redovi)
        odgovor["tacnost"] = {k: iz[k] for k in ("nivoi", "automatski")}
        odgovor["greske"] = iz["greske"][:40]
    return odgovor


def sacuvaj_rezultate(rezultati) -> str:
    """Rezultate upiše u CSV (za Excel) i u SQLite tabelu 'rezultati' (za SQL upite)."""
    IZVESTAJI.mkdir(exist_ok=True)
    ime = "rezultati_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".csv"
    redovi = [r.u_red() for r in rezultati]
    with open(IZVESTAJI / ime, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(redovi[0].keys()))
        w.writeheader()
        w.writerows(redovi)

    upisi_u_bazu(rezultati)
    return ime


def api_red() -> dict:
    """Red za ručnu proveru: sve što nije prošlo automatski, najnesigurnije prvo."""
    stavke = []
    for r in STANJE.poslednji_rezultati:
        if r.status == "AUTOMATSKI" or r.naslov in STANJE.reseno:
            continue
        d = r.u_json()
        d["reci"] = predlozi_reci_za_alias(r)
        stavke.append(d)
    stavke.sort(key=lambda d: d["ukupna_ocena"])
    return {"izvor": STANJE.poslednji_izvor, "stavke": stavke, "llm_ukljucen": llm.ukljucen()}


def predlozi_reci_za_alias(r) -> list[str]:
    """Reči iz naslova koje čovek može da proglasi aliasom (npr. "pezo")."""
    poznate = poznate_reci(STANJE.matcher.s)
    reci = [rec for rec in dict.fromkeys(r.nepoznate_reci)
            if rec not in poznate and not any(o in poznate for o in skini_nastavak(rec))]  # "golfa" = padež od golf
    reci += [rec for rec, *_ in r.fuzzy_pogoci if rec not in reci]
    return reci[:6]


def api_odluka(telo: dict) -> dict:
    """Čovek je potvrdio/ispravio stavku iz reda. Upisujemo u podaci/odluke.csv."""
    polja = ["vreme", "naslov", "marka", "model", "generacija", "motor"]
    novi = not ODLUKE.exists()
    with open(ODLUKE, "a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=polja)
        if novi:
            w.writeheader()
        w.writerow({"vreme": datetime.now().isoformat(timespec="seconds"),
                    **{p: telo.get(p, "") for p in polja[1:]}})
    STANJE.reseno.add(telo.get("naslov", ""))
    return {"ok": True, "fajl": "podaci/odluke.csv"}


def api_alias(telo: dict) -> dict:
    """Dodaj novi alias u šifarnik (npr. "pezo" -> Peugeot) i odmah ga učitaj."""
    alias = (telo.get("alias") or "").strip().lower()
    marka = telo.get("marka") or ""
    model = telo.get("model") or ""
    if not alias or not marka:
        return {"greska": "Treba alias i marka."}
    dodaj_alias(marka, alias, model)
    STANJE.osvezi_sifarnik()
    # Ponovo obradi isti skup da se odmah vidi efekat.
    pre = sum(1 for r in STANJE.poslednji_rezultati if r.status == "AUTOMATSKI")
    if STANJE.poslednji_redovi:
        STANJE.poslednji_rezultati = [STANJE.matcher.prepoznaj(r["naslov"]) for r in STANJE.poslednji_redovi]
        upisi_u_bazu(STANJE.poslednji_rezultati)  # baza je napravljena iznova zajedno sa novim aliasom
    posle = sum(1 for r in STANJE.poslednji_rezultati if r.status == "AUTOMATSKI")
    return {"ok": True, "automatski_pre": pre, "automatski_posle": posle,
            "poruka": f"Alias \"{alias}\" dodat za {marka} {model}".strip()}


def api_llm(telo: dict) -> dict:
    """Opcioni AI predlog za jednu stavku iz reda (radi samo ako je podešen ključ)."""
    if not llm.ukljucen():
        return {"greska": llm.ZASTO_ISKLJUCEN}
    r = STANJE.matcher.prepoznaj(telo.get("naslov", ""))
    return llm.predlozi_izbor(r.naslov, r.kandidati)


def api_proizvodi(telo: dict) -> dict:
    """Kartica "Koliko proizvoda?": nalepljena lista zapisa -> sigurni proizvodi + ručna provera."""
    zapisi = procitaj_listu(telo.get("tekst", ""))
    kategorija = (telo.get("kategorija") or "").strip()
    if kategorija:  # izabrana kategorija važi za redove koji nemaju svoju ("Tiger | gume")
        zapisi = [z if isinstance(z, tuple) else (z, kategorija) for z in zapisi]
    izv = grupisi(zapisi, STANJE.matcher, STANJE.proizvodi)
    return {
        "broj_zapisa": len(zapisi),
        "grupe": [{"proizvod": g.proizvod, "kategorija": g.kategorija, "zapisi": g.zapisi} for g in izv.grupe],
        "za_proveru": [{"zapis": o.zapis, "razlog": o.razlog, "kandidati": o.kandidati} for o in izv.za_proveru],
        "najmanje": izv.najmanje, "najvise": izv.najvise, "kategorije": KATEGORIJE,
    }


def api_primer() -> dict:
    """Lista sa slike iz KP oglasa, da može jednim klikom u polje."""
    return {"tekst": (KOREN / "podaci" / "primer_sa_slike.txt").read_text(encoding="utf-8-sig")}


def api_kvalitet() -> dict:
    nalazi = proveri_sifarnik()
    predlozi = predlozi_aliasa(STANJE.poslednji_rezultati, STANJE.matcher) if STANJE.poslednji_rezultati else []
    return {"statistika": statistika_sifarnika(), "nalazi": nalazi, "predlozi_aliasa": predlozi[:20],
            "izvor": STANJE.poslednji_izvor}


def api_sifarnik() -> dict:
    """Ceo šifarnik kao stablo, za padajuće liste u ručnoj proveri."""
    stablo = {}
    for mk in STANJE.matcher.s.marke:
        stablo[mk.naziv] = {
            m.naziv: {g.prikaz: [mo.naziv for mo in g.motori] for g in m.generacije}
            for m in mk.modeli
        }
    return stablo


# ---------------------------------------------------------------------------
# HTTP deo: prima zahtev, poziva funkciju, vraća JSON ili fajl
# ---------------------------------------------------------------------------
TIPOVI = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
          ".css": "text/css; charset=utf-8", ".csv": "text/csv; charset=utf-8"}


class Obrada(BaseHTTPRequestHandler):
    def log_message(self, format, *args):  # tiši ispis u terminalu
        pass

    def posalji_json(self, podaci, status=200):
        telo = json.dumps(podaci, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(telo)))
        self.end_headers()
        self.wfile.write(telo)

    def posalji_fajl(self, putanja: Path, preuzimanje=False):
        if not putanja.is_file():
            self.send_error(404)
            return
        telo = putanja.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", TIPOVI.get(putanja.suffix, "application/octet-stream"))
        if preuzimanje:
            self.send_header("Content-Disposition", f'attachment; filename="{putanja.name}"')
        self.send_header("Content-Length", str(len(telo)))
        self.end_headers()
        self.wfile.write(telo)

    def do_GET(self):
        url = urlparse(self.path)
        upit = parse_qs(url.query)
        try:
            if url.path == "/":
                return self.posalji_fajl(STATIC / "index.html")
            if url.path.startswith("/static/"):
                ime = Path(url.path).name  # samo ime fajla, bez "../" trikova
                return self.posalji_fajl(STATIC / ime)
            if url.path.startswith("/preuzmi/"):
                ime = Path(url.path).name
                return self.posalji_fajl(IZVESTAJI / ime, preuzimanje=True)
            if url.path == "/api/predlozi":
                return self.posalji_json(api_predlozi(upit.get("q", [""])[0]))
            if url.path == "/api/red":
                return self.posalji_json(api_red())
            if url.path == "/api/kvalitet":
                return self.posalji_json(api_kvalitet())
            if url.path == "/api/sifarnik":
                return self.posalji_json(api_sifarnik())
            if url.path == "/api/primer":
                return self.posalji_json(api_primer())
            self.send_error(404)
        except Exception as e:  # da demo ne padne zbog jedne greške
            self.posalji_json({"greska": str(e)}, 500)

    def do_POST(self):
        duzina = int(self.headers.get("Content-Length", 0))
        telo = json.loads(self.rfile.read(duzina) or b"{}")
        rute = {"/api/batch": api_batch, "/api/odluka": api_odluka,
                "/api/alias": api_alias, "/api/llm": api_llm, "/api/proizvodi": api_proizvodi}
        funkcija = rute.get(urlparse(self.path).path)
        if not funkcija:
            return self.send_error(404)
        try:
            self.posalji_json(funkcija(telo))
        except Exception as e:
            self.posalji_json({"greska": str(e)}, 500)


def main():
    brojevi = [a for a in sys.argv[1:] if a.isdigit()]
    port = int(brojevi[0]) if brojevi else PORT
    server = ThreadingHTTPServer(("127.0.0.1", port), Obrada)
    adresa = f"http://localhost:{port}"
    print(f"Demo radi na {adresa}  (Ctrl+C za kraj)")
    if "--bez-pregledaca" not in sys.argv:
        threading.Timer(0.8, lambda: webbrowser.open(adresa)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nKraj.")


if __name__ == "__main__":
    main()
