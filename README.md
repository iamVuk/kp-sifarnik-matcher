# Šifarnik matcher

Alat koji iz slobodno napisanog naslova oglasa za auto prepoznaje **tačnu stavku iz šifarnika**: marku, model, generaciju i motor, uz ocenu koliko je siguran. Ono u šta je siguran ide automatski, a ostalo ide u red za ručnu proveru, gde čovek odluči i po potrebi jednim klikom dopuni šifarnik.

**Živa verzija, radi u pregledaču bez instalacije:** https://iamvuk.github.io/kp-sifarnik-matcher/

```
"folcvagen golf 7 1.6tdi 2015 karavan"
  -> Volkswagen · Golf · Golf 7 (2012–2019) · 1.6 TDI · karavan · sigurnost 99% · AUTOMATSKI

"pežo 206 1.4 hdi"
  -> NEPREPOZNATO · "206 postoji, ali bez prepoznate marke" · kandidat: Peugeot 206 -> ručna provera
```

## Pokretanje

Treba samo Python 3.10 ili noviji. Ne instalira se ništa.

```bash
python app.py
```

Otvori se pregledač na http://localhost:8765 sa pet kartica:

1. **Postavi oglas**: kucaš naslov, a ispod se odmah pojavljuju tačne varijante iz šifarnika (kao u formi za postavljanje oglasa).
2. **Obrada CSV-a**: obradi ceo fajl odjednom, pokaže koliko je prošlo automatski i, ako fajl ima tačne odgovore, izmeri tačnost.
3. **Ručna provera**: sve nesigurno, sa razlozima i kandidatima; potvrda ili ispravka, i učenje novih reči (npr. „pezo” = Peugeot).
4. **Kvalitet šifarnika**: SQL provere nad šifarnikom (dupli aliasi, rupe, preklapanja) i predlozi novih aliasa iz podataka.
5. **Koliko proizvoda?**: nalepiš listu zapisa (auto, telefoni, gume, patike) i dobiješ različite proizvode, plus zapise za ručnu proveru sa razlogom.

Ostale komande:

```bash
python skripte/oceni.py              # izveštaj o tačnosti -> izvestaji/izvestaj_tacnosti.md
python skripte/koliko_proizvoda.py   # "Koliko ima različitih proizvoda?" za listu sa slike iz KP oglasa
python skripte/uzorak_za_proveru.py  # 30 nasumičnih rezultata za ručnu proveru u Excelu
python skripte/sql.py                # primeri SQL upita iz sql/upiti.sql
python skripte/resetuj_demo.py       # vrati demo na početno stanje (briše naučene aliase i odluke)
pip install pytest && python -m pytest   # 26 automatskih testova
```

## Rezultati

| Skup | Automatski | Od toga potpuno tačno |
|---|---|---|
| Ručno proveren uzorak, 70 naslova | 59 (84%) | 58 (98,3%) |
| Test skup, 400 izmišljenih naslova | 296 (74%) | 296 (100%) |

Jedina automatska greška na ručnom uzorku je „Citroen C4 Picasso”: Picassa nema u šifarniku, pa ga je alat proglasio za običan C4. Test skup je generisan iz istog šifarnika, pa je ručni uzorak pošteniji pokazatelj. Detalji su u [DOKUMENTACIJA.md](DOKUMENTACIJA.md).

## Primer sa slike iz KP oglasa

Pitanje iz oglasa: „Koliko ovde ima različitih proizvoda?” za 10 zapisa (lista je u `podaci/primer_sa_slike.txt`).

```
python skripte/koliko_proizvoda.py

Zapisa: 10
Sigurnih proizvoda: 6   Za ručnu proveru: 2

SIGURNI PROIZVODI (6)
  1. Zastava 101 [automobili] <- Stojadin, Zastava 101
  2. Tigar Winter 1 [gume] <- Tigar Winter 1
  3. Samsung Galaxy S23 [telefoni] <- SM-S911B
  4. Samsung Galaxy S23 Ultra [telefoni] <- Galaxy S23 Ultra
  5. Apple iPhone 13 Pro Max [telefoni] <- Ajfon 13 pro maks, iPhone13ProMax
  6. Nike Air Max 90 [patike] <- Nike Air Max 90

ZA RUČNU PROVERU (2)
  - "najk ermaks": Nike Air Max, ali bez broja modela ne zna se da li je Air Max 90
  - "Tiger": može biti Tigar (gume) ili Onitsuka Tiger (patike); samo brend bez modela; treba kategorija oglasa

Odgovor: sigurno 6 različitih proizvoda; sa nesigurnim zapisima ukupno između 6 i 8.
```

Spaja se samo ono za šta je alat siguran. „Tiger” je samo brend i postoji u dve kategorije, a „najk ermaks” nema broj modela, pa oba idu čoveku. SM-S911B je fabrički kod za Galaxy S23, a Ultra ima svoj kod (SM-S918B), pa se ta dva nikad ne spajaju. Sa kategorijom (`Tiger | gume` ili `--kategorija gume`) alat predloži Tigar, ali zapis i dalje ide na proveru jer nema model.

## Struktura

```
app.py                     demo (web server iz standardne biblioteke) 
static/                    izgled demoa (HTML, CSS, JavaScript)
docs/                      živa verzija za GitHub Pages (isti Python kod, pokreće se u pregledaču)
sifarnik/
  normalizacija.py         čišćenje teksta: ćirilica, dijakritika, "1,6tdi" -> "1.6 tdi"
  sifarnik.py              CSV -> SQLite baza -> objekti u memoriji
  matcher.py               prepoznavanje i ocena sigurnosti
  kvalitet.py              merenje tačnosti, predlozi aliasa, provere šifarnika
  proizvodi.py             telefoni, gume, patike i grupisanje zapisa u proizvode
  llm.py                   opciona AI pomoć (isključena dok se ne podesi ključ)
podaci/sifarnik/*.csv      šifarnik: marke, modeli, generacije, motori (menja se u Excelu)
                           + proizvodi_marke.csv, proizvodi.csv, zamene_reci.csv
podaci/primer_sa_slike.txt 10 zapisa sa slike iz KP oglasa
podaci/oglasi_test.csv     400 izmišljenih "prljavih" naslova sa tačnim odgovorima
podaci/zlatni_uzorak.csv   70 naslova sa ručno upisanim tačnim odgovorima
sql/upiti.sql              primeri SQL upita
skripte/napravi_web.py     kopira sifarnik/ i šifarnike u docs/py/ (pokreni posle izmene koda ili CSV-a)
tests/                     pytest testovi
```

Šifarnik je sastavljen iz opšteg znanja o modelima koji se često prodaju u Srbiji, nije zvanični katalog. Naslovi oglasa su izmišljeni, ništa nije preuzeto sa sajtova za oglase.
