-- Primeri SQL upita nad bazom podaci/sifarnik.db
-- Bazu otvori u DB Browser for SQLite, DBeaver, ili: python skripte/sql.py sql/upiti.sql
-- Tabela "rezultati" se puni kad se u demou pokrene "Obrada CSV-a".

-- 1) Koliko naslova je otišlo automatski, a koliko na proveru
SELECT status, COUNT(*) AS broj, ROUND(AVG(ukupna_ocena), 2) AS prosecna_sigurnost
FROM rezultati GROUP BY status ORDER BY broj DESC;

-- 2) Koje marke najčešće završavaju na ručnoj proveri (gde šifarnik treba dopuniti)
SELECT COALESCE(marka, '(bez marke)') AS marka, COUNT(*) AS na_proveri
FROM rezultati WHERE status <> 'AUTOMATSKI'
GROUP BY marka ORDER BY na_proveri DESC LIMIT 10;

-- 3) Najčešći razlozi za ručnu proveru
SELECT razlozi, COUNT(*) AS broj FROM rezultati
WHERE status <> 'AUTOMATSKI' GROUP BY razlozi ORDER BY broj DESC LIMIT 10;

-- 4) Koliko generacija i motora ima svaki model u šifarniku
SELECT ma.naziv AS marka, mo.naziv AS model,
       COUNT(DISTINCT g.id) AS generacija, COUNT(DISTINCT gm.motor_id) AS motora
FROM modeli mo
JOIN marke ma ON ma.id = mo.marka_id
LEFT JOIN generacije g ON g.model_id = mo.id
LEFT JOIN generacija_motori gm ON gm.generacija_id = g.id
GROUP BY ma.naziv, mo.naziv ORDER BY ma.naziv, mo.naziv;

-- 5) Kontrola kvaliteta: alias koji vodi na više različitih modela (dvosmislen)
SELECT a.alias, GROUP_CONCAT(ma.naziv || ' ' || mo.naziv, ', ') AS modeli
FROM model_aliasi a
JOIN modeli mo ON mo.id = a.model_id
JOIN marke ma ON ma.id = mo.marka_id
GROUP BY a.alias HAVING COUNT(DISTINCT a.model_id) > 1;

-- 6) Svi aliasi koje je dodao čovek iz ručne provere
SELECT 'marka' AS vrsta, m.naziv AS za, a.alias FROM marka_aliasi a JOIN marke m ON m.id = a.marka_id WHERE a.izvor = 'dodat'
UNION ALL
SELECT 'model', mo.naziv, a.alias FROM model_aliasi a JOIN modeli mo ON mo.id = a.model_id WHERE a.izvor = 'dodat';
