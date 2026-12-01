# Living Life Unbounded — Cruise Brothers Deals Sync

Automatically fetches deals from **Cruise Brothers Picks** (`https://www.cruisebrothers.com/cb/brothers_picks/`), sorts them by starting price (low to high), publishes the top 5 to `data/deals.json` via GitHub Actions + GitHub Pages, and renders them inside Hostinger Website Builder with links to `http://lifeunbounded.cruisebrothers.com/cb/brothers_picks/`.

## Project Files

- `scraper/fetch_picks.py` — Zero-dependency Python 3.12 script that parses deal cards, sorts low-to-high, and writes `data/deals.json` (keeping existing data if a fetch fails).
- `.github/workflows/sync-deals.yml` — Runs daily at 11:00 UTC (and supports manual runs) to update `data/deals.json`.
- `data/deals.json` — Generated JSON feed consumed by the Hostinger widget.
- `widget/embed-snippet.html` — Self-contained HTML/CSS/JS snippet for Hostinger Website Builder's **Embed Code** element.

## Setup Instructions

### 1. Push to GitHub & Enable Pages
1. Create a **public** repository on GitHub (public repos get free GitHub Pages hosting and unlimited Actions minutes for public workflows).
2. Upload the contents of this folder to the repository's `main` branch.
3. In your GitHub repo, go to **Settings → Pages**:
   - **Source:** Deploy from a branch
   - **Branch:** `main` / `/ (root)` → Click **Save**
4. Go to **Actions** tab → enable workflows if prompted → click **Sync Cruise Brothers Picks** → **Run workflow** to verify it runs cleanly.
5. Your JSON feed will be live at:
   `https://<your-github-username>.github.io/<repo-name>/data/deals.json`

### 2. Embed in Hostinger Website Builder
1. Open `widget/embed-snippet.html` and replace `DEALS_JSON_URL` with your GitHub Pages URL from Step 1.
2. In Hostinger Website Builder, add a **Blank section** on your homepage, add a heading, and drag in an **Embed Code** element.
3. Paste the updated contents of `widget/embed-snippet.html` into the Embed Code element and click **Update Website**.

## Local Testing

```powershell
python scraper/fetch_picks.py
```
