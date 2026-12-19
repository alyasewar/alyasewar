# Enable your private + public language dashboard

1. Create a fine-grained personal access token at https://github.com/settings/personal-access-tokens/new.
2. Choose resource owner **alyasewar**, repository access **All repositories** (so private and newly created repositories are included), and under **Repository permissions** add one read-only permission such as **Commit statuses: Read-only** (GitHub requires at least one repository permission to attach **Metadata: Read-only** and keep **All repositories** instead of reverting to public-only). Set an expiration you are comfortable renewing (e.g. 1 year). No code contents or write permission is needed for reading language totals.
3. At https://github.com/alyasewar/alyasewar/settings/secrets/actions create a repository secret named **PROFILE_STATS_TOKEN** and paste the token there. Do not put it in the README or chat.
4. Open https://github.com/alyasewar/alyasewar/actions/workflows/languages.yml and select **Run workflow** on `main`.

## How the estimation works

The workflow refreshes daily at approximately **07:23 Dubai time** (`03:23 UTC`); GitHub may delay scheduled jobs. It analyzes all token-accessible repositories owned by `alyasewar` (public, private, and archived), excluding forks, empty repositories, and this profile repository. Organization repositories are not included.

Instead of summing raw bytes—where a single vendored library, generated bundle, or monorepo can dominate the entire chart—each repository contributes through an outlier-resistant formula:

- **Per-repo normalization**: every repository's language mix is first converted to shares summing to 100%, so no single massive repository can overwhelm dozens of other projects.
- **Log-scaled project size (1 MB cap)**: larger projects carry more weight than tiny test snippets via `min(log10(KB + 1), 3.0)`, capping single-repo size influence at ~1 MB.
- **Gentle recency & archive weighting**: recently pushed repositories receive higher weight (smooth exponential decay toward a 0.45 floor) and archived repositories are scaled by `0.60`, keeping historical breadth while highlighting active work.

## Privacy & publishing

Only language names, aggregate weighted percentages, aggregate repository counts (total, public/private split, 90-day active count), aggregate 12-month activity counts, and the UTC update date are published to `assets/header-dark.svg`, `assets/header-light.svg`, `assets/languages-dark.svg`, `assets/languages-light.svg`, and `assets/languages.svg`. Private repository names, URLs, source code, and per-repository breakdowns are never written to the SVGs, README, or workflow logs.

The README header `assets/poster.svg` (rendered by `scripts/poster.py` over the paper image `assets/poster-paper.jpg`) also lists your most recently pushed **public** repositories and a peak-hours window computed from the timestamps of your own commits to **public** repositories. Private repositories only ever contribute aggregate counts and percentages to it.

The built-in `GITHUB_TOKEN` commits the updated SVGs and `README.md` to this profile repo. An API failure leaves the last published visuals unchanged; expired tokens must be renewed. GitHub can disable scheduled workflows in public repositories after 60 days without activity—re-enable the workflow if needed.

References: https://docs.github.com/en/rest/repos/repos#list-repository-languages and https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule
