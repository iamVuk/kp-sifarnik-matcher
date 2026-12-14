"""
OPCIONO: AI pomoć za stavke iz reda za ručnu proveru.

Podrazumevano je ISKLJUČENO i ceo alat radi bez ovoga.
Uključuje se samo ako su ispunjena sva tri uslova:
  1. instaliran je paket:          pip install anthropic
  2. postoji ključ:                 ANTHROPIC_API_KEY (ili prijava preko `ant auth login`)
  3. izabran je model:              KP_LLM_MODEL=<naziv modela iz Anthropic dokumentacije>

Važno pravilo dizajna: AI NE izmišlja odgovor. Dobija samo listu kandidata koje je
matcher već našao u šifarniku i bira jedan od njih (ili "nijedan"). Odgovor se proverava
u kodu: ako nije tačno jedan od ponuđenih kandidata, odbacuje se. Konačnu odluku
i dalje donosi čovek u redu za proveru.
"""
from __future__ import annotations

import json
import os

ZASTO_ISKLJUCEN = ("AI pomoć je isključena. Za uključivanje: pip install anthropic, "
                   "podesi ANTHROPIC_API_KEY i KP_LLM_MODEL (vidi DOKUMENTACIJA.md).")


def ukljucen() -> bool:
    if not os.environ.get("KP_LLM_MODEL"):
        return False
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False
    return True


def predlozi_izbor(naslov: str, kandidati: list[str]) -> dict:
    """Vrati {"izbor": <jedan od kandidata ili None>, "obrazlozenje": ...}."""
    if not ukljucen():
        return {"greska": ZASTO_ISKLJUCEN}
    if not kandidati:
        return {"izbor": None, "obrazlozenje": "Matcher nije našao kandidate, AI nema od čega da bira."}

    import anthropic

    opcije = kandidati + ["nijedan"]
    client = anthropic.Anthropic()
    odgovor = client.messages.create(
        model=os.environ["KP_LLM_MODEL"],
        max_tokens=1000,
        system=("Pomažeš pri razvrstavanju oglasa za automobile u šifarnik. "
                "Izaberi tačno jednu opciju sa liste. Ako naslov ne daje dovoljno podataka "
                "da budeš siguran, izaberi 'nijedan'. Obrazloženje napiši u jednoj rečenici na srpskom."),
        messages=[{"role": "user",
                   "content": f"Naslov oglasa: {naslov}\nOpcije: " + json.dumps(opcije, ensure_ascii=False)}],
        # Strukturisan izlaz: model mora da vrati JSON baš ovog oblika, a "izbor" mora biti sa liste.
        output_config={"format": {"type": "json_schema", "schema": {
            "type": "object",
            "properties": {"izbor": {"type": "string", "enum": opcije},
                           "obrazlozenje": {"type": "string"}},
            "required": ["izbor", "obrazlozenje"],
            "additionalProperties": False,
        }}},
    )
    if odgovor.stop_reason == "refusal":
        return {"izbor": None, "obrazlozenje": "AI je odbio zahtev; odluka ostaje čoveku."}
    tekst = next((b.text for b in odgovor.content if b.type == "text"), "{}")
    podaci = json.loads(tekst)
    izbor = podaci.get("izbor")
    # Provera u kodu, za svaki slučaj: prihvatamo samo nešto što je bilo na listi.
    if izbor not in kandidati:
        izbor = None
    return {"izbor": izbor, "obrazlozenje": podaci.get("obrazlozenje", "")}
