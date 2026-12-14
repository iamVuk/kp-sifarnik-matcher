"""
Normalizacija teksta: pre bilo kakvog poređenja, svaki naslov oglasa i svaki
alias iz šifarnika prevodimo u isti "čist" oblik.

Primer:  "ПРОДАЈЕМ Golf-7 1,6TDI Škoda?"  ->  "prodajem golf 7 1.6 tdi skoda"

Pravila (redom):
1. ćirilica -> latinica
2. mala slova
3. bez dijakritike (š->s, č->c, ć->c, ž->z, đ->dj)
4. zarez u broju postaje tačka (1,6 -> 1.6), ostale tačke i znakovi postaju razmak
5. razdvajamo spojene reči i brojeve: "1.6tdi" -> "1.6 tdi", "golf7" -> "golf 7",
   ali NE diramo kratke oznake kao "a4", "e90", "320d", "mk7"
"""
import re
import unicodedata

# Ćirilica -> latinica (srpska azbuka)
_CIR = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "ђ": "đ", "е": "e", "ж": "ž",
    "з": "z", "и": "i", "ј": "j", "к": "k", "л": "l", "љ": "lj", "м": "m", "н": "n",
    "њ": "nj", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "ћ": "ć", "у": "u",
    "ф": "f", "х": "h", "ц": "c", "ч": "č", "џ": "dž", "ш": "š",
}

# Srpska slova sa kvačicama -> osnovna slova
_DIJAKRITIKA = {"š": "s", "č": "c", "ć": "c", "ž": "z", "đ": "dj"}


def u_latinicu(tekst: str) -> str:
    """Prevodi ćirilična slova u latinicu, ostalo ostavlja kako jeste."""
    rezultat = []
    for slovo in tekst:
        malo = slovo.lower()
        if malo in _CIR:
            latinica = _CIR[malo]
            rezultat.append(latinica.upper() if slovo.isupper() else latinica)
        else:
            rezultat.append(slovo)
    return "".join(rezultat)


def ukloni_dijakritiku(tekst: str) -> str:
    """š->s, č->c, ć->c, ž->z, đ->dj, a za strana slova (ë, ò...) skida akcente."""
    for sa, bez in _DIJAKRITIKA.items():
        tekst = tekst.replace(sa, bez)
    # NFKD rastavi "ë" na "e" + znak akcenta, pa akcenat izbacimo
    rastavljeno = unicodedata.normalize("NFKD", tekst)
    return "".join(z for z in rastavljeno if not unicodedata.combining(z))


def normalizuj(tekst: str) -> str:
    """Glavna funkcija: vraća očišćen tekst u kom su reči razdvojene jednim razmakom."""
    if not tekst:
        return ""
    t = u_latinicu(str(tekst)).lower()
    t = ukloni_dijakritiku(t)
    t = t.replace("'", "").replace("’", "").replace("`", "")
    t = re.sub(r"(\d),(\d)", r"\1.\2", t)          # 1,6 -> 1.6
    t = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", t)       # tačka koja nije u broju -> razmak
    t = re.sub(r"[^a-z0-9.\s]", " ", t)             # crtice, zagrade, ! ... -> razmak
    t = re.sub(r"(\d\.\d{1,2})([a-z])", r"\1 \2", t)  # 1.6tdi -> 1.6 tdi, 3.0d -> 3.0 d
    t = re.sub(r"(\d)([a-z]{2,})", r"\1 \2", t)     # 2008god -> 2008 god
    t = re.sub(r"([a-z]{3,})(\d)", r"\1 \2", t)     # golf7 -> golf 7 (a4, e90 ostaju)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def kompaktno(tekst: str) -> str:
    """Normalizovan tekst bez razmaka: "c klasa" -> "cklasa". Koristi se kao ključ za poređenje."""
    return normalizuj(tekst).replace(" ", "")


def napravi_ngrame(tokeni: list[str], najvise: int = 3) -> dict[str, tuple[int, int]]:
    """
    Pravi rečnik svih spajanja 1, 2 ili 3 susedne reči, bez razmaka.
    Tako se "c 220 cdi", "c220 cdi" i "c220cdi" svi svode na isti ključ "c220cdi".
    Vrednost je (početak, kraj) pozicija reči, da znamo GDE u naslovu je nađeno.
    """
    ngrami: dict[str, tuple[int, int]] = {}
    for i in range(len(tokeni)):
        spojeno = ""
        for j in range(i, min(i + najvise, len(tokeni))):
            spojeno += tokeni[j]
            ngrami.setdefault(spojeno, (i, j + 1))  # pamtimo prvo pojavljivanje
    return ngrami


def razdvoji_spojene_reci(tekst: str) -> str:
    """
    Razdvaja reči spojene velikim slovom: "iPhone13ProMax" -> "iPhone13 Pro Max".
    Deli samo kad ispred velikog slova stoje bar dva mala slova, pa "iPhone" ostaje celo.
    Koristi se samo za proizvode (telefoni, gume, patike), automobili idu kao i pre.
    """
    return re.sub(r"(?<=[a-z]{2})(?=[A-Z])", " ", str(tekst or ""))


def normalizuj_zapis(tekst: str) -> str:
    """Isto kao normalizuj(), ali prvo razdvoji reči spojene velikim slovom.

    "iPhone13ProMax" -> "iphone 13 pro max",  "SM-S911B" -> "sm s911b"
    Znak "+" postaje reč "plus" ("S21+" -> "s21 plus"), jer je deo naziva modela.
    """
    return normalizuj(razdvoji_spojene_reci(tekst.replace("+", " plus ")))
