"""
Provera kvaliteta, u tri dela:

1. oceni_tacnost()   - koliko je matcher tačan na skupu naslova sa poznatim odgovorom
2. predlozi_aliasa() - iz neprepoznatih/nesigurnih naslova predlaže šta da se doda u šifarnik
3. proveri_sifarnik()- traži greške u samom šifarniku (duplirani aliasi, rupe, preklapanja)

Pojmovi (objašnjeno i u DOKUMENTACIJA.md):
  preciznost = od onoga što je alat ponudio, koliko je tačno     (da li alat greši?)
  odziv      = od onoga što je trebalo naći, koliko je našao     (da li alat propušta?)
"""
from __future__ import annotations

import sqlite3
from collections import Counter, defaultdict

from .matcher import BENZIN, DIZEL, HIBRID, KAROSERIJA, STOP_RECI, Matcher, Rezultat
from .normalizacija import normalizuj
from .sifarnik import BAZA, Sifarnik

NIVOI = [("marka", "tacna_marka"), ("model", "tacan_model"),
         ("generacija", "tacna_generacija"), ("motor", "tacan_motor")]


def oceni_tacnost(rezultati: list[Rezultat], istina: list[dict]) -> dict:
    """Poredi rezultate matchera sa tačnim odgovorima, nivo po nivo."""
    izvestaj = {"ukupno": len(rezultati), "nivoi": {}, "greske": []}
    for nivo, kolona in NIVOI:
        ponudjeno = tacno_ponudjeno = trebalo = nadjeno = 0
        for r, t in zip(rezultati, istina):
            predvidjeno = (getattr(r, nivo) or "").strip()
            tacno = (t.get(kolona) or "").strip()
            if predvidjeno:
                ponudjeno += 1
                if predvidjeno == tacno:
                    tacno_ponudjeno += 1
            if tacno:
                trebalo += 1
                if predvidjeno == tacno:
                    nadjeno += 1
        izvestaj["nivoi"][nivo] = {
            "preciznost": round(tacno_ponudjeno / ponudjeno, 3) if ponudjeno else None,
            "odziv": round(nadjeno / trebalo, 3) if trebalo else None,
            "ponudjeno": ponudjeno, "tacno_ponudjeno": tacno_ponudjeno,
            "trebalo": trebalo, "nadjeno": nadjeno,
        }

    # Najvažnije pitanje: ono što ide AUTOMATSKI (bez čoveka), koliko je potpuno tačno?
    auto = [(r, t) for r, t in zip(rezultati, istina) if r.status == "AUTOMATSKI"]
    potpuno_tacnih = 0
    for r, t in auto:
        if _ceo_red_tacan(r, t):
            potpuno_tacnih += 1
    izvestaj["automatski"] = {
        "broj": len(auto),
        "udeo": round(len(auto) / len(rezultati), 3) if rezultati else 0,
        "potpuno_tacnih": potpuno_tacnih,
        "tacnost": round(potpuno_tacnih / len(auto), 3) if auto else None,
    }
    izvestaj["statusi"] = dict(Counter(r.status for r in rezultati))

    for r, t in zip(rezultati, istina):
        if r.status == "AUTOMATSKI" and not _ceo_red_tacan(r, t):
            izvestaj["greske"].append({"naslov": r.naslov, "vrsta": "pogrešno, a prošlo automatski",
                                       "dobijeno": _kratko(r), "tacno": _kratko_istina(t)})
        elif r.status != "AUTOMATSKI" and (r.model or "") != (t.get("tacan_model") or ""):
            izvestaj["greske"].append({"naslov": r.naslov, "vrsta": "model propušten (otišlo na proveru)",
                                       "dobijeno": _kratko(r), "tacno": _kratko_istina(t)})
    return izvestaj


def _ceo_red_tacan(r: Rezultat, t: dict) -> bool:
    """Marka, model i generacija moraju biti tačni; motor tačan ili ostavljen prazan."""
    if (r.marka or "") != (t.get("tacna_marka") or ""):
        return False
    if (r.model or "") != (t.get("tacan_model") or ""):
        return False
    if (r.generacija or "") != (t.get("tacna_generacija") or ""):
        return False
    if r.motor and r.motor != (t.get("tacan_motor") or ""):
        return False
    return True


def _kratko(r: Rezultat) -> str:
    return " | ".join(x or "-" for x in (r.marka, r.model, r.generacija, r.motor))


def _kratko_istina(t: dict) -> str:
    return " | ".join(t.get(k) or "-" for k in ("tacna_marka", "tacan_model", "tacna_generacija", "tacan_motor"))


def predlozi_aliasa(rezultati: list[Rezultat], matcher: Matcher) -> list[dict]:
    """
    Održavanje šifarnika iz stvarnih podataka:
    a) reči koje su prepoznate samo PRIBLIŽNO (npr. "folcvagen" ~ "volkswagen") ->
       predlog da se dodaju kao tačan alias (brže i sigurnije sledeći put)
    b) nepoznate reči u neprepoznatim naslovima koje se često javljaju uz modele
       jedne marke (npr. "pezo" uz 206/307/308) -> predlog aliasa za tu marku
    """
    s: Sifarnik = matcher.s
    predlozi = []

    # a) približni pogoci
    brojac = Counter()
    primeri = {}
    for r in rezultati:
        for rec, alias, marka, model, slicnost in r.fuzzy_pogoci:
            kljuc = (rec, marka, model)
            brojac[kljuc] += 1
            primeri.setdefault(kljuc, (r.naslov, alias, slicnost))
    for (rec, marka, model), broj in brojac.most_common():
        naslov, alias, slicnost = primeri[(rec, marka, model)]
        cilj = f"{marka} {model}".strip()
        predlozi.append({
            "alias": rec, "marka": marka, "model": model, "broj": broj, "slicnost": slicnost,
            "vrsta": "približno poklapanje",
            "obrazlozenje": f"\"{rec}\" je {broj}x prepoznato približno kao \"{alias}\" ({cilj}); "
                            f"kao tačan alias biće sigurno i brže",
            "primer": naslov,
        })

    # b) nepoznate reči koje idu uz modele jedne marke
    uz_marku = defaultdict(Counter)
    primer_reci = {}
    for r in rezultati:
        if r.status == "AUTOMATSKI":
            continue
        tokeni = normalizuj(r.naslov).split()
        # koje marke "nagoveštavaju" reči iz naslova (i brojevi modela kao 206)
        marke_u_naslovu = set()
        for t in tokeni:
            for m in s.model_po_aliasu.get(t, []):
                marke_u_naslovu.add(m.marka)
        for t in tokeni:
            if (t.isalpha() and len(t) >= 3 and t not in STOP_RECI and t not in s.marka_po_aliasu
                    and t not in s.model_po_aliasu):
                for mk in marke_u_naslovu:
                    uz_marku[t][mk] += 1
                    primer_reci.setdefault(t, r.naslov)
    poznate = poznate_reci(s)
    for rec in list(uz_marku):
        if rec in poznate:
            del uz_marku[rec]
    vec_predlozeno = {p["alias"] for p in predlozi}
    for rec, marke in uz_marku.items():
        marka, broj = marke.most_common(1)[0]
        ukupno = sum(marke.values())
        if broj >= 2 and broj / ukupno >= 0.8 and rec not in vec_predlozeno:
            predlozi.append({
                "alias": rec, "marka": marka, "model": "", "broj": broj, "slicnost": None,
                "vrsta": "nepoznata reč uz modele jedne marke",
                "obrazlozenje": f"\"{rec}\" se {broj}x javlja uz modele marke {marka}, a nije u šifarniku",
                "primer": primer_reci[rec],
            })
    predlozi.sort(key=lambda p: -p["broj"])
    return predlozi


def poznate_reci(s: Sifarnik) -> set[str]:
    """Reči koje već znamo (delovi motora, karoserije, aliasa) - one nisu kandidati za novi alias."""
    poznate = set(DIZEL) | set(BENZIN) | set(HIBRID) | set(STOP_RECI)
    for reci in KAROSERIJA.values():
        for r_ in reci:
            poznate.update(r_.split())
    for m in s.modeli:
        for a in m.aliasi:
            poznate.update(a.split())
    for mk in s.marke:
        for a in mk.aliasi:
            poznate.update(a.split())
    for g in s.generacije:
        for mo in g.motori:
            for o in mo.oznake:
                poznate.update(o.split())
    return poznate


def proveri_sifarnik(baza=BAZA) -> list[dict]:
    """Provere nad samim šifarnikom, pisane kao SQL upiti nad SQLite bazom."""
    con = sqlite3.connect(baza)
    nalazi = []

    def dodaj(vrsta, ozbiljnost, sql):
        for red in con.execute(sql):
            nalazi.append({"vrsta": vrsta, "ozbiljnost": ozbiljnost, "detalj": " | ".join(str(x) for x in red)})

    dodaj("Isti alias vodi na modele RAZLIČITIH marki", "upozorenje", """
        SELECT a.alias, GROUP_CONCAT(DISTINCT ma.naziv || ' ' || mo.naziv)
        FROM model_aliasi a JOIN modeli mo ON mo.id = a.model_id JOIN marke ma ON ma.id = mo.marka_id
        GROUP BY a.alias HAVING COUNT(DISTINCT ma.id) > 1""")
    dodaj("Isti alias vodi na više marki", "greška", """
        SELECT a.alias, GROUP_CONCAT(DISTINCT m.naziv) FROM marka_aliasi a JOIN marke m ON m.id = a.marka_id
        GROUP BY a.alias HAVING COUNT(DISTINCT m.id) > 1""")
    dodaj("Generacija bez ijednog motora", "greška", """
        SELECT ma.naziv, mo.naziv, g.naziv FROM generacije g
        JOIN modeli mo ON mo.id = g.model_id JOIN marke ma ON ma.id = mo.marka_id
        WHERE g.id NOT IN (SELECT generacija_id FROM generacija_motori)""")
    dodaj("Godina početka posle godine kraja", "greška", """
        SELECT ma.naziv, mo.naziv, g.naziv, g.od, g.do FROM generacije g
        JOIN modeli mo ON mo.id = g.model_id JOIN marke ma ON ma.id = mo.marka_id WHERE g.od > g.do""")
    dodaj("Model bez generacija", "greška", """
        SELECT ma.naziv, mo.naziv FROM modeli mo JOIN marke ma ON ma.id = mo.marka_id
        WHERE mo.id NOT IN (SELECT model_id FROM generacije)""")
    dodaj("Motor koji nijedna generacija ne koristi", "info", """
        SELECT ma.naziv, mo.naziv FROM motori mo JOIN marke ma ON ma.id = mo.marka_id
        WHERE mo.id NOT IN (SELECT motor_id FROM generacija_motori)""")
    dodaj("Generacije istog modela se preklapaju (godište samo ne odlučuje)", "info", """
        SELECT ma.naziv, mo.naziv, g1.naziv || ' (' || g1.od || '-' || g1.do || ')',
               g2.naziv || ' (' || g2.od || '-' || g2.do || ')', MIN(g1.do, g2.do) - MAX(g1.od, g2.od) + 1 || ' god.'
        FROM generacije g1 JOIN generacije g2 ON g1.model_id = g2.model_id AND g1.id < g2.id
        JOIN modeli mo ON mo.id = g1.model_id JOIN marke ma ON ma.id = mo.marka_id
        WHERE g1.od < g2.do AND g2.od < g1.do AND MIN(g1.do, g2.do) - MAX(g1.od, g2.od) >= 1""")
    con.close()
    return nalazi


def statistika_sifarnika(baza=BAZA) -> dict:
    con = sqlite3.connect(baza)
    st = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
          for t in ("marke", "modeli", "generacije", "motori", "model_aliasi", "marka_aliasi")}
    con.close()
    return st
