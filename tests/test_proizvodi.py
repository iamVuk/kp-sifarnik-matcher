"""Testovi za pitanje iz KP oglasa: "Koliko ovde ima različitih proizvoda?" (tačno 10 zapisa sa slike)."""
import pytest

from sifarnik.normalizacija import normalizuj_zapis
from sifarnik.proizvodi import SifarnikProizvoda, grupisi, prepoznaj_zapis

SA_SLIKE = ["Stojadin", "Tigar Winter 1", "SM-S911B", "najk ermaks", "Galaxy S23 Ultra",
            "Tiger", "Ajfon 13 pro maks", "Zastava 101", "iPhone13ProMax", "Nike Air Max 90"]


@pytest.fixture(scope="module")
def sp():
    return SifarnikProizvoda()


@pytest.fixture(scope="module")
def izv(m, sp):
    return grupisi(SA_SLIKE, m, sp)


def test_sest_sigurnih_grupa(izv):
    grupe = {g.proizvod: sorted(g.zapisi) for g in izv.grupe}
    assert grupe == {
        "Zastava 101": ["Stojadin", "Zastava 101"],
        "Apple iPhone 13 Pro Max": ["Ajfon 13 pro maks", "iPhone13ProMax"],
        "Samsung Galaxy S23": ["SM-S911B"],
        "Samsung Galaxy S23 Ultra": ["Galaxy S23 Ultra"],
        "Tigar Winter 1": ["Tigar Winter 1"],
        "Nike Air Max 90": ["Nike Air Max 90"],
    }


def test_dva_nesigurna_sa_razlogom(izv):
    nesigurni = {o.zapis: o.razlog for o in izv.za_proveru}
    assert set(nesigurni) == {"Tiger", "najk ermaks"}
    assert "Tigar (gume)" in nesigurni["Tiger"] and "Onitsuka Tiger (patike)" in nesigurni["Tiger"]
    assert "treba kategorija" in nesigurni["Tiger"]
    assert "Air Max 90" in nesigurni["najk ermaks"] and "bez broja modela" in nesigurni["najk ermaks"]
    assert (izv.najmanje, izv.najvise) == (6, 8)


def test_s911b_nije_ultra(m, sp):
    kod = prepoznaj_zapis("SM-S911B", m, sp)
    ultra = prepoznaj_zapis("Galaxy S23 Ultra", m, sp)
    assert kod.siguran and ultra.siguran
    assert kod.proizvod == "Samsung Galaxy S23"
    assert ultra.proizvod == "Samsung Galaxy S23 Ultra"
    assert kod.proizvod != ultra.proizvod
    # Ultra ima svoj kod u šifarniku, pa se i on prepoznaje kao Ultra
    assert prepoznaj_zapis("sm-s918b", m, sp).proizvod == "Samsung Galaxy S23 Ultra"


def test_tiger_bez_kategorije_je_dvosmislen(m, sp):
    o = prepoznaj_zapis("Tiger", m, sp)
    assert not o.siguran
    assert set(o.kandidati) == {"Tigar", "Onitsuka Tiger"}


def test_tiger_u_kategoriji_gume_predlaze_tigar_ali_ostaje_nesiguran(m, sp):
    o = prepoznaj_zapis("Tiger", m, sp, "gume")
    assert not o.siguran
    assert o.kandidati == ["Tigar"]
    assert "bez modela" in o.razlog


def test_fabricki_kod_bez_obzira_na_crtice_i_velika_slova(m, sp):
    for zapis in ["SM-S911B", "sm-s911b", "SMS911B", "sm s911b"]:
        assert prepoznaj_zapis(zapis, m, sp).proizvod == "Samsung Galaxy S23", zapis


def test_normalizacija_spojenih_reci():
    assert normalizuj_zapis("iPhone13ProMax") == "iphone 13 pro max"
    assert normalizuj_zapis("SM-S911B") == "sm s911b"


def test_zamene_reci(sp):
    assert sp.tokeni("Ajfon 13 pro maks") == ["iphone", "13", "pro", "max"]
    assert sp.tokeni("najk ermaks") == ["nike", "air", "max"]


def test_plus_u_nazivu_modela(m, sp):
    assert normalizuj_zapis("Galaxy S21+") == "galaxy s21 plus"
    assert prepoznaj_zapis("samsung s21+", m, sp).proizvod == "Samsung Galaxy S21+"
    assert prepoznaj_zapis("samsung s21", m, sp).proizvod == "Samsung Galaxy S21"


def test_svi_iphone_modeli_od_x(m, sp):
    assert prepoznaj_zapis("ajfon 12 mini", m, sp).proizvod == "Apple iPhone 12 mini"
    assert prepoznaj_zapis("iphone 13 pro", m, sp).proizvod == "Apple iPhone 13 Pro"
    assert prepoznaj_zapis("Ajfon 13 pro maks", m, sp).proizvod == "Apple iPhone 13 Pro Max"
    assert prepoznaj_zapis("iphone 10", m, sp).proizvod == "Apple iPhone X"
