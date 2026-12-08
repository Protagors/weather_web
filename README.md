# Laiks Rīgā

Statiska laika ziņu lapa Rīgai ar aktuālajiem datiem un 7 dienu prognozi, publicēta GitHub Pages.

**Datu avoti**

| Avots | Kas | Kā ielādē |
|---|---|---|
| [Open-Meteo](https://open-meteo.com/) | aktuālie apstākļi, 24 h un 7 dienu prognoze | tieši pārlūkā, ik 15 min |
| [MET Norway](https://api.met.no/) | prognoze salīdzinājumam | GitHub Actions ik stundu → `data/metno.json` |
| [LVĢMC](https://data.gov.lv/dati/lv/dataset/hidrometeorologiskie-noverojumi) | mērījumi stacijā „Rīga Universitāte” (RIGASLU) | GitHub Actions ik stundu → `data/lvgmc.json` |

MET Norway noteikumi prasa, lai pārlūka lietotnes izmantotu starpniekserveri ar identificējošu `User-Agent`, tāpēc šos datus vāc Actions. LVĢMC dati ir CSV fails Atvērto datu portālā.

**Struktūra**

- `site/index.html` ir lapa (HTML, CSS un JS vienā failā, bez atkarībām).
- `scripts/fetch_data.py` ievāc LVĢMC un MET Norway datus (tikai Python standarta bibliotēka).
- `.github/workflows/pages.yml` palaiž skriptu un publicē `site/` mapi. Tas notiek pēc katra push uz `main`, ik stundu un pēc pieprasījuma.

**Iestatīšana:** Settings → Pages → Build and deployment → Source: **GitHub Actions**.
