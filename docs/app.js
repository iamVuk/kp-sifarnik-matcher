// Stranica učitava Pyodide (Python u pregledaču), upisuje u njegov fajl sistem kopije
// fajlova iz sifarnik/ i podaci/ (spisak: py/fajlovi.json, pravi ih skripte/napravi_web.py)
// i poziva funkcije iz web.py. Sve odluke donosi Python kod iz repozitorijuma.

const PYODIDE_URL = "https://cdn.jsdelivr.net/npm/pyodide@314.0.8/";
const PYODIDE_REZERVA = "https://unpkg.com/pyodide@314.0.8/"; // isti npm paket, drugi CDN
const KOREN = "/home/pyodide/sifarnik-matcher"; // ovde stoje sifarnik/ i podaci/, kao u repozitorijumu

const $ = (id) => document.getElementById(id);
let web = null;            // Python modul web.py
let tajmer = null;
let desetPrikazan = false;
let markeAuta = [];        // [{marka, modeli: [{naziv}]}] iz šifarnika, za ručnu proveru

const IME_KATEGORIJE = { automobili: "Automobili", telefoni: "Telefoni", gume: "Gume", patike: "Patike" };

// ---------------------------------------------------------------- pokretanje
async function pokreni() {
  try {
    let adresa = PYODIDE_URL;
    if (typeof loadPyodide !== "function") { // prvi CDN nije odgovorio: probaj drugi
      adresa = PYODIDE_REZERVA;
      await ucitajSkriptu(adresa + "pyodide.js");
    }
    const [pyodide, spisak] = await Promise.all([
      loadPyodide({ indexURL: adresa }),
      fetch("py/fajlovi.json").then(proveriOdgovor).then((r) => r.json()),
    ]);
    const putanje = spisak.map((rel) => ["py/" + rel, KOREN + "/" + rel]);
    putanje.push(["web.py", KOREN + "/web.py"]);
    const sadrzaji = await Promise.all(
      putanje.map(([url]) => fetch(url).then(proveriOdgovor).then((r) => r.arrayBuffer())));
    putanje.forEach(([, cilj], i) => {
      pyodide.FS.mkdirTree(cilj.slice(0, cilj.lastIndexOf("/")));
      pyodide.FS.writeFile(cilj, new Uint8Array(sadrzaji[i]));
    });
    pyodide.runPython(`import sys; sys.path.insert(0, ${JSON.stringify(KOREN)})`);
    web = pyodide.pyimport("web");
    web.pokreni();
    spremno();
  } catch (e) {
    console.error(e);
    const u = $("ucitavanje");
    u.classList.add("greska");
    $("ucitavanje-tekst").textContent = "Python nije mogao da se učita u ovom pregledaču. " + (e && e.message ? e.message : e);
  }
}

function ucitajSkriptu(src) {
  return new Promise((uspeh, neuspeh) => {
    const s = document.createElement("script");
    s.src = src;
    s.onload = uspeh;
    s.onerror = () => neuspeh(new Error("Pyodide nije stigao ni sa jednog CDN-a (proveri internet vezu)."));
    document.head.append(s);
  });
}

function proveriOdgovor(r) {
  if (!r.ok) throw new Error(`${r.url}: HTTP ${r.status}`);
  return r;
}

function spremno() {
  $("ucitavanje").hidden = true;
  document.querySelectorAll("input, select, button").forEach((el) => { el.disabled = false; });
  prikaziKatalog();
  prikaziNaucene(pyJson(web.nauceni));
  const { zapisi } = pyJson(web.deset_zapisa, "");
  $("deset-lista").replaceChildren(...zapisi.map((z) => el("li", {}, z)));
  predlozi(); // ako je korisnik već nešto upisao dok se Python učitavao
  $("naslov").focus({ preventScroll: true });
}

// ---------------------------------------------------------------- pomoćno za DOM
function el(tag, svojstva = {}, ...deca) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(svojstva)) {
    if (k === "class") e.className = v; else e.setAttribute(k, v);
  }
  for (const d of deca) if (d !== null && d !== undefined) e.append(d);
  return e;
}

const broj = (x) => x.toFixed(2).replace(".", ",");

// Srpski oblik uz broj: 1 marka, 3 marke, 21 marka, 12 marki.
const MARKA = ["marka", "marke", "marki"];
const MODEL = ["model", "modela", "modela"];
function reci(n, [jedan, dva, pet]) {
  if (n % 10 === 1 && n % 100 !== 11) return jedan;
  if ([2, 3, 4].includes(n % 10) && ![12, 13, 14].includes(n % 100)) return dva;
  return pet;
}
const oblik = (n, oblici) => `${n} ${reci(n, oblici)}`;

function trakaOcene(ocena, prag) {
  const t = el("span", { class: "traka", title: `prag za automatski predlog: ${broj(prag)}` });
  const i = el("i"); i.style.width = Math.round(Math.min(1, ocena) * 100) + "%";
  const b = el("b"); b.style.left = Math.round(prag * 100) + "%";
  t.append(i, b);
  return t;
}

function pyJson(f, ...args) {
  return JSON.parse(f(...args));
}

// ---------------------------------------------------------------- 1) Postavi oglas
function predlozi() {
  if (!web) return;
  const odg = pyJson(web.postavi_oglas, $("naslov").value, $("kategorija").value);
  const okvir = $("predlog");
  okvir.replaceChildren();
  if (!odg) {
    okvir.append(el("p", { class: "prazno" }, "Predlog proizvoda se pojavljuje ovde dok kucaš."));
    return;
  }
  okvir.append(odg.siguran ? karticaSigurno(odg) : karticaProvera(odg));
  if (!odg.siguran) {
    okvir.append(odg.ucenje ? formaRucneProvere(odg)
      : el("p", { class: "sitno samo-auto" },
          "Učenje iz ručne provere za sada postoji za šifarnik automobila."));
  }
}

function naucenoRed(odg) {
  if (!odg.nauceno || !odg.nauceno.length) return null;
  return el("p", { class: "nauceno" }, "naučeno iz ručne provere: " + odg.nauceno.join(", "));
}

// ---------------------------------------------------------------- ručna provera i učenje
function formaRucneProvere(odg) {
  const forma = el("form", { class: "rucna", novalidate: "" });
  const reci = odg.ucenje.reci || [];

  const alias = el("input", { type: "text", id: "ucenje-alias", maxlength: "30",
                              autocomplete: "off", spellcheck: "false" });
  alias.value = reci[0] || "";
  const predlozeneReci = el("datalist", { id: "ucenje-reci" }, ...reci.map((r) => el("option", { value: r })));
  alias.setAttribute("list", "ucenje-reci");

  const marka = el("select", { id: "ucenje-marka" }, el("option", { value: "" }, "Izaberi marku…"),
    ...markeAuta.map((mk) => el("option", { value: mk.marka }, mk.marka)));
  marka.value = odg.ucenje.marka || "";
  const model = el("select", { id: "ucenje-model" });
  const popuniModele = () => {
    const mk = markeAuta.find((m) => m.marka === marka.value);
    model.replaceChildren(el("option", { value: "" }, "samo marka"),
      ...(mk ? mk.modeli : []).map((m) => el("option", { value: m.naziv }, m.naziv)));
    model.disabled = !mk;
  };
  popuniModele();
  marka.addEventListener("change", popuniModele);

  const poruka = el("p", { class: "poruka", role: "status" });
  forma.append(
    el("h3", {}, "Ručna provera: šta je ovo?"),
    el("p", { class: "sitno" }, "Izaberi marku (i model ako treba). Reč iz naslova postaje novi alias u šifarniku automobila."),
    el("div", { class: "polja" },
      el("label", { class: "polje" }, el("span", {}, "Reč iz naslova"), alias, predlozeneReci),
      el("label", { class: "polje" }, el("span", {}, "Marka"), marka),
      el("label", { class: "polje" }, el("span", {}, "Model (ako treba)"), model),
      el("button", { type: "submit", class: "glavno", id: "ucenje-potvrdi" }, "Potvrdi")),
    poruka);

  forma.addEventListener("submit", (e) => {
    e.preventDefault();
    const tekst = alias.value.trim();
    if (!tekst) return greska(poruka, "Upiši reč koju treba naučiti.");
    if (tekst.length > 30) return greska(poruka, "Reč je predugačka: najviše 30 znakova.");
    const odgovor = pyJson(web.nauci, tekst, marka.value, model.value);
    if (!odgovor.ok) return greska(poruka, odgovor.greska);
    prikaziNaucene(odgovor.nauceni);
    osveziPosleUcenja();
  });
  return forma;
}

function greska(p, tekst) {
  p.className = "poruka greska-tekst";
  p.textContent = tekst;
}

function prikaziNaucene(lista) {
  const ul = $("nauceni-lista");
  ul.replaceChildren(...(lista.length ? lista.map((n) => el("li", {}, n.opis))
    : [el("li", { class: "prazno-stavka" }, "Još ništa. Upiši na primer „pezo 207” i potvrdi marku u ručnoj proveri.")]));
  $("vrati").disabled = !lista.length;
}

function osveziPosleUcenja() {
  predlozi();
  if (desetPrikazan) prikaziDeset();
}

$("vrati").addEventListener("click", () => {
  if (!web) return;
  prikaziNaucene(pyJson(web.vrati_na_pocetno));
  osveziPosleUcenja();
});

function redovi(odg) {
  const r = [];
  if (odg.kategorija) r.push(["Kategorija", IME_KATEGORIJE[odg.kategorija] || odg.kategorija]);
  if (odg.marka) r.push(["Marka", odg.marka]);
  if (odg.model) r.push(["Model", odg.model]);
  if (odg.generacija) r.push(["Generacija", `${odg.generacija} (${odg.godine})`]);
  if (odg.motor) r.push(["Motor", odg.motor]);
  if (odg.godiste) r.push(["Godište", String(odg.godiste)]);
  return r;
}

function dl(parovi) {
  const d = el("dl", { class: "podaci" });
  for (const [k, v] of parovi) d.append(el("dt", {}, k), el("dd", {}, v));
  return d;
}

function ocenaRed(odg) {
  if (odg.ocena !== null) {
    const dd = document.createDocumentFragment();
    dd.append(`${broj(odg.ocena)} od 1,00 (prag za automatski predlog ${broj(odg.prag)})`, trakaOcene(odg.ocena, odg.prag));
    return ["Ocena sigurnosti", dd];
  }
  return ["Ocena sigurnosti", odg.siguran ? "sigurno (pravilo iz šifarnika, bez ocene)" : "nesigurno"];
}

function karticaSigurno(odg) {
  const naziv = [odg.marka, odg.generacija || odg.model].filter(Boolean).join(" ");
  const parovi = redovi(odg);
  parovi.push(ocenaRed(odg));
  parovi.push(["Zašto", odg.razlog]);
  return el("div", { class: "rezultat sigurno" },
    el("span", { class: "znacka" }, "Predlog proizvoda"),
    el("p", { class: "rezultat-naslov" }, naziv),
    dl(parovi),
    naucenoRed(odg));
}

function karticaProvera(odg) {
  const parovi = [["Razlog", odg.razlog]];
  if (odg.kandidati && odg.kandidati.length) parovi.push(["Mogući predlozi", odg.kandidati.join(", ")]);
  const delimicno = redovi(odg);
  if (odg.ocena !== null || delimicno.length) {
    parovi.push(...delimicno);
    if (odg.ocena !== null) parovi.push(ocenaRed(odg));
  }
  return el("div", { class: "rezultat provera" },
    el("span", { class: "znacka" }, "Ide na ručnu proveru"),
    el("p", { class: "rezultat-naslov" }, "Nije dovoljno sigurno za automatski predlog"),
    dl(parovi),
    naucenoRed(odg));
}

$("naslov").addEventListener("input", () => {
  clearTimeout(tajmer);
  tajmer = setTimeout(predlozi, 120);
});
$("kategorija").addEventListener("change", predlozi);

document.querySelectorAll("#primeri button").forEach((dugme) => {
  dugme.addEventListener("click", () => {
    $("naslov").value = dugme.textContent;
    $("kategorija").value = "";
    predlozi();
  });
});

// ---------------------------------------------------------------- 2) 10 zapisa sa slike
function prikaziDeset() {
  if (!web) return;
  const odg = pyJson(web.deset_zapisa, $("deset-kategorija").value);
  desetPrikazan = true;

  const lista = $("deset-lista");
  lista.replaceChildren(...odg.zapisi.map((z) => el("li", {}, z)));

  const okvir = $("deset-rezultat");
  okvir.replaceChildren();
  const opseg = odg.najmanje === odg.najvise ? String(odg.najmanje) : `${odg.najmanje}–${odg.najvise}`;
  okvir.append(el("div", { class: "brojevi" },
    el("div", { class: "broj sigurno" }, el("strong", {}, String(odg.grupe.length)),
      el("span", {}, reci(odg.grupe.length, ["siguran proizvod", "sigurna proizvoda", "sigurnih proizvoda"]))),
    el("div", { class: "broj provera" }, el("strong", {}, String(odg.za_proveru.length)),
      el("span", {}, reci(odg.za_proveru.length, ["zapis za ručnu proveru", "zapisa za ručnu proveru", "zapisa za ručnu proveru"]))),
    el("div", { class: "broj" }, el("strong", {}, opseg), el("span", {}, "različitih proizvoda ukupno"))));

  okvir.append(el("h4", {}, `Sigurni proizvodi (${odg.grupe.length})`));
  okvir.append(el("ul", { class: "grupe" }, ...odg.grupe.map((g, i) => el("li", {},
    el("b", {}, `${i + 1}. ${g.proizvod}`), el("span", { class: "kat" }, g.kategorija),
    el("div", { class: "izvor" }, "zapisi: " + g.zapisi.join(", "))))));

  okvir.append(el("h4", {}, `Za ručnu proveru (${odg.za_proveru.length})`));
  okvir.append(el("ul", { class: "za-proveru" }, ...odg.za_proveru.map((o) => el("li", {},
    el("b", {}, `„${o.zapis}”`), el("div", { class: "izvor" }, o.razlog)))));

  okvir.append(el("details", {},
    el("summary", {}, "Isti izlaz kao skripte/koliko_proizvoda.py"),
    el("pre", {}, odg.tekst)));
}

$("deset").addEventListener("click", prikaziDeset);
$("deset-kategorija").addEventListener("change", () => { if (desetPrikazan) prikaziDeset(); });

// ---------------------------------------------------------------- 3) Šta šifarnik zna
function prikaziKatalog() {
  const k = pyJson(web.katalog);
  markeAuta = k.automobili;
  const brojModela = (lista) => lista.reduce((s, m) => s + m.modeli.length, 0);
  const opis = (marke) => `${oblik(marke.length, MARKA)}, ${oblik(brojModela(marke), MODEL)}`;
  $("katalog-brojevi").textContent = Object.entries(k)
    .map(([kat, marke]) => `${IME_KATEGORIJE[kat]}: ${opis(marke)}`)
    .join(" · ");

  const okvir = $("katalog");
  okvir.replaceChildren();
  for (const [kat, marke] of Object.entries(k)) {
    const d = el("details", {},
      el("summary", {}, `${IME_KATEGORIJE[kat]} (${opis(marke)})`));
    for (const mk of marke) {
      const ul = el("ul");
      if (!mk.modeli.length) ul.append(el("li", {}, "samo marka, bez modela u šifarniku"));
      for (const m of mk.modeli) {
        const li = el("li", {}, el("span", {}, m.naziv));
        if (m.generacije.length) li.append(": " + m.generacije.join(", "));
        ul.append(li);
      }
      d.append(el("div", { class: "marka" }, el("b", {}, mk.marka), ul));
    }
    okvir.append(d);
  }
}

pokreni();
