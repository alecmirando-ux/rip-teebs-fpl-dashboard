# RIP TEEBS — FPL Draft League Dashboard

A public, automatically refreshed dashboard for FPL Draft league **17512**.

## Publish it (one-time setup)

1. Create a new **public** repository on GitHub, e.g. `rip-teebs-fpl-dashboard`.
2. Upload the contents of this folder to the repository root. Keep the `.github/workflows/refresh-and-deploy.yml` file and its folder structure.
3. In the repository, open **Settings → Pages**. Under **Build and deployment → Source**, select **GitHub Actions**.
4. Open the **Actions** tab. Select **Refresh FPL Draft dashboard** and click **Run workflow** once.
5. When the run completes, open **Settings → Pages** to find the published URL. It will look like `https://YOUR-USERNAME.github.io/rip-teebs-fpl-dashboard/`.
6. Share that URL with the league. Everyone sees the same dashboard and can select any team in the manager deep-dive selector.

## Automatic updates

The workflow runs every six hours and can also be started manually from **Actions → Refresh FPL Draft dashboard → Run workflow**. It retrieves the league's current details from the FPL Draft API, recalculates the statistics from completed and scored fixtures, then republishes the site. Incomplete gameweeks are excluded. The page's **Refresh data** button reloads the latest published data; it does not trigger a new API fetch.

## Data and calculations

- League API: `https://draft.premierleague.com/api/league/17512/details`
- Average rank for / against: average weekly rank among all eight teams, with tied scores sharing average rank.
- Expected points against: average score of the other seven teams in that gameweek.
- Luck differential: actual head-to-head win-equivalents (win = 1, draw = 0.5) minus all-play expected win-equivalents. All-play expectation compares a manager's score with all seven other teams each gameweek.
- Volatility: population standard deviation of weekly points.

## Important

GitHub Pages sites are publicly accessible. The repository and dashboard contain league/team/manager display information, so only publish if the group is comfortable with that. No FPL login credentials or private account tokens are used.

## Added league analytics

The dashboard now includes five additional views:

1. **All-play table** — each manager's weekly score is compared with all seven opponents (3 points for a win, 1 for a draw), removing the effect of the scheduled opponent.
2. **Form and momentum** — latest 3/5/8-gameweek scoring averages, recent H2H form, and five-GW scoring momentum versus the preceding five GWs.
3. **Weekly luck / robbery tracker** — each GW's actual H2H result (win=1, draw=0.5, loss=0) minus all-play expected win-equivalents.
4. **Head-to-head matrix** — cumulative W-D-L for every manager pairing.
5. **Title race projection** — current H2H points plus expected points from remaining scheduled fixtures, using historical scoring averages and volatility to estimate match outcomes. This is a simple projection, not an official probability forecast.

The updater now includes remaining scheduled fixtures in `data.json` so the title-race projection refreshes alongside results.


## Draft Intelligence

The separate **Draft Intelligence** tab uses the seven manager-provided post-draft squad screenshots as the Gameweek 1 starting squads. `draft_config.json` stores those squad names and manager mappings. `update_draft_intelligence.py` resolves names to player IDs from the public Draft bootstrap endpoint, retrieves player Gameweek points from the public FPL event-live endpoint, retrieves league-wide Draft transactions and current element ownership, and builds `draft_intelligence.json`.

The tab reports original-squad points earned while each player was held, provisional transaction comparisons, and points scored by players while unowned. It does not infer draft round/pick order because the screenshots do not contain the draft board or pick sequence. Transaction result codes are not formally documented in this project: only raw code `a` is replayed provisionally, and the result is compared with current public ownership. If the ownership reconciliation reports mismatches, treat transfer rankings as provisional. Trades are not yet included in the replay.

The workflow now runs both the original league refresh and the Draft Intelligence build before deployment. No login cookies or private account credentials are used.
