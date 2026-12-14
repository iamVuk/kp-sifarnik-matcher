# Dokumentacija: Šifarnik matcher

## 1. Koji problem rešava

Na sajtu za oglase prodavac piše naslov kako hoće:

```
folcvagen golf 7 1.6tdi 2015 karavan
ГОЛФ 5 1.9 ТДИ 2006
prodajem golfa peticu 1.9 tdi 2005
pežo 206 1.4 hdi
```

Da bi pretraga, filteri i statistika radili, svaki oglas mora biti vezan za **tačnu stavku iz šifarnika** (marka → model → generacija → motor). Ručni unos je spor i skup, a potpuno automatska obrada bez kontrole pravi pogrešne kategorije.

Alat zato deli posao: **automatski rešava ono u šta je siguran, a ostalo šalje čoveku, sa objašnjenjem zašto**. Iz odluka koje čovek donese šifarnik postaje bolji.

---

## 2. Kako radi, korak po korak

Prepoznavanje se dešava u funkciji `prepoznaj()` u `sifarnik/matcher.py`. Ulaz je jedan naslov, izlaz je objekat `Rezultat` sa poljima: marka, model, generacija, motor, ocene, status, razlozi i kandidati.

### Korak 1: čišćenje teksta (`normalizacija.py`)

Pre bilo kakvog poređenja svaki naslov se dovodi u isti oblik:

| Ulaz | Posle čišćenja |
|---|---|
| `ПРОДАЈЕМ Golf-7 1,6TDI Škoda?` | `prodajem golf 7 1.6 tdi skoda` |
| `Mercedes C-220 CDI` | `mercedes c 220 cdi` |

Ćirilica prelazi u latinicu, slova postaju mala i bez kvačica, zarez u broju postaje tačka, `1.6tdi` se razdvaja u `1.6 tdi`, a `golf7` u `golf 7`. Isto pravilo se primenjuje i na šifarnik.

Zatim se prave **n-grami**: spojevi 1, 2 i 3 susedne reči bez razmaka. Tako `c 220 cdi`, `c220cdi` i `c-220-cdi` postaju isto (`c220cdi`), pa rezultat ne zavisi od toga gde je stavljen razmak.

### Korak 2: podaci koji ne zavise od šifarnika (pravila)

- **godište**: četvorocifren broj od 1970. do tekuće godine, ispred kojeg nije „reg” ili „do” (da „reg do 2027” ne postane godište) (`nadji_godiste`)
- **zapremina**: broj oblika X.X između 0.6 i 6.5 (`nadji_zapreminu`)
- **gorivo**: reči kao `tdi, cdi, hdi, dizel` ili `tsi, benzin, plin` (skupovi `DIZEL`, `BENZIN`)
- **karoserija**: `karavan, kombi, hecbek, limuzina...`

### Korak 3: marka

Svaka marka u šifarniku ima listu **aliasa**, tj. načina na koje ljudi pišu ime: `vw, volkswagen, volkswagon, folksvagen`. Alat prvo traži tačno poklapanje u rečniku. Ako ga nema, pokušava **približno poklapanje** (biblioteka `difflib` iz standardnog Pythona): `folcvagen` je 84% sličan `folksvagen`, pa se prihvata, ali sa nižom ocenom. Približno se proveravaju samo reči od 5 i više slova, da `onda` ne bi postala `honda`.

### Korak 4: model

Kao i marka, model se traži preko aliasa (`golf, golfa, golfic`), uz nekoliko pravila:

- **Broj kao model** (`206`, `307`, `500`, `101`) prihvata se samo ako je marka prepoznata, jer je „307” sam po sebi možda kilometraža. Zato „pežo 206” ide na proveru.
- **Regex za BMW i Mercedes**: `320d` znači BMW Serija 3, a `c 220` Mercedes C klasa. Ta pravila su upisana u kolonu `regex` u `modeli.csv`.
- **Padeži**: `golfa`, `polu`, `yugu` se prepoznaju skidanjem nastavka.
- Ako dva modela podjednako odgovaraju (npr. „golfa peticu” = Golf ili BMW Serija 5 zvana „petica”), ocena se smanjuje i stavka ide na proveru.

### Korak 5: generacija

„Golf” nije dovoljno, jer su Golf 5 i Golf 7 različiti automobili.

1. Ako je oznaka napisana (`golf 7`, `e90`, `b6`, `w204`, `mk7`): sigurno (100%). Oznake sa slovom i brojem (`e90`) važe bilo gde u naslovu, a kratke (`7`, `vii`) samo odmah posle modela, da „7 sedišta” ne bi postalo Golf 7.
2. Ako model ima samo jednu generaciju: 95%.
3. Ako je godište u rasponu tačno jedne generacije: 90%.
4. Ako se generacije preklapaju (Octavia 1 se pravila do 2010, Octavia 2 od 2004): presuđuje motor, ako ga ima samo jedna od njih (85%). U suprotnom stavka ide na proveru sa obe generacije kao kandidatima.
5. Ako nema ni oznake ni godišta: alat ne pogađa, nego šalje na proveru.

Ako se oznaka i godište ne slažu (`Golf 5 vrata 2015`: piše „5”, a 2015. je Golf 7), to se navodi kao razlog za proveru.

### Korak 6: motor

Motor se traži među motorima te generacije: pun naziv (`1.6 TDI`), oznaka (`tdi`, `c220cdi`, `multijet`) ili zapremina i gorivo. Duže poklapanje pobeđuje (`c 200 cdi` je jače od `c 200`). Ako zapremina postoji, a takav motor ne postoji za tu generaciju, to je razlog za proveru: greška je u oglasu ili šifarnik nije potpun.

### Korak 7: ocena i odluka

Svaki nivo dobija ocenu od 0 do 1. Ukupna ocena je ponderisan zbir (model i generacija nose najviše). Statusi su:

- **AUTOMATSKI**: nema nijednog razloga za sumnju, a marka i model imaju ocenu bar 0,85 (`PRAG_AUTOMATSKI`)
- **PROVERA**: postoji bar jedan razlog (upisan u polje `razlozi`, vidljiv čoveku)
- **NEPREPOZNATO**: model nije nađen, a čovek dobija najbliže kandidate

Alat radije šalje na proveru nego da pogodi pogrešno, jer je pogrešna kategorija skuplja od jedne ručne provere.

---

## 3. Šifarnik i baza (`sifarnik.py`)

Šifarnik automobila je u četiri CSV fajla u `podaci/sifarnik/`, pa se može održavati u Excelu ili Google Sheets bez programiranja:

| Fajl | Sadržaj | Primer reda |
|---|---|---|
| `marke.csv` | marka i aliasi | `Volkswagen, vw\|volkswagen\|folksvagen` |
| `modeli.csv` | model, aliasi, regex, „samo uz marku” | `Peugeot, 206, 206, , da` |
| `generacije.csv` | generacija, godine, oznake, motori | `Volkswagen, Golf, 7, 2012, 2019, 7\|vii\|mk7, 1.6 TDI\|2.0 TDI...` |
| `motori.csv` | motor, zapremina, gorivo, oznake | `Volkswagen, 1.9 TDI, 1.9, dizel, tdi` |

Pri pokretanju se od CSV fajlova pravi **SQLite baza** (`podaci/sifarnik.db`) sa normalizovanim tabelama: `marke`, `modeli`, `generacije`, `motori`, tabele aliasa i veza `generacija_motori` (više-prema-više). Iz baze se sve učitava u memoriju, u objekte i rečnike, pa je prepoznavanje brzo (400 naslova za oko desetinku sekunde).

Aliasi dodati kroz ručnu proveru idu u poseban fajl `aliasi_dodatni.csv`, a u bazi su označeni sa `izvor = 'dodat'`, tako da se vidi šta je ručno dodato.

---

## 4. Kako je provereno da radi

**Dva skupa sa poznatim odgovorima:**

1. `zlatni_uzorak.csv`: 70 naslova sa unapred upisanim tačnim odgovorima. Namerno sadrži i teške slučajeve: automobile kojih nema u šifarniku (Tesla, Lada, Toyota Auris), oglas za gume, „C4 Picasso”, „pežo”, „Golf 5 vrata 2015”.
2. `oglasi_test.csv`: 400 izmišljenih naslova sa namernim greškama (pogrešno napisane marke, padeži, ćirilica, velika slova, višak reči). Pravi ih `skripte/generisi_oglase.py`. Pošto su napravljeni iz istog šifarnika, ovaj skup je lakši i služi za hvatanje regresija, a zlatni uzorak je bolji pokazatelj.

**Mere (`kvalitet.py`, funkcija `oceni_tacnost`):**

- **Preciznost**: od onoga što je alat ponudio, koliko je tačno („da li greši?”)
- **Odziv**: od onoga što je trebalo naći, koliko je našao („da li propušta?”)
- **Tačnost automatskih**: od naslova koji su prošli bez čoveka, koliko je potpuno tačno (marka, model i generacija tačni, motor tačan ili prazan). Ovo je najvažnija mera, jer te naslove niko ne pregleda ponovo.

**Rezultati:**

| | Zlatni uzorak (70) | Test skup (400) |
|---|---|---|
| Automatski | 59 (84%) | 296 (74%) |
| Od toga potpuno tačno | 58 (98,3%) | 296 (100%) |
| Preciznost marke / modela / generacije / motora | 100% / 98,5% / 96,8% / 98,2% | 100% / 100% / 97,4% / 98,6% |

**Automatski testovi** (`tests/`, 26 testova, `python -m pytest`): čišćenje teksta, godište i zapremina, tipični naslovi, „broj bez marke ne sme da prođe”, učenje novog aliasa, računanje preciznosti i odziva, čuvar regresije (test pada ako tačnost na zlatnom uzorku padne ispod 95%) i 8 testova za primer sa slike iz KP oglasa (odeljak 8).

**Ručna provera rezultata:** `python skripte/uzorak_za_proveru.py` pravi CSV sa 30 nasumičnih rezultata i praznom kolonom „tacno (da/ne)”, koja se popunjava u Excelu.

---

## 5. Kvalitet šifarnika i AI pomoć

### Provere šifarnika (`kvalitet.py`)

**SQL provere** (`proveri_sifarnik`), na primer:
- isti alias vodi na modele različitih marki (dvosmislen)
- generacija bez ijednog motora
- godina početka posle godine kraja
- generacije istog modela koje se preklapaju (tu godište samo ne odlučuje)

**Predlozi novih aliasa iz podataka** (`predlozi_aliasa`):
- reči prepoznate samo približno (`tojota` ~ `toyota`) postaju predlog za tačan alias
- nepoznate reči koje se često javljaju uz modele jedne marke (`pezo` uz 206, 307, 308) postaju predlog aliasa za tu marku

Čovek prihvata ili odbija predlog, ništa se ne dodaje samo od sebe. Primeri dodatnih SQL upita su u `sql/upiti.sql` (pokreće ih `python skripte/sql.py`).

### Opciona AI pomoć (`llm.py`)

Podrazumevano je isključena i ceo alat radi bez nje. Kada se uključi, u redu za proveru se pojavljuje dugme „AI predlog”.

**AI ne izmišlja odgovor**: dobija samo kandidate koje je alat već našao u šifarniku i bira jednog ili „nijedan”. Kod proverava da je izbor sa liste, a konačnu odluku donosi čovek. Zato AI ne može da ubaci model koji ne postoji u šifarniku.

Uključivanje:

```bash
pip install anthropic
export ANTHROPIC_API_KEY=...          # ključ sa Anthropic konzole
export KP_LLM_MODEL=<naziv modela>    # naziv modela iz Anthropic dokumentacije
python app.py
```

---

## 6. Ograničenja

- Šifarnik je sastavljen iz opšteg znanja o modelima koji se često prodaju u Srbiji (21 marka, 60 modela, 164 generacije). Nije zvanični katalog i neke godine ili motori mogu biti približni.
- Naslovi su izmišljeni, ništa nije preuzeto sa sajtova za oglase. Na pravim podacima prvi korak bi bio da se izdvoji uzorak, ručno označi i izmeri na isti način.
- „C4 Picasso” prolazi pogrešno kao C4, jer Picasso kao poseban model nije u šifarniku.
- „Golf 5 vrata 2015”: alat vidi „5” kao Golf 5, ali primećuje da godište ne odgovara i šalje na proveru. Ne zna da je „5 vrata” broj vrata.
- Zlatni uzorak od 70 naslova je mali. Za ozbiljnu ocenu potrebno je nekoliko stotina pravih oglasa.

---

## 7. Rečnik pojmova (Python i Java)

| Python | Java |
|---|---|
| `@dataclass class Rezultat` | klasa sa poljima, konstruktorom i getterima |
| `dict` (`{"vw": marka}`) | `HashMap<String, Marka>` |
| `list` | `ArrayList` |
| `set` | `HashSet` |
| `def f(x: str) -> int:` | `int f(String x)` (tipovi su samo napomena) |
| `[m.naziv for m in modeli]` | `modeli.stream().map(m -> m.naziv).toList()` |
| `with open(...) as f:` | try-with-resources |
| `sqlite3` | JDBC, uz bazu u jednom fajlu, bez servera |

---

## 8. Primer sa slike iz KP oglasa

Oglas pita: „Koliko ovde ima različitih proizvoda?” i daje 10 zapisa iz četiri kategorije: auto, telefoni, gume, patike. Zadatak je isti kao kod šifarnika automobila, samo širi: različito napisane stvari svesti na isti proizvod, a ne spojiti ono što nije isto.

### Izlaz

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

Isto se vidi u veb aplikaciji, na kartici **5. Koliko proizvoda?** (dugme „Primer sa slike iz KP oglasa”).

### Delovi koda

| Fajl | Uloga |
|---|---|
| `podaci/sifarnik/proizvodi_marke.csv` | marke telefona, guma i patika sa aliasima. „tiger” je namerno alias i za Tigar (gume) i za Onitsuka Tiger (patike) |
| `podaci/sifarnik/proizvodi.csv` | modeli sa aliasima i fabričkim kodovima: Galaxy S23 = SM-S911B, Galaxy S23 Ultra = SM-S918B |
| `podaci/sifarnik/zamene_reci.csv` | kako ljudi pišu reč → kako piše u šifarniku: ajfon → iphone, maks → max, najk → nike, ermaks → air max |
| `sifarnik/normalizacija.py` | funkcija `normalizuj_zapis`: „iPhone13ProMax” → „iphone 13 pro max”. Automobili je ne koriste |
| `sifarnik/proizvodi.py` | prepoznavanje proizvoda i grupisanje cele liste |
| `skripte/koliko_proizvoda.py` | isto iz komandne linije: lista sa slike, argumenti ili `--fajl` |
| `app.py` i `static/` | kartica 5 i ruta `/api/proizvodi` |
| `tests/test_proizvodi.py` | 8 testova za ovih 10 zapisa |

### Kako odlučuje za jedan zapis

1. Prvo se pita matcher za automobile. „Stojadin” i „Zastava 101” su tu oba Zastava 101, sigurno.
2. Za proizvode se tekst čisti i menjaju se reči: „najk ermaks” → „nike air max”, „Ajfon 13 pro maks” → „iphone 13 pro max”.
3. **Fabrički kod** je najjači dokaz. Poredi se bez crtica i razlike velikih i malih slova: SM-S911B, sm-s911b i SMS911B su isto.
4. **Pun naziv modela**: ako se poklapaju dva naziva, duži pobeđuje. „Galaxy S23 Ultra” sadrži i „Galaxy S23”, ali se računa samo Ultra.
5. **Započet, ali nedovršen naziv**: „nike air max” je početak naziva „Air Max 90”, ali broj nedostaje. Zapis ide na proveru sa predlogom.
6. **Samo brend**: „Tiger” postoji u dve kategorije, pa je potrebna kategorija oglasa. Ako je kategorija data (`Tiger | gume`), alat predlaže Tigar, ali i dalje ne spaja, jer nema modela.

Na kraju se sigurni zapisi grupišu po nazivu proizvoda, redom kojim su se prvi put pojavili.

### Zašto je odgovor „6, a najviše 8”

Šest proizvoda je sigurno. „najk ermaks” je možda isti kao Nike Air Max 90, a možda neki drugi Air Max. „Tiger” je možda guma, a možda patike. Zato odgovor nije jedan broj, nego „sigurno 6, a 2 zapisa traže čoveka”. Spajanje na silu dalo bi jedan broj, ali bi greška otišla u šifarnik.
