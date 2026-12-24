# Subah – live daily digest
Shows **current price, all-time low and all-time high** (Yahoo Finance) for Indian and world markets.

## Setup (10 minutes)
1. Create a GitHub repo and upload these files.
2. Repo Settings > Pages > deploy from `main` branch (root). Your app is then at `https://<you>.github.io/<repo>/`.
3. Repo Settings > Secrets > Actions: add `GMAIL_USER` (your Gmail) and `GMAIL_APP_PASSWORD`
   (Google Account > Security > 2-Step Verification > App passwords).
4. Edit `config.json`: set `email_enabled` to `true` or `false`, your `to` address, and the tickers you want mailed.
5. Actions tab > "Daily digest" > Run workflow. After that it runs daily at 7 AM IST.

Email OFF (`false`) = no email is ever sent; `data.json` still refreshes for the web app.

## Run locally
    pip install -r requirements.txt && python digest.py && python -m http.server
Open http://localhost:8000
