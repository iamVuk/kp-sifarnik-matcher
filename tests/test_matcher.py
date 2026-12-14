import pytest

from sifarnik.matcher import nadji_godiste, nadji_zapreminu


def test_godiste_i_zapremina():
    assert nadji_godiste("golf 7 1.6 tdi 2015".split()) == 2015
    assert nadji_zapreminu("golf 7 1.6 tdi 2015".split()) == 1.6


# (naslov, marka, generacija, motor, status) - tipični "prljavi" naslovi
SLUCAJEVI = [
    ("golf 7 1.6tdi 2015", "Volkswagen", "Golf 7", "1.6 TDI", "AUTOMATSKI"),
    ("folcvagen golf 7 1.6tdi 2015 karavan", "Volkswagen", "Golf 7", "1.6 TDI", "AUTOMATSKI"),
    ("ГОЛФ 5 1.9 ТДИ 2006", "Volkswagen", "Golf 5", "1.9 TDI", "AUTOMATSKI"),
    ("Mercedes-Benz C 200 CDI Avantgarde W204", "Mercedes-Benz", "C klasa W204", "C 200 CDI", "AUTOMATSKI"),
    ("FIAT GRANDE PUNTO 1.3 MJET 2009", "Fiat", "Punto Grande", "1.3 Multijet", "AUTOMATSKI"),
    ("stojadin 101", "Zastava", "101", None, "AUTOMATSKI"),
]


@pytest.mark.parametrize("naslov,marka,generacija,motor,status", SLUCAJEVI)
def test_tipicni_naslovi(m, naslov, marka, generacija, motor, status):
    r = m.prepoznaj(naslov)
    assert (r.marka, r.generacija, r.status) == (marka, generacija, status)
    if motor:
        assert r.motor == motor


def test_bez_godista_generacija_ostaje_otvorena(m):
    r = m.prepoznaj("Renault Clio 1.5 dci")
    assert r.model == "Clio" and r.generacija is None
    assert r.status == "PROVERA" and len(r.kandidati) >= 2


def test_broj_bez_marke_ne_prolazi_automatski(m):
    # "307" sam po sebi može biti bilo šta - ne sme da prođe bez čoveka
    r = m.prepoznaj("pezo 307 1.6 hdi")
    assert r.status == "NEPREPOZNATO"
    assert "Peugeot 307" in r.kandidati


def test_auto_kojeg_nema_u_sifarniku(m):
    assert m.prepoznaj("Tesla Model 3 2021").status == "NEPREPOZNATO"
    assert m.prepoznaj("Prodajem gume 205/55 R16 zimske").status == "NEPREPOZNATO"


def test_predlozi_dok_kucas(m):
    pocetak = m.predlozi("volkswagen go")["predlozi"]
    assert pocetak[0]["tekst"] == "Volkswagen Golf"
    varijante = m.predlozi("golf 7 1.6tdi 2015")["predlozi"]
    assert varijante[0]["tekst"].startswith("Volkswagen Golf 7")
