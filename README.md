# OMS Workout Groups

Auto-updating list of Oregon Masters Swimming workout groups (Oregon plus the Vancouver, WA area) for swimoregon.org.

## How it works

1. Every Monday morning, GitHub Actions runs `scraper/update_clubs.py`.
2. The script reads the [USMS Club Finder](https://www.usms.org/clubs) (250 miles around Beaverton), opens each club's page, keeps clubs with a pool in Oregon or within 30 miles of Portland in Washington, and saves `data/clubs.json` sorted A–Z.
3. The widget on swimoregon.org loads `data/clubs.json` from this repo every time someone views the page. New clubs, changed practice times and new contacts show up automatically.

If USMS can't be reached, or the run finds fewer than 15 clubs, the run stops and the previous data stays in place. The widget also has a built-in copy of the list, so it still shows clubs if GitHub is unreachable.

## Files

| File | Purpose |
| --- | --- |
| `data/clubs.json` | The club list (updated weekly by the bot). |
| `scraper/update_clubs.py` | The weekly updater. |
| `.github/workflows/update-clubs.yml` | The weekly schedule (Mondays, 14:17 UTC). |

The widget code itself lives on the swimoregon.org page. It reads `https://raw.githubusercontent.com/pkwindrath/oms-workout-groups/main/data/clubs.json`.

## Common tasks

- **Update now:** Actions tab → "Update club list" → Run workflow.
- **See whether last week's update worked:** Actions tab. A green check means it worked. GitHub emails the repo owner when a run fails.
- **Change the region rules or the Washington radius:** edit the constants at the top of `scraper/update_clubs.py`.

The repo must stay **public** so the widget can read `data/clubs.json`. Everything in it is already public on usms.org.
