# Currents

A Bloomberg-style terminal information suite for macOS. One launcher, twelve modules — news, markets, weather, science, faith, and local data, all displayed in a consistent amber-on-black dashboard aesthetic.

> Built for daily use. Press a key, read, press any key to return.

---

## Screenshot

<img width="584" height="379" alt="image" src="https://github.com/user-attachments/assets/2f8242ad-8952-4de9-899f-640c7a63c534" />
The main interface for the Currents app. Keyboard only, because mouse movements are wasteful.


<img width="597" height="391" alt="image" src="https://github.com/user-attachments/assets/2bb10f50-7b59-46af-a807-315abf37ef99" />
Each function is activated by a single keypress, ala Bloomberg Terminal. Get-Oil checks major cruide prices via Yahoo.

<img width="640" height="516" alt="image" src="https://github.com/user-attachments/assets/020a8097-192a-4a82-afc9-c163031597c7" />
The Get-Stocks function queries Yahoo and shows stock results globally.

<img width="580" height="505" alt="image" src="https://github.com/user-attachments/assets/83458a0d-66b5-452e-a777-d455944605ea" />

<img width="584" height="506" alt="image" src="https://github.com/user-attachments/assets/281d9aa7-01ea-457b-b7da-9f65512d3cca" />

<img width="594" height="421" alt="image" src="https://github.com/user-attachments/assets/689c945c-ab19-4b22-9c14-28b9d1c85b9b" />

Also included some Catholic stuff since I'm Catholic. You can query an API in the Czech Republic to pull down liturgical calendar entries, get a random Catholic Article from Wikipedia, a random US Diocese, or, soon to come, pull USCCB daily readings

Enjoy!


---

## Modules

Navigate the dashboard with a single keypress. Press `Q` to quit.

### NEWS
| Key | Module | Description |
|-----|--------|-------------|
| `1` | **GET-NEWS** | NY Times top headlines via the Times API. Displays title, section, byline, and summary for the top stories. |
| `2` | **GET-HN** | Hacker News top stories. Shows rank, score, comment count, and domain for the front page. |

### MARKETS
| Key | Module | Description |
|-----|--------|-------------|
| `3` | **GET-OIL** | Energy spot prices — WTI crude, Brent crude, natural gas, and gasoline futures with day-over-day change. |
| `4` | **GET-STOCKS** | Global market indices — US, Europe, and Asia — with price, change, and percentage via Yahoo Finance. |
| `5` | **GET-FED** | Federal Reserve economic data via FRED — GDP, CPI, unemployment, federal funds rate, and more. |
| `G` | **GET-GAS** | California retail pump prices via EIA — Regular, Midgrade, Premium, and Diesel with week-over-week change and 6-week trend. |

### SCIENCE & WEATHER
| Key | Module | Description |
|-----|--------|-------------|
| `6` | **GET-WEATHER** | Current conditions and multi-day forecast via OpenWeatherMap. Temperature, humidity, wind, UV index. |
| `7` | **GET-APOD** | NASA Astronomy Picture of the Day with full title, explanation, and credit. |

### FAITH & LITURGY
| Key | Module | Description |
|-----|--------|-------------|
| `8` | **GET-SAINT** | Daily liturgical calendar — feast days, saint of the day, and liturgical season via API. |
| `9` | **GET-SAINTS** | Saint profiles scraped from Franciscan Media — biography, feast day, patronage, and reflection. |
| `L` | **GET-LITURGY** | Liturgical calendar from the LitCal API — today's celebrations, rank, colour, Mass readings, and the week ahead. Also surfaces the closest historical "first Mass" from the [firstmass.net](https://firstmass.net) dataset. No key required. |
| `D` | **GET-DIOCESE** | Randomly explores one of 183 US Catholic dioceses. Pulls bishop, statistics (Catholics, priests, parishes), history, and a best-effort crawl of the diocese's own website. Caches results in SQLite. Press `L` to reroll, `P` to render a shareable PNG card (landscape, portrait, square, or mobile). Also available standalone: [coderanger76/get-diocese](https://github.com/coderanger76/get-diocese). |
| `C` | **GET-CATHOLIC** | Daily Catholic reading drawn from a curated Wikipedia pool — Doctors of the Church, Popes, Church Fathers, Ecumenical Councils, Marian Apparitions, and more. Same article all day (date-seeded), refreshes at midnight. Pool rebuilds weekly. Press `L` for a bonus read. |

### LOCAL
| Key | Module | Description |
|-----|--------|-------------|
| `0` | **GET-RENTALS** | Craigslist rental listing tracker. Pulls and parses rental alert emails from iCloud, stores listings in SQLite, and displays current inventory with price trends. |

---

## Requirements

- macOS (uses `termios`/`tty` for raw keypress handling)
- Python 3.10+ (tested on 3.14)
- [Homebrew](https://brew.sh/) for installing Python if needed

---

## Installation

**1. Clone the repo**

```bash
git clone https://github.com/coderanger76/currents.git
cd currents
```

**2. Run the setup script**

This creates a virtual environment and installs dependencies for each module:

```bash
chmod +x setup.sh
./setup.sh
```

**3. Set your API keys**

Copy the example env file and follow the links inside to get each free key:

```bash
cp .env.example .env
```

Then add your keys to `~/.zshrc` (or `~/.bash_profile`):

```bash
export NYT_API_KEY=your_key_here
export FRED_API_KEY=your_key_here
export NASA_API_KEY=your_key_here
export OPENWEATHER_API_KEY=your_key_here
```

Reload your shell: `source ~/.zshrc`

**4. Launch**

```bash
./currents/currents
```

---

## API Keys

Five modules require a free API key. The others (GET-HN, GET-OIL, GET-DIOCESE, GET-CATHOLIC, GET-SAINT, GET-SAINTS, GET-LITURGY) need no key at all.

| Key | Service | Free tier |
|-----|---------|-----------|
| `NYT_API_KEY` | [NY Times Developer](https://developer.nytimes.com/get-started) | 500 req/day |
| `FRED_API_KEY` | [St. Louis Fed / FRED](https://fred.stlouisfed.org/docs/api/api_key.html) | Unlimited |
| `NASA_API_KEY` | [NASA APIs](https://api.nasa.gov/) | 1,000 req/day (`DEMO_KEY` works with lower limits) |
| `OPENWEATHER_API_KEY` | [OpenWeatherMap](https://openweathermap.org/api) | 1,000 req/day |
| `EIA_API_KEY` | [EIA Open Data](https://www.eia.gov/opendata/register.php) | Unlimited |

---

## How It Works

Each module is a self-contained directory with its own virtual environment and a shell launcher script. The `currents` launcher is a Python script that renders the dashboard menu and spawns the selected module as a subprocess — so each app runs independently and returns cleanly when you press any key.

```
currents/               ← launcher (main menu)
get-news/               ← NY Times module
get-hn/                 ← Hacker News module
get-stocks/             ← Markets module
spot_oil/               ← Oil prices module
get-fed/                ← Federal Reserve module
weather_checker/        ← Weather module
get-apod/               ← NASA module
get-saint/              ← Liturgical calendar module
get-saints/             ← Franciscan Media module
get-diocese/            ← US Diocese explorer module
get-liturgy/            ← Liturgical calendar + readings module
get-gas/                ← California pump prices module
get-catholic/           ← Catholic daily reading module
craigslist_rental_tracker/  ← Rental listings module
setup.sh                ← One-shot venv installer
.env.example            ← API key template
```

**GET-DIOCESE** maintains a SQLite database of all 183 US Catholic dioceses (Latin and Eastern rites), fetches bishop and statistical data from Wikipedia's structured infoboxes, and does a best-effort crawl of each diocese's official website for history and about text. The database self-corrects stale URLs on each visit.

**GET-CATHOLIC** bootstraps a reading pool from ten curated Wikipedia categories on first run, stores article titles in SQLite, and uses the date as a seed so the same article appears all day. The pool refreshes every seven days.

---

## Tech Stack

- **Python 3** — all modules
- **requests** — HTTP across all modules
- **BeautifulSoup4** — scraping (saints, diocese websites, oil prices)
- **yfinance** — stock and market data
- **SQLite** (stdlib `sqlite3`) — local caching for diocese, Catholic reading, and rentals
- **Wikipedia MediaWiki API** — diocese and Catholic reading data (no key required)
- **ANSI escape codes** — all terminal formatting, no third-party TUI library

---

## Notes

- All paths are relative, so the repo works from any directory on any machine.
- Virtual environments are gitignored — `setup.sh` recreates them after cloning.
- SQLite databases are gitignored — they're generated at runtime and are personal to your machine.
- The craigslist module requires an iCloud email account configured to receive Craigslist alerts. Copy `craigslist_rental_tracker/config.example.py` to `config.py` and fill in your details.

---

*Built on macOS. Inspired by Bloomberg Terminal aesthetics.*
