from sifarnik.normalizacija import kompaktno, normalizuj, u_latinicu


def test_cirilica_u_latinicu():
    assert u_latinicu("Пежо") == "Pežo"


def test_normalizacija_spaja_i_razdvaja_kako_treba():
    assert normalizuj("ПРОДАЈЕМ Golf-7 1,6TDI Škoda?") == "prodajem golf 7 1.6 tdi skoda"
    assert normalizuj("Mercedes C-220 CDI") == "mercedes c 220 cdi"


def test_kompaktno_brise_razmake():
    assert kompaktno("c 220 cdi") == "c220cdi"
