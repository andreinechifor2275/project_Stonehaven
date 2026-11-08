# Animal Health Deal Tracker

Aplicația citește 30 de articole HTML din industria Animal Health și extrage cu `claude-haiku-5-5` evenimentele de piață (achiziții, licențieri, aprobări, lansări, retrageri).
Evenimentele care apar în mai multe articole sunt unificate, apoi salvate în PostgreSQL.
Analista le consultă într-o pagină web cu filtre și export CSV.

## Cerințe

- Docker Desktop pornit (pe Windows, cu WSL 2).
- Porturi libere: **8000** (pagina web) și **5433** (PostgreSQL).

## Pornire

1. Copiază fișierul de configurare și pune cheia API:
   ```bash
   cp .env.example .env
   # in .env: ANTHROPIC_API_KEY=<cheia ta>
   ```
2. Pornește baza de date și aplicația (tabelele se creează automat):
   ```bash
   docker compose up -d --build
   ```
3. Procesează articolele din `data/articles/`:
   ```bash
   docker compose run --rm app python -m app.process
   ```
   - A doua rulare folosește cache-ul (articolele neschimbate nu mai sunt trimise la API) și costă 0.
   - După o schimbare de prompt, rulează cu `--force`, ca toate articolele să fie procesate din nou.

## Consultarea rezultatelor

- **Pagina web:** http://localhost:8000
  - evenimentele principale (unul per eveniment real), cele mai noi primele;
  - filtre după tip, companie și „doar review”, plus o bifă care arată și evenimentele de context (background) și pe cele din afara domeniului (out of scope), ascunse implicit;
  - link **Download CSV** pentru rezultatul filtrat.
- **Folderul `results/`** (scris la finalul fiecărei procesări):
  - `events.csv`, `events.json` – evenimentele principale;
  - `articles.csv` – statusul, tokenii și costul fiecărui articol;
  - `summary.json` – totaluri și costul unei rulări complete.

## Teste

```bash
docker compose run --rm app python -m pytest -q
```

Testele nu folosesc API-ul și nici baza de date.

## Timp lucrat

Aproximativ 2 ore și 30 de minute.
