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
