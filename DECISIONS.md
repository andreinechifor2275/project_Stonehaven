# Decizii

## Deciziile principale

**1. LLM-ul face un singur lucru: extrage evenimentele din text.**
Haiku primește textul curățat al articolului și întoarce evenimentele. Tot restul e cod Python determinist, testabil și gratuit:
- parsarea HTML: pagini Next.js, encoding stricat, conținut ascuns, formate de dată diferite;
- normalizarea numelor de companii;
- gruparea duplicatelor;
- cache-ul.

**2. Duplicatele se grupează după o cheie simplă, fără LLM.**
- Cheia e: tipul evenimentului + compania normalizată + contrapartea normalizată.
- Produsul intră în cheie doar la aprobări, lansări, retrageri și licențe. La achiziții nu intră, pentru că articole diferite despre aceeași achiziție pomenesc produse diferite.
- Din fiecare grup se alege un singur eveniment principal:
  - corecția, dacă există (Pastora–Kestrel: 58M EUR, nu 85M);
  - altfel, evenimentul din cel mai recent articol care nu îl pomenește doar ca context.
- Dacă sumele din grup diferă cu peste 5% și nu există o corecție, evenimentul merge la review (Brightpaw: 410M față de „up to” 560M).

**3. Cazurile neclare se marchează, nu se șterg.**
- Zvonurile rămân în date cu statusul `rumored` și sunt trimise la review.
- Evenimentele pomenite doar ca istoric sunt marcate `is_background`.
- Evenimentele din afara domeniului sunt marcate `out_of_scope`.
- Pagina ascunde implicit evenimentele de context și pe cele din afara domeniului. Analista le poate afișa cu o bifă.

**4. Fiecare eveniment are o dovadă verificabilă.**
Haiku trebuie să copieze o propoziție din articol, iar codul verifică dacă acea propoziție chiar apare în text. Dacă nu apare, evenimentul merge la review.

**5. Simplitate și cost mic.**
- Cache după hash-ul textului articolului, ca rulările repetate să nu coste.
- Procesare secvențială, fără paralelism.

## Ce am lăsat deoparte

- Plățile condiționate (milestones) apar doar în rezumat, nu ca sumă separată. Taxa de reziliere nu e stocată ca sumă.
- Nu există un câmp pentru autoritatea de reglementare (FDA, EMA etc.). Ea apare doar în rezumat.
- Cache-ul nu include versiunea promptului: după o schimbare de prompt trebuie rulat cu `--force`.
- Numele afișat al companiei e cel din articolul principal (de exemplu „VERIDIAN”), nu o formă canonică.
- Numele de produse nu sunt normalizate („Parafend chewable tablets” față de „Parafend chewable tablets for dogs”).
- Analista nu poate corecta sau confirma evenimente din pagină. Nu există ingestie automată de articole noi și nici autentificare.

## Ce aș face în continuare

Un set de referință verificat manual (~10 articole, alese să acopere capcanele: corecția
Pastora, zvonul Norvet, avizul CVMP, licența umană Fennick, textul ascuns din 26) și un
script care compară extracția cu el, câmp cu câmp (tip, status, companie, contraparte, sumă).
L-aș rula după fiecare schimbare de prompt, în locul reverificării manuale a tuturor
rândurilor. Așa s-ar fi văzut imediat regresia de la Nordhavn, unde corectura pentru
autorități a șters investitorul din contraparte. Odată cu asta, aș include versiunea
promptului în cheia de cache, ca o schimbare de prompt să invalideze automat rezultatele
vechi, fără --force.