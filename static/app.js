// Frontend demo-a: običan JavaScript, bez biblioteka.
// Svaki taster u polju "Naslov" pošalje upit na /api/predlozi i iscrta predloge.

const $ = (sel) => document.querySelector(sel);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

async function getJSON(url) { return (await fetch(url)).json(); }
async function postJSON(url, telo) {
  const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(telo) });
  return r.json();
}
function poruka(tekst) {
  const p = $("#poruka");
  p.textContent = tekst;
  p.classList.remove("skriveno");
  clearTimeout(p._t);
  p._t = setTimeout(() => p.classList.add("skriveno"), 3500);
}

// ---------------- kartice (tabovi) ----------------
document.querySelectorAll(".tab").forEach((dugme) => {
  dugme.addEventListener("click", () => {
    document.querySelectorAll(".tab, .panel").forEach((el) => el.classList.remove("aktivan"));
    dugme.classList.add("aktivan");
    $("#" + dugme.dataset.tab).classList.add("aktivan");
    if (dugme.dataset.tab === "red") ucitajRed();
    if (dugme.dataset.tab === "kvalitet") ucitajKvalitet();
  });
});

// ---------------- 1. Postavi oglas ----------------
const STATUS_TEKST = {
  AUTOMATSKI: "Siguran pogodak – ide automatski",
  PROVERA: "Nije siguran – ide na ručnu proveru",
  NEPREPOZNATO: "Nije prepoznato – ide na ručnu proveru",
};

function traka(naziv, vrednost) {
  if (vrednost === undefined || vrednost === null) return "";
  const pct = Math.round(vrednost * 100);
  const klasa = vrednost >= 0.85 ? "dobro" : vrednost >= 0.6 ? "srednje" : "lose";
  return `<div class="traka"><span class="traka-naziv">${naziv}</span>
    <span class="traka-okvir"><span class="traka-puna ${klasa}" style="width:${pct}%"></span></span>
    <span class="traka-broj">${pct}%</span></div>`;
}

function iscrtajPrepoznato(r) {
  const el = $("#prepoznato");
  if (!r || !r.naslov.trim()) { el.classList.add("skriveno"); return; }
  el.classList.remove("skriveno");
  const polja = [
    ["Marka", r.marka], ["Model", r.model],
    ["Generacija", r.generacija ? `${r.generacija} (${r.generacija_godine})` : null],
    ["Motor", r.motor], ["Godište", r.godiste], ["Karoserija", r.karoserija],
  ];
  el.innerHTML = `
    <div class="status status-${r.status}">${STATUS_TEKST[r.status]} · ukupna sigurnost ${Math.round(r.ukupna_ocena * 100)}%</div>
    <div class="dve-kolone">
      <dl class="polja">${polja.map(([k, v]) => `<dt>${k}</dt><dd>${v ? esc(v) : '<span class="prazno">—</span>'}</dd>`).join("")}</dl>
      <div>${traka("marka", r.ocene.marka)}${traka("model", r.ocene.model)}${traka("generacija", r.ocene.generacija)}${traka("motor", r.ocene.motor)}</div>
    </div>
    ${r.razlozi.length ? `<div class="razlozi"><b>Zašto na proveru:</b><ul>${r.razlozi.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>` : ""}
    ${r.kandidati.length ? `<div class="razlozi"><b>Kandidati:</b> ${r.kandidati.map(esc).join(", ")}</div>` : ""}
    <details><summary>Kako je to zaključio</summary><ul>${r.objasnjenje.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></details>`;
}

let tajmer = null;
let poslednjiUpit = "";
$("#naslov").addEventListener("input", () => {
  clearTimeout(tajmer);
  tajmer = setTimeout(osveziPredloge, 150); // sačekaj da korisnik stane sa kucanjem
});

async function osveziPredloge() {
  const q = $("#naslov").value;
  poslednjiUpit = q;
  if (!q.trim()) { $("#predlozi").innerHTML = ""; iscrtajPrepoznato(null); return; }
  const odgovor = await getJSON("/api/predlozi?q=" + encodeURIComponent(q));
  if (q !== poslednjiUpit) return; // stigao je stariji odgovor, preskoči
  iscrtajPrepoznato(odgovor.prepoznato);
  $("#predlozi").innerHTML = odgovor.predlozi.map((p, i) =>
    `<li data-i="${i}" class="predlog predlog-${p.tip}">${p.tip === "model" ? "Model: " : ""}${esc(p.tekst)}</li>`).join("");
  document.querySelectorAll(".predlog").forEach((li) => li.addEventListener("click", () => {
    const p = odgovor.predlozi[li.dataset.i];
    if (p.tip === "model") {               // dopuni naziv modela i nastavi kucanje
      $("#naslov").value = p.unos;
      $("#naslov").focus();
      osveziPredloge();
    } else {                                 // izabrana tačna varijanta
      $("#predlozi").innerHTML = `<li class="izabrano">Izabrano iz šifarnika: <b>${esc(p.tekst)}</b> · gorivo: ${esc(p.gorivo)}</li>`;
    }
  }));
}

document.querySelectorAll(".primer").forEach((a) => a.addEventListener("click", (e) => {
  e.preventDefault();
  $("#naslov").value = a.textContent;
  osveziPredloge();
}));

// ---------------- 2. Obrada CSV-a ----------------
document.querySelectorAll(".pokreni").forEach((d) => d.addEventListener("click", () => pokreniBatch({ izvor: d.dataset.izvor })));
$("#fajl").addEventListener("change", async (e) => {
  const f = e.target.files[0];
  if (!f) return;
  pokreniBatch({ izvor: "fajl", csv_tekst: await f.text() });
  e.target.value = "";
});

const pct = (x) => (x === null || x === undefined ? "—" : Math.round(x * 1000) / 10 + "%");

async function pokreniBatch(telo) {
  $("#batch-rezultat").innerHTML = "<p>Obrađujem…</p>";
  const o = await postJSON("/api/batch", telo);
  if (o.greska) { $("#batch-rezultat").innerHTML = `<p class="greska">${esc(o.greska)}</p>`; return; }
  const s = o.statusi;
  let html = `
    <div class="brojke">
      <div><b>${o.ukupno}</b><span>naslova za ${o.trajanje_s} s</span></div>
      <div class="ok"><b>${s.AUTOMATSKI}</b><span>automatski (${pct(s.AUTOMATSKI / o.ukupno)})</span></div>
      <div class="pazi"><b>${s.PROVERA}</b><span>na proveru</span></div>
      <div class="lose"><b>${s.NEPREPOZNATO}</b><span>neprepoznato</span></div>
    </div>
    <p><a href="/preuzmi/${esc(o.fajl)}">Preuzmi rezultate (CSV za Excel)</a> · rezultati su upisani i u SQLite tabelu <code>rezultati</code>.
       <a href="#" id="idi-na-red">Otvori red za ručnu proveru →</a></p>`;
  if (o.tacnost) {
    const n = o.tacnost.nivoi, a = o.tacnost.automatski;
    html += `<h3>Tačnost (ovaj CSV ima tačne odgovore)</h3>
      <p class="istaknuto">Od ${a.broj} naslova koji su prošli automatski, potpuno tačnih je <b>${a.potpuno_tacnih}</b> (${pct(a.tacnost)}).</p>
      <table><tr><th>Nivo</th><th>Preciznost<br><small>kad ponudi, koliko je tačno</small></th><th>Odziv<br><small>od svega, koliko je našao</small></th></tr>
      ${Object.entries(n).map(([k, v]) => `<tr><td>${k}</td><td>${pct(v.preciznost)} <small>(${v.tacno_ponudjeno}/${v.ponudjeno})</small></td><td>${pct(v.odziv)} <small>(${v.nadjeno}/${v.trebalo})</small></td></tr>`).join("")}
      </table>`;
    if (o.greske && o.greske.length) {
      html += `<h3>Greške i propusti (${o.greske.length})</h3><table class="mala"><tr><th>Naslov</th><th>Vrsta</th><th>Dobijeno</th><th>Tačno</th></tr>
        ${o.greske.map((g) => `<tr><td>${esc(g.naslov)}</td><td>${esc(g.vrsta)}</td><td>${esc(g.dobijeno)}</td><td>${esc(g.tacno)}</td></tr>`).join("")}</table>`;
    }
  }
  html += `<h3>Prvih 50 redova</h3><table class="mala"><tr><th>Naslov</th><th>Prepoznato</th><th>Motor</th><th>Sigurnost</th><th>Status</th></tr>
    ${o.redovi.slice(0, 50).map((r) => `<tr><td>${esc(r.naslov)}</td><td>${esc([r.marka, r.generacija || r.model].filter(Boolean).join(" "))}</td><td>${esc(r.motor)}</td><td>${Math.round(r.ukupna_ocena * 100)}%</td><td><span class="mini status-${r.status}">${r.status}</span></td></tr>`).join("")}</table>`;
  $("#batch-rezultat").innerHTML = html;
  $("#idi-na-red").addEventListener("click", (e) => { e.preventDefault(); document.querySelector('[data-tab="red"]').click(); });
  $("#broj-red").textContent = s.PROVERA + s.NEPREPOZNATO;
}

// ---------------- 3. Ručna provera ----------------
let SIFARNIK = null;

function opcije(lista, izabrano) {
  return `<option value="">—</option>` + lista.map((x) => `<option ${x === izabrano ? "selected" : ""}>${esc(x)}</option>`).join("");
}

async function ucitajRed() {
  if (!SIFARNIK) SIFARNIK = await getJSON("/api/sifarnik");
  const o = await getJSON("/api/red");
  const el = $("#red-sadrzaj");
  $("#broj-red").textContent = o.stavke.length || "";
  if (!o.izvor) { el.innerHTML = `<p>Prvo pokreni obradu na kartici „2. Obrada CSV-a”.</p>`; return; }
  if (!o.stavke.length) { el.innerHTML = `<p>Red je prazan. Sve je prošlo automatski ili je rešeno.</p>`; return; }
  el.innerHTML = `<p>${o.stavke.length} stavki, najnesigurnije prvo.</p>` + o.stavke.map((r, i) => `
    <div class="kartica stavka" data-i="${i}">
      <div class="stavka-naslov">${esc(r.naslov)} <span class="mini status-${r.status}">${r.status} · ${Math.round(r.ukupna_ocena * 100)}%</span></div>
      <div class="razlozi">${r.razlozi.map(esc).join(" · ")}</div>
      ${r.kandidati.length ? `<div class="razlozi"><b>Kandidati:</b> ${r.kandidati.map(esc).join(", ")}</div>` : ""}
      <div class="izbor">
        <select class="s-marka">${opcije(Object.keys(SIFARNIK), r.marka)}</select>
        <select class="s-model"></select>
        <select class="s-gen"></select>
        <select class="s-motor"></select>
        <button class="potvrdi glavno">Potvrdi</button>
        ${o.llm_ukljucen ? `<button class="pitaj-ai">AI predlog</button>` : ""}
      </div>
      ${r.reci.length ? `<div class="alias-red">Nova reč u naslovu? Nauči je (važi za izabranu marku/model):
        ${r.reci.map((w) => `<span class="rec">„${esc(w)}”
          <button class="dodaj-alias" data-rec="${esc(w)}" data-za="marka">= marka</button>
          <button class="dodaj-alias" data-rec="${esc(w)}" data-za="model">= model</button></span>`).join("")}</div>` : ""}
      <div class="ai-odgovor"></div>
    </div>`).join("");

  document.querySelectorAll(".stavka").forEach((kart) => {
    const r = o.stavke[kart.dataset.i];
    const sMarka = kart.querySelector(".s-marka"), sModel = kart.querySelector(".s-model"),
          sGen = kart.querySelector(".s-gen"), sMotor = kart.querySelector(".s-motor");
    // Ako nema marke, a postoji kandidat (npr. "Peugeot 307"), predloži ga.
    let predMarka = r.marka, predModel = r.model;
    if (!predMarka && r.kandidati.length) {
      for (const mk of Object.keys(SIFARNIK)) {
        if (r.kandidati[0].startsWith(mk + " ")) {
          predMarka = mk;
          const ostatak = r.kandidati[0].slice(mk.length + 1);
          predModel = Object.keys(SIFARNIK[mk]).find((m) => ostatak.startsWith(m)) || null;
          sMarka.innerHTML = opcije(Object.keys(SIFARNIK), mk);
        }
      }
    }
    const popuniModel = (izabran) => { sModel.innerHTML = sMarka.value ? opcije(Object.keys(SIFARNIK[sMarka.value]), izabran) : opcije([], null); popuniGen(null); };
    const popuniGen = (izabran) => { const m = SIFARNIK[sMarka.value]?.[sModel.value]; sGen.innerHTML = opcije(m ? Object.keys(m) : [], izabran); popuniMotor(null); };
    const popuniMotor = (izabran) => { const g = SIFARNIK[sMarka.value]?.[sModel.value]?.[sGen.value]; sMotor.innerHTML = opcije(g || [], izabran); };
    sMarka.addEventListener("change", () => popuniModel(null));
    sModel.addEventListener("change", () => popuniGen(null));
    sGen.addEventListener("change", () => popuniMotor(null));
    popuniModel(predModel); popuniGen(r.generacija); popuniMotor(r.motor);

    kart.querySelector(".potvrdi").addEventListener("click", async () => {
      await postJSON("/api/odluka", { naslov: r.naslov, marka: sMarka.value, model: sModel.value, generacija: sGen.value, motor: sMotor.value });
      poruka("Odluka upisana u podaci/odluke.csv");
      kart.remove();
      $("#broj-red").textContent = document.querySelectorAll(".stavka").length || "";
    });
    kart.querySelectorAll(".dodaj-alias").forEach((b) => b.addEventListener("click", async () => {
      const zaModel = b.dataset.za === "model";
      if (!sMarka.value) { poruka("Prvo izaberi marku u padajućoj listi."); return; }
      if (zaModel && !sModel.value) { poruka("Izaberi model u padajućoj listi."); return; }
      const odg = await postJSON("/api/alias", { alias: b.dataset.rec, marka: sMarka.value, model: zaModel ? sModel.value : "" });
      if (odg.greska) { poruka(odg.greska); return; }
      poruka(`${odg.poruka}. Automatski sada: ${odg.automatski_pre} → ${odg.automatski_posle}`);
      ucitajRed();
    }));
    const ai = kart.querySelector(".pitaj-ai");
    if (ai) ai.addEventListener("click", async () => {
      kart.querySelector(".ai-odgovor").textContent = "Pitam AI…";
      const odg = await postJSON("/api/llm", { naslov: r.naslov });
      kart.querySelector(".ai-odgovor").textContent = odg.greska ? odg.greska : `AI predlog: ${odg.izbor || "nijedan"} — ${odg.obrazlozenje}`;
    });
  });
}

// ---------------- 4. Kvalitet šifarnika ----------------
async function ucitajKvalitet() {
  const o = await getJSON("/api/kvalitet");
  const st = o.statistika;
  const ozbiljnost = { "greška": "lose", "upozorenje": "pazi", info: "" };
  let html = `<div class="brojke">
      <div><b>${st.marke}</b><span>marki</span></div><div><b>${st.modeli}</b><span>modela</span></div>
      <div><b>${st.generacije}</b><span>generacija</span></div><div><b>${st.motori}</b><span>motora</span></div>
      <div><b>${st.model_aliasi + st.marka_aliasi}</b><span>aliasa</span></div></div>
    <h3>Automatske provere šifarnika (SQL upiti nad bazom)</h3>`;
  html += o.nalazi.length
    ? `<table class="mala"><tr><th>Provera</th><th>Ozbiljnost</th><th>Detalj</th></tr>${o.nalazi.map((n) => `<tr><td>${esc(n.vrsta)}</td><td class="${ozbiljnost[n.ozbiljnost] || ""}">${esc(n.ozbiljnost)}</td><td>${esc(n.detalj)}</td></tr>`).join("")}</table>`
    : "<p>Nema nalaza.</p>";
  html += `<h3>Predlozi novih aliasa iz poslednje obrade</h3>`;
  if (!o.izvor) html += "<p>Pokreni obradu CSV-a da bi se pojavili predlozi.</p>";
  else if (!o.predlozi_aliasa.length) html += "<p>Nema predloga.</p>";
  else html += `<table class="mala"><tr><th>Reč</th><th>Za</th><th>Puta</th><th>Zašto</th><th></th></tr>${o.predlozi_aliasa.map((p, i) =>
    `<tr><td><b>${esc(p.alias)}</b></td><td>${esc((p.marka + " " + p.model).trim())}</td><td>${p.broj}</td><td>${esc(p.obrazlozenje)}</td><td><button class="prihvati" data-i="${i}">Dodaj</button></td></tr>`).join("")}</table>`;
  $("#kvalitet-sadrzaj").innerHTML = html;
  document.querySelectorAll(".prihvati").forEach((b) => b.addEventListener("click", async () => {
    const p = o.predlozi_aliasa[b.dataset.i];
    const odg = await postJSON("/api/alias", { alias: p.alias, marka: p.marka, model: p.model });
    poruka(odg.greska || `${odg.poruka}. Automatski sada: ${odg.automatski_pre} → ${odg.automatski_posle}`);
    ucitajKvalitet();
  }));
}

// ---------------- 5. Koliko proizvoda? ----------------
$("#primer-slika").addEventListener("click", async () => {
  $("#lista").value = (await getJSON("/api/primer")).tekst.trim();
  $("#kategorija-sve").value = "";
  prebroj();
});
$("#prebroj").addEventListener("click", prebroj);

// srpski padež uz broj: 1 različit proizvod, 3 različita proizvoda, 6 različitih proizvoda
function proizvoda(n) {
  if (n % 10 === 1 && n % 100 !== 11) return `${n} različit proizvod`;
  if ([2, 3, 4].includes(n % 10) && ![12, 13, 14].includes(n % 100)) return `${n} različita proizvoda`;
  return `${n} različitih proizvoda`;
}

async function prebroj() {
  const o = await postJSON("/api/proizvodi", { tekst: $("#lista").value, kategorija: $("#kategorija-sve").value });
  if (o.greska) { poruka(o.greska); return; }
  const raspon = o.za_proveru.length ? ` (sa nesigurnim zapisima ukupno između ${o.najmanje} i ${o.najvise})` : "";
  let html = `<div class="brojke">
      <div><b>${o.broj_zapisa}</b><span>zapisa</span></div>
      <div class="ok"><b>${o.grupe.length}</b><span>sigurnih proizvoda</span></div>
      <div class="pazi"><b>${o.za_proveru.length}</b><span>za ručnu proveru</span></div>
    </div>
    <p><b>Odgovor:</b> sigurno ${proizvoda(o.najmanje)}${esc(raspon)}.</p>
    <h3>Sigurni proizvodi</h3>
    <table class="mala"><tr><th>#</th><th>Proizvod</th><th>Kategorija</th><th>Zapisi koji su spojeni</th></tr>
    ${o.grupe.map((g, i) => `<tr><td>${i + 1}</td><td><b>${esc(g.proizvod)}</b></td><td>${esc(g.kategorija)}</td><td>${g.zapisi.map(esc).join(", ")}</td></tr>`).join("")}</table>`;
  if (o.za_proveru.length) {
    html += `<h3>Za ručnu proveru</h3>
    <table class="mala"><tr><th>Zapis</th><th>Zašto nije spojen</th><th>Predlog</th></tr>
    ${o.za_proveru.map((z) => `<tr><td><b>${esc(z.zapis)}</b></td><td>${esc(z.razlog)}</td><td>${z.kandidati.map(esc).join(" / ")}</td></tr>`).join("")}</table>`;
  }
  $("#proizvodi-rezultat").innerHTML = html;
}
