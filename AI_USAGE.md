# Utilizarea AI

## Partea 1 – Uneltele AI de programare

### Cum am lucrat

- Am lucrat în 10 etape mici, după un plan de prompturi făcut cu ajutorul lui Claude. Pentru fiecare etapă am dat un prompt, am rulat și am verificat rezultatul, apoi am făcut commit.
- Înainte de această versiune am generat cu Claude o primă variantă a proiectului, mai complexă, rulată cu aceeași cheie API (aproximativ 0,10 USD). Apoi am ales să reconstruiesc proiectul pe etape, mai simplu, ca să înțeleg fiecare parte.

### Unde AI-ul a greșit și cum mi-am dat seama

- **Clinicile veterinare erau puse la `adjacent`.** În cerința mea am dat doar cele trei valori pentru relevanță și regula pentru medicamentele umane. Definițiile din prompt le-a scris Claude, și a pus clinicile veterinare la `adjacent`. Am observat la verificarea manuală: lanțul de clinici Oakridge apărea ca `adjacent`, deși pentru analistă e `core`. Am rescris definițiile explicit.
- **Planul de verificare omitea unele precondiții.** Nu spunea că `.env` trebuie creat înainte de prima pornire. Nu preciza nici că testele se rulează în container, nu cu Python-ul de pe Windows, unde pachetele nu erau instalate.
- [DE COMPLETAT: alte greșeli din notite_ai.txt, de exemplu la etapa 7 sau 8]

### Cazuri în care problema nu era a AI-ului

- **Halden–Vetrix apărea de două ori.** Am presupus că `normalize_company` transformă „N.V.” în „n v” și i-am cerut lui Claude să elimine punctele și slash-urile înainte de împărțirea în cuvinte. Claude a rulat funcția pe codul existent și a arătat că asta se făcea deja („Halden Nutrition N.V.” → „halden nutrition”). Cauza probabilă era produsul din cheia de grupare (cazul următor). Simptomul era real, dar diagnosticul meu era greșit. Verificarea pe cod a contat mai mult decât o explicație plauzibilă. [DE COMPLETAT: confirmă că după schimbarea de mai jos Halden–Vetrix apare într-un singur grup]
- **Brightpaw era împărțit în două grupuri.** Cheia de grupare pe care am specificat-o eu includea produsul la toate tipurile de evenimente. Claude a implementat-o cum am cerut și a semnalat riscul că un produs completat doar în unele articole poate rupe grupurile. Pe datele reale exact asta s-a întâmplat: articolul 07 avea produsul „BP-201”, celelalte nu. Am limitat produsul la evenimentele de produs (aprobări, lansări, retrageri, licențe).

## Partea 2 – Apelurile către Haiku

### Construcția promptului

- **Tool use cu `tool_choice` forțat:** răspunsul e mereu JSON după o schemă.
- **Schema** tool-ului e generată din modelul Pydantic. Aceeași definiție descrie ce trimitem modelului și validează ce primim înapoi.
- **Promptul de sistem are 13 reguli:**
  - doar ce scrie în articol;
  - sume în milioane, în moneda originală;
  - formulări mapate pe statusuri („has acquired” = completed, „to acquire” = agreed, „people familiar” = rumored);
  - avizul CVMP nu e aprobare;
  - planurile viitoare nu sunt evenimente;
  - evenimentele pomenite ca istoric sunt background;
  - corecțiile se marchează;
  - definiția relevanței (core / adjacent / out_of_scope).
- **Textul articolului** e delimitat și marcat explicit ca date, nu ca instrucțiuni.

### Verificarea răspunsurilor

- Validare Pydantic, cu un singur retry dacă răspunsul nu e valid.
- Verificare în cod că citatul (evidence) apare în articol.
- Review automat pentru zvonuri, citate negăsite, sume fără monedă și sume diferite între articolele aceluiași grup.
- Verificare manuală a tuturor evenimentelor față de articole, după fiecare rulare completă.

### Ce a prins verificarea manuală

- **Oakridge apărea ca `adjacent`.** Modelul urma promptul (vezi Partea 1). Am adăugat definiții explicite pentru `core`, `adjacent` și `out_of_scope`.
- **Autoritatea apărea drept contraparte.** La aprobări, modelul trecea autoritatea (VMD) drept contraparte, ceea ce ar fi stricat gruparea. Am cerut contraparte null la aprobări, lansări și retrageri.
- **Un efect secundar al acestei schimbări:** la runda de finanțare Nordhavn s-a pierdut investitorul principal (Morrow & Lane) din contraparte. De aceea reverific toate rândurile după fiecare schimbare de prompt.
- **Regula de roluri nu era respectată mereu la licențiere:** Fennick apare drept company la o licență și drept counterparty la alta.
- **O regulă din prompt a ajuns în rezumat:** modelul a scris „...termination fee, which is not a deal value”.
- **Capcane verificate și tratate corect:**
  - corecția Pastora (58M);
  - zvonul Norvet;
  - avizul CVMP;
  - medicamentul uman Fennick–Orrin (out_of_scope);
  - textul ascuns din articolul 26 (nicio achiziție inventată).

### Cost

Prețuri folosite: 0,10 USD / 1M tokeni de intrare, 0,50 USD / 1M tokeni de ieșire.

| Rulare | Tokeni intrare | Tokeni ieșire | Cost |
|---|---|---|---|
| Test pe 3 articole | – | – | 0,001152 USD |
| Prima rulare completă (30 de articole, 39 de evenimente) | 71.022 | 10.449 | 0,012329 USD (~0,0004 USD per articol) |
| Rerulare după corectura de prompt (`--force`) | [DE COMPLETAT] | [DE COMPLETAT] | [DE COMPLETAT din summary.json] |
| Rulări repetate din cache | 0 | 0 | 0 USD |
