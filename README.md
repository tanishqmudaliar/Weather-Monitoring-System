# Weather Monitoring System

A modern, responsive web application for monitoring real-time weather conditions and forecasts powered by the OpenWeatherMap API.

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.1.3-000000?logo=flask&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Enabled-2496ED?logo=docker&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-yellow.svg)
![Deploy](https://img.shields.io/badge/Deploy-Automated-brightgreen.svg)
![PythonAnywhere](https://img.shields.io/badge/Hosted-PythonAnywhere-orange.svg)

**[Live Demo](https://tanishqmudaliar.pythonanywhere.com)** | **[Auto-Renew Bot](https://github.com/tanishqmudaliar/PythonAnywhere-Auto-Renew)**

---

## Table of Contents

- [Overview](#overview)
- [Features](#features)
- [Tech Stack](#tech-stack)
- [Architecture](#architecture)
- [Getting Started](#getting-started)
  - [Prerequisites](#prerequisites)
  - [Docker Setup (Recommended)](#-docker-setup-recommended---zero-configuration)
  - [Local Development (Without Docker)](#-local-development-without-docker)
  - [PythonAnywhere Deployment](#pythonanywhere-deployment)
- [API Reference](#api-reference)
- [Project Structure](#project-structure)
- [Configuration](#configuration)
- [Usage](#usage)
- [Related Repositories](#related-repositories)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)
- [License](#license)
- [Credits](#credits)

---

## Overview

Weather Monitoring System is a full-stack weather application that provides real-time weather data and 5-day forecasts for any city worldwide. Built with Flask and vanilla JavaScript, it features a modern UI with interactive charts, unit conversion, and geolocation support.

Pushes to `master` run automated tests before deployment. The independent [PythonAnywhere-Auto-Renew](https://github.com/tanishqmudaliar/PythonAnywhere-Auto-Renew) workflow handles account renewal.

---

## Features

### Current Weather

- Real-time weather data for any city worldwide
- Temperature, feels-like, humidity, pressure, and wind metrics
- Pressure readings: atmospheric, sea level, and ground level (hPa)
- UV index via Open-Meteo API integration
- Sunrise/sunset times with timezone support
- **Weather Alerts**: Automatic warnings for severe conditions (thunderstorms, heavy rain, snow, fog, tornadoes)
- Air quality index (AQI) with full pollutant breakdown (PM2.5, PM10, O₃, NO₂, NO, SO₂, CO, NH₃)

### 5-Day Forecast

- Extended weather predictions with 3-hour intervals
- Interactive temperature trend charts (Chart.js)
- Daily summaries with average temperature and humidity
- Precipitation probability and rain/snow forecasts

### User Experience

- **Unit Toggle**: Switch between Metric (°C) and Imperial (°F)
- **Geolocation**: Auto-detect user's current location
- **Responsive Design**: Optimized for desktop, tablet, and mobile
- **Modern UI**: Clean interface with Font Awesome icons

### DevOps

- Tested, signed GitHub Actions deployments and revision checks
- Private deployment history and worker startup logs
- Auto-renewal integration for free-tier hosting
- Docker containerization for easy local development

---

## Tech Stack

| Layer                | Technologies                             |
| -------------------- | ---------------------------------------- |
| **Backend**          | Python 3.10+, Flask 3.1.3                 |
| **Frontend**         | HTML5, CSS3, JavaScript (ES6+), Chart.js |
| **APIs**             | OpenWeatherMap, Open-Meteo (UV Index)    |
| **Containerization** | Docker, Docker Compose                   |
| **Deployment**       | PythonAnywhere                           |
| **CI/CD**            | GitHub Actions                           |

---

## Architecture

```mermaid
flowchart TD
    A[PR, master push or manual run] --> B[CI on Python 3.10 to 3.13]
    B -->|Failure| C[Stop]
    B -->|Passing PR or non-master run| D[Tests only]
    B -->|Passing master push or dispatch| E[Serialized Production job]
    E --> F[Signed POST /github-webhook]
    F --> G[Validate request and acquire file lock]
    G --> H[Check clean master and fetch origin]
    H -->|Tested SHA equals tip| I[Fast-forward and touch WSGI]
    H -->|Conflict| C
    I --> J[New worker captures its revision]
    J --> K[Actions checks health, homepage, CSS and JS]
    K -->|Mismatch after retries| C
    K -->|Verified| L[Deployment complete]
```

---

## Getting Started

### Prerequisites

- **For Docker (Recommended)**: [Docker Desktop](https://www.docker.com/products/docker-desktop/) installed
- **For Local Development**: Python 3.10+ and OpenWeatherMap API key ([Get one free](https://home.openweathermap.org/api_keys))

---

## 🐳 Docker Setup (Recommended - Zero Configuration)

The easiest way to run the Weather Monitoring System locally is with Docker. No Python installation or dependency management required!

### Quick Start

1. **Clone the repository**

```bash
   git clone https://github.com/tanishqmudaliar/Weather-Monitoring-System.git
   cd Weather-Monitoring-System
```

2. **Create environment file**

```bash
   cp .env.example .env
```

3. **Add your OpenWeather API key**

   Edit `.env` and replace the placeholder:

```env
   OPENWEATHER_API_KEY=your_actual_api_key_here
```

Get your free API key from [OpenWeatherMap](https://home.openweathermap.org/api_keys)

4. **Start the application**

```bash
   docker compose up -d
```

5. **Access the application**

   Open your browser: **http://localhost:5000**

### Docker Commands Reference

| Command                        | Description                                         |
| ------------------------------ | --------------------------------------------------- |
| `docker compose up -d`         | Start the application in background (detached mode) |
| `docker compose down`          | Stop and remove the application container           |
| `docker compose logs -f`       | View real-time application logs                     |
| `docker compose restart`       | Restart the application                             |
| `docker compose ps`            | Check container status                              |
| `docker compose down -v`       | Stop and remove container + delete all data/logs    |
| `docker compose up --build -d` | Rebuild and start (after code changes)              |

### Docker Troubleshooting

**Port 5000 already in use?**

Edit `docker-compose.yml` and change the port mapping:

```yaml
ports:
  - "8080:5000" # Now access at http://localhost:8080
```

**Container won't start?**

```bash
# Check logs for errors
docker compose logs weather-app

# Rebuild the container
docker compose down
docker compose up --build -d
```

**Can't connect to http://localhost:5000?**

- Ensure Docker Desktop is running
- Check container health: `docker compose ps`
- Verify the container shows as "Up" and "healthy"
- Check your `.env` file has a valid API key

**Need to update code?**

```bash
# After making code changes
docker compose restart  # Quick restart
# OR
docker compose up --build -d  # Full rebuild
```

---

## 💻 Local Development (Without Docker)

If you prefer to run without Docker or need to develop/debug the application:

### Prerequisites

- Python 3.10+
- OpenWeatherMap API key ([Get one free](https://home.openweathermap.org/api_keys))

### Setup Steps

1. **Clone the repository**

```bash
   git clone https://github.com/tanishqmudaliar/Weather-Monitoring-System.git
   cd Weather-Monitoring-System
```

2. **Create and activate a virtual environment** (recommended)

```bash
   python -m venv venv

   # Windows
   venv\Scripts\activate

   # macOS/Linux
   source venv/bin/activate
```

3. **Install dependencies**

```bash
   pip install -r requirements.txt
```

4. **Configure environment variables**

   Create a `.env` file in the project root:

```env
   OPENWEATHER_API_KEY=your_api_key_here
```

5. **Run the application**

```bash
   python app.py
```

6. **Open your browser**

   Navigate to `http://127.0.0.1:5000`

---

## PythonAnywhere Deployment

### What runs automatically

`ci.yml` runs directly on pull requests to preserve the required check names. For pushes to `master` and manual runs, `deploy.yml` calls that same workflow once. It compiles the sources, checks installed dependencies and runs the offline suite on Python 3.10–3.13. Only a passing push or manual run on this repository's `master` can enter Production. CodeQL and Dependabot run separately.

The Actions client signs the exact JSON bytes containing `repository`, `ref`, `sha` and a Unix timestamp with HMAC-SHA256. Only `tanishqmudaliar/Weather-Monitoring-System`, `refs/heads/master`, a full lowercase commit ID and a timestamp within five minutes are accepted. There is no need to create a GitHub repository webhook.

Under a nonblocking file lock the server checks the working tree, fetches master and compares the tested SHA with the fetched tip. It fast-forwards to that specific SHA and touches the existing WSGI file. A repeated request skips the reload if the worker already runs that revision. The worker records its revision at startup so an old process cannot pass verification by reading the new checkout on each request.

Actions allows 90 seconds for the webhook, then polls for up to 150 seconds with five-second pauses and individual verification timeouts of up to eight seconds. It checks the worker revision, WeatherPro homepage and the bytes of both versioned assets. The client has a 250-second overall deadline. A dropped connection during reload can recover through verification. Explicit HTTP failures fail the job. Server history records the reload request, runtime logs record worker startup, and Actions records the final external verification.

### Credentials and host

| Location | Required configuration |
| --- | --- |
| GitHub → Settings → Environments → Production | One secret named `WEBHOOK_SECRET`. Restrict deployment branches to `master`. No custom variables required. |
| PythonAnywhere | Matching private `~/.weather-deploy/secret`, accessible only to the account |
| Application `.env` | Preserve `OPENWEATHER_API_KEY` and all unrelated application settings |
| Web tab | Python 3.10, virtualenv `/home/tanishqmudaliar/.virtualenvs/weather-env`, working directory `/home/tanishqmudaliar/` |
| Public site | https://tanishqmudaliar.pythonanywhere.com |

Actions supplies `GITHUB_REPOSITORY`, `GITHUB_REF` and `GITHUB_SHA`. The site URL is public and fixed in `.github/deploy.py`. The old repository secret `PYTHONANYWHERE_WEBHOOK_URL` and Production variable `URL` are unused by this workflow. An environment secret of the same name takes precedence over the old repository-level `WEBHOOK_SECRET`.

The revised app and scheduled script no longer require `GITHUB_WEBHOOK_SECRET`, `PYTHONANYWHERE_API_TOKEN` or `PYTHONANYWHERE_USERNAME` in the environment or `.env`. Leave existing credentials intact during migration. After verification, audit other consumers before separately retiring any duplicate or unused settings. Never revoke a shared token as part of this migration. PythonAnywhere-Auto-Renew retains its own account credentials and schedule.

### One-time migration of the existing site

1. Plan a maintenance window. Pause the old PythonAnywhere scheduled `sync_logs.py` task and wait for running jobs to finish **before merging**. Stop other pushes during bootstrap. Run the PR tests. The old webhook cannot process the new protocol. The first master run may pass CI and fail deployment until bootstrap is complete. Do not rerun the old workflow. If desired, hold the Production job with an environment approval during this window.
2. In a PythonAnywhere Bash console, verify the Web tab values above and run the following in order. Use the same console throughout. If a check fails, stop and investigate. A clean checkout is required. The backup directory is private and unique.

```bash
set -euo pipefail
umask 077
repo=/home/tanishqmudaliar/Weather-Monitoring-System
state="$HOME/.weather-deploy"
wsgi=/var/www/tanishqmudaliar_pythonanywhere_com_wsgi.py
py="$HOME/.virtualenvs/weather-env/bin/python"
test "$(whoami)" = tanishqmudaliar
cd "$repo"
test "$(git branch --show-current)" = master
test -z "$(git status --porcelain)"
test -f "$wsgi" && test -w "$wsgi" || exit 1
"$py" -c 'import sys; assert sys.version_info[:2] == (3, 10)'
mkdir -p "$state"
chmod 700 "$state"
backup=$(mktemp -d "$state/before.XXXXXXXX")
git rev-parse HEAD > "$backup/revision"
cp -p "$wsgi" "$backup/wsgi.py"
if test -d .github/logs; then cp -a .github/logs "$backup/logs"; fi
"$py" -m pip freeze > "$backup/packages.txt"
printf 'Private backup directory %s\n' "$backup"
```

3. Use a password manager to generate a new random 64-character hexadecimal value. Save it as the **Production** secret `WEBHOOK_SECRET` and paste that same value into the hidden prompt below. It never appears in shell history. The command refuses to overwrite an existing secret. If one already exists, confirm the matching credential in your password manager before continuing. Keep the old repository secret and server `.env` intact for recovery.

```bash
"$py" - <<'PY'
from getpass import getpass
from pathlib import Path
import re
secret = getpass("New Production WEBHOOK_SECRET (hidden): ").strip()
if not re.fullmatch("[a-fA-F0-9]{64}", secret):
    raise SystemExit("Expected 64 hexadecimal characters")
with (Path.home() / ".weather-deploy/secret").open("x") as out:
    out.write(secret)
PY
chmod 600 "$state/secret"
```

4. After the reviewed changes reach master and **all master CI tests pass**, copy the full tested SHA from Actions. Verify the remote and install the tested requirements in the Web tab's virtualenv. The commands refuse unexpected remote names, uncommitted changes, diverged history and superseded revisions. If the remote is an old repository name, review it privately and correct it to the canonical repository before proceeding.

```bash
case "$(git remote get-url origin)" in
  https://github.com/tanishqmudaliar/Weather-Monitoring-System|https://github.com/tanishqmudaliar/Weather-Monitoring-System.git|git@github.com:tanishqmudaliar/Weather-Monitoring-System.git) ;;
  *) echo "Review origin privately"; exit 1 ;;
esac
read -r -p 'Full tested master SHA: ' tested
[[ "$tested" =~ ^[0-9a-f]{40}$ ]]
git fetch --no-tags origin refs/heads/master
test "$(git rev-parse FETCH_HEAD)" = "$tested"
git merge-base --is-ancestor HEAD "$tested"
test -z "$(git status --porcelain)"
git show "$tested:requirements.txt" > "$state/requirements.txt"
"$py" -m pip install -r "$state/requirements.txt"
"$py" -m pip check
git merge --ff-only --no-overwrite-ignore "$tested"
test "$(git rev-parse HEAD)" = "$tested"
test -z "$(git status --porcelain)"
"$py" -c 'from app import app; assert app.test_client().get("/").status_code == 200'
```

5. Confirm the existing WSGI file imports the root-level app from the verified checkout. See [pythonanywhere_wsgi.py](pythonanywhere_wsgi.py) for the import snippet. Preserve existing environment initialization. Do not overwrite a working WSGI file. Touch it and wait for the live worker.

```bash
touch "$wsgi"
site=https://tanishqmudaliar.pythonanywhere.com
for attempt in {1..30}; do
  if curl -fsS --max-time 8 "$site/health" | "$py" -c 'import json,sys; d=json.load(sys.stdin); sys.exit(d.get("status")!="ok" or d.get("revision")!=sys.argv[1])' "$tested"; then
    break
  fi
  sleep 5
done
curl -fsS --max-time 8 "$site/health" | "$py" -c 'import json,sys; d=json.load(sys.stdin); assert d["status"]=="ok" and d["revision"]==sys.argv[1]' "$tested"
curl -fsS --max-time 8 "$site/" -o "$state/home.html"
grep -q '<h1>WeatherPro' "$state/home.html"
for asset in styles.css app.js; do
  path="/static/$asset?v=${tested:0:12}"
  grep -Fq "$path" "$state/home.html"
  curl -fsS --max-time 8 "$site$path" | cmp - "static/$asset"
done
```

6. In Actions → Test and deploy Weather → Run workflow, choose `master`. Confirm the job verifies the same revision. If the initial job was held, release it instead. Keep the obsolete log task disabled. The worker writes both logs directly under `~/.weather-deploy/`. Existing snapshots in `archive/` remain untouched. Old Git history still contains earlier log snapshots.

### Private log pages

After deploying the viewer, run this command in a PythonAnywhere Bash console to enable it or change its password.

```bash
cd /home/tanishqmudaliar/Weather-Monitoring-System
/home/tanishqmudaliar/.virtualenvs/weather-env/bin/python log_viewer.py
```

Enter a unique 16–128 character password twice at the hidden prompts. Use a password manager. Keep it separate from your PythonAnywhere login, deployment secret and weather keys. No GitHub or `.env` setting is needed. The command saves a salted password hash and session state under `~/.weather-deploy/viewer/`. Running it again invalidates previous sessions immediately. No reload is needed.

- [Deployment log](https://tanishqmudaliar.pythonanywhere.com/deployment-log) reads `history.log`. GitHub Actions records the final external verification.
- [Runtime log](https://tanishqmudaliar.pythonanywhere.com/runtime-log) reads worker starts from `runtime.log`. Use the PythonAnywhere error log for tracebacks.

The two HTTPS pages share a 15-minute sign-in. Refresh to read the full history, 25 entries per page, newest first in India Standard Time. Expand a deployment to see its steps. The viewer links the first matching startup to a reload of the same revision within five minutes. This is a timing match. Use GitHub Actions to confirm final website verification. Other starts can include manual reloads, tests or idle wake-ups.

Use **Download history.log** on Deployments or **Download runtime.log** on App starts. Each downloads the entire original file, including UTC timestamps and any private diagnostics omitted from the page. Store the files privately. Sign out when finished. Five failed attempts within a minute temporarily block new logins across browsers.

Before setup both URLs return 404. A 403 can mean the request did not use the configured HTTPS origin. For a 503, check permissions (700 for the private directories and 600 for `viewer/access.json`) and retry after any concurrent sign-in finishes.

No scheduled task is required for either log. PythonAnywhere Auto Renew runs independently.

### Future dependency changes

Normal code and asset updates require no console step. A change to `requirements.txt` is blocked before the merge until a maintainer prepares the exact dependency file. After CI passes, review the changes and use a maintenance window. Back up the environment first. The following assumes the current standalone pinned requirements format. Review any new local or nested requirements separately.

```bash
set -euo pipefail
umask 077
cd /home/tanishqmudaliar/Weather-Monitoring-System
state="$HOME/.weather-deploy"
py="$HOME/.virtualenvs/weather-env/bin/python"
read -r -p 'Full tested master SHA: ' tested
[[ "$tested" =~ ^[0-9a-f]{40}$ ]]
git fetch --no-tags origin refs/heads/master
test "$(git rev-parse FETCH_HEAD)" = "$tested"
"$py" -m pip freeze > "$(mktemp "$state/packages.XXXXXXXX")"
git show "$tested:requirements.txt" > "$state/requirements.txt"
"$py" -m pip install -r "$state/requirements.txt"
"$py" -m pip check
git rev-parse "$tested:requirements.txt" > "$state/requirements.blob"
```

Run the workflow manually on master. The receipt identifies the prepared Git blob. If packages are changed outside this procedure, invalidate the receipt by moving it to a private backup before the next deployment.

### Rollback and recovery

For a working webhook, revert the problematic change on a review branch, test it and merge the revert into master. This creates a new fast-forward revision. For merge commits choose the correct mainline when reverting. Apply the dependency procedure if needed.

If the worker cannot start, pause deployments and the scheduled task. Use the PythonAnywhere error log to diagnose startup. Restore compatible dependencies in the correct virtualenv if needed. Once the reviewed fix or revert is the tested master tip, use steps 4–6 from a clean checkout with the variables from step 2. If the WSGI file was edited, compare it privately against the saved copy and restore the known-good import configuration. Never automatically reset, clean or stash production changes. A failed check does not roll back files. Returning to the old deployment implementation also restores its public log endpoints and Git publisher, so keep the old task paused.

### Local validation

```bash
python -m pip install -r requirements.txt
python -m pip check
python -m unittest discover -v
```

Tests use temporary Git origins, simulated workers and mocked weather services. No production secret or network deployment is needed. Outside Git, health reports a null revision and the webhook is disabled.

---

## API Reference

### Weather Endpoints

| Endpoint               | Method | Parameters   | Description                      |
| ---------------------- | ------ | ------------ | -------------------------------- |
| `/`                    | GET    | —            | Main application page            |
| `/api/current-weather` | GET    | `location`   | Current weather data             |
| `/api/forecast`        | GET    | `location`   | 5-day / 3-hour forecast          |
| `/api/air-quality`     | GET    | `location`   | Air quality index and pollutants |
| `/api/reverse-geocode` | GET    | `lat`, `lon` | City name from coordinates       |

### Deployment Endpoint

| Endpoint          | Method | Description                                                                     |
| ----------------- | ------ | ------------------------------------------------------------------------------- |
| `/github-webhook` | POST | Signed deployment from Actions only |
| `/health` | GET | Startup revision and status, with caching disabled |
| `/deployment-log` and `/runtime-log` | GET, POST | Password-protected event views and session controls |

### Example Request

```bash
curl "https://tanishqmudaliar.pythonanywhere.com/api/current-weather?location=Mumbai"
```

### Example Response

```json
{
  "clouds": 0,
  "description": "Haze",
  "feels_like": 25.99,
  "humidity": 65,
  "icon": "50n",
  "weather_id": 721,
  "weather_main": "Haze",
  "location": "Mumbai, IN",
  "pressure": 1014,
  "pressure_sea_level": 1014,
  "pressure_grnd_level": 1013,
  "rain_1h": 0,
  "snow_1h": 0,
  "sunrise": 1769305456,
  "sunset": 1769345828,
  "temp_max": 25.99,
  "temp_min": 25.99,
  "temperature": 25.99,
  "timestamp": 1769351532,
  "timezone": 19800,
  "uv_index": 0.0,
  "visibility": 2500,
  "wind_direction": 300,
  "wind_gust": 2.57,
  "wind_speed": 2.57
}
```

---

## Project Structure

```
Weather-Monitoring-System/
├── .github/
│   ├── deploy.py               # Actions client
│   └── workflows/              # CI, deployment, CodeQL and Dependabot
├── deploy.py                   # Signed webhook and health
├── deploy_config.py            # Hosting and Git configuration
├── log_viewer.py               # Private log pages and password setup
├── log_history.py              # Groups requests and matches app starts
├── pythonanywhere_wsgi.py      # Import example
├── tests/                      # Offline regression and integration tests
├── static/
│   ├── app.js                  # Frontend JavaScript
│   ├── logs.css                # Private viewer styling
│   ├── styles.css              # CSS styling
│   └── favicon.ico             # Website icon
├── templates/
│   ├── logs.html               # Log sign-in and event tables
│   └── index.html              # Main HTML template
├── app.py                      # Flask weather application
├── requirements.txt            # Python dependencies
├── Dockerfile                  # Docker container configuration
├── docker-compose.yml          # Docker Compose orchestration
├── .dockerignore              # Docker ignore rules
├── .env                        # Environment variables (gitignored)
├── .env.example               # Environment template
├── .gitignore                  # Git ignore rules
├── LICENSE                     # MIT License
└── README.md                   # Project documentation
```

---

## Configuration

### Environment Variables

| Variable                   | Description                               | Required       |
| -------------------------- | ----------------------------------------- | -------------- |
| `OPENWEATHER_API_KEY`      | OpenWeatherMap API key                    | Yes            |

See [deployment credentials](#credentials-and-host) for the separate server secret.

### API Rate Limits

OpenWeatherMap free tier limits:

- 60 calls/minute
- 1,000,000 calls/month

---

## Usage

### Search for a City

1. Enter a city name in the search box
2. Click the search button or press Enter
3. View current weather and forecast data

### Use Geolocation

1. Click the location button (map marker icon)
2. Allow browser location access when prompted
3. Weather data for your current location will load automatically

### Switch Temperature Units

- Click **°C** for Celsius (Metric)
- Click **°F** for Fahrenheit (Imperial)
- All values update automatically

### View Forecast

1. Click the **Forecast** tab
2. View the temperature trend chart
3. Scroll through daily forecast cards

---

## Related Repositories

| Repository                                                                                | Purpose                          |
| ----------------------------------------------------------------------------------------- | -------------------------------- |
| [Weather-Monitoring-System](https://github.com/tanishqmudaliar/Weather-Monitoring-System) | Main application (this repo)     |
| [PythonAnywhere-Auto-Renew](https://github.com/tanishqmudaliar/PythonAnywhere-Auto-Renew) | Keeps the app alive on free tier |

---

## Troubleshooting

### "No OpenWeather API key found"

Ensure your `.env` file exists in the project root with a valid API key:

```env
OPENWEATHER_API_KEY=your_actual_api_key
```

### Location Not Found

- Check spelling of the city name
- Try adding a country code (e.g., "London,UK")
- Verify your internet connection

### Geolocation Not Working

- Allow location access in browser settings
- Use HTTPS or localhost
- Check browser console for errors

### Deployment troubleshooting

- **No deployment job** — Confirm a push or dispatch on `master`, successful matrix results and Production access. PRs only run tests.
- **400 / 413** — Check the client version and JSON body size. Do not send the full push event.
- **403** — Check the Production secret against your private credential manager, repository spelling, branch and system time. Never dump secrets or signatures.
- **409** — Check `git status --short --branch`, pending dependency preparation, concurrent runs and the latest master SHA. Preserve local work. Let the latest tested run deploy.
- **500 / 503** — Check the WSGI path, Git access, directory mode 700, secret mode 600 and the Web tab error log. Inspect `tail -n 30 ~/.weather-deploy/history.log` and `tail -n 30 ~/.weather-deploy/runtime.log` privately.
- **Revision mismatch** — Compare `git rev-parse HEAD` with `/health`. If the checkout advanced but the worker did not, repair startup errors and retry the current master run.
- **Asset mismatch** — The existing Web tab mapping is `/static/` → `/home/tanishqmudaliar/weather-app/static/`, different from the source directory. Preserve it during bootstrap. Compare versioned asset responses with the checkout using step 5. Investigate stale mappings or cache behavior before making any hosting change.

### Docker Issues

**"docker: command not found"**

- Install Docker Desktop from [docker.com](https://www.docker.com/products/docker-desktop/)
- Ensure Docker Desktop is running

**Container keeps restarting**

```bash
# Check what's wrong
docker compose logs weather-app

# Common issues:
# 1. Missing or invalid OPENWEATHER_API_KEY in .env
# 2. Port 5000 already in use (change port in docker-compose.yml)
# 3. Syntax error in .env file
```

**Changes to code not reflecting**

```bash
# Rebuild the container
docker compose down
docker compose up --build -d
```

**Need to see what's happening inside the container?**

```bash
# Access container shell
docker compose exec weather-app /bin/bash

# Or just view logs
docker compose logs -f weather-app
```

---

## Contributing

Contributions are welcome! Please feel free to submit pull requests or open issues for bugs and feature requests.

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

---

## License

This project is open source and available under the [MIT License](LICENSE).

---

## Credits

**Development Team:**

- Tanishq Mudaliar
- Hrshita Balakrishnan
- Saivel Konar
- Pranali Raut

**Acknowledgments:**

- [OpenWeatherMap](https://openweathermap.org/) — Weather data provider
- [Open-Meteo](https://open-meteo.com/) — UV index data
- [Chart.js](https://www.chartjs.org/) — Data visualization
- [Font Awesome](https://fontawesome.com/) — Icons
- [PythonAnywhere](https://www.pythonanywhere.com/) — Hosting platform
- [Docker](https://www.docker.com/) — Containerization platform

---

Made with ❤️ by [Tanishq Mudaliar](https://github.com/tanishqmudaliar)

**Stop tab-hopping for the forecast. One dashboard, every metric that matters. ⛅**
