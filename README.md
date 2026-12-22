# Boomkat End of Year Charts in machine-readable format


This is a collection of the end of year lists from [Boomkat](https://boomkat.com/) in a machine-readable format.

The lists are available as SQLite database with a joined dump and individual chart CSV files:

- [boomkat.db](boomkat.db) (SQLite database)
- [boomkat.db.csv](boomkat.db.csv) (CSV file)
- [`csv/raw/`](csv/raw/) (CSV files for each chart)

The database is structured as follows:

| Table | One row per | Columns |
|---|---|---|
| `curators` | curator name | `id`, `name`, `name_key` |
| `charts` | chart | `id`, `curator_id`, `year`, `type`, `url` |
| `items` | release or other entry (from a chart) | `id`, `shop_item_id`, `artist`, `release`, `label`, `genre`, `title_full`, `description`, `boomkat_url`, `img_url` |
| `chart_items` | entry on a chart | `id`, `chart_id`, `item_id`, `position`, `rank`, `curator_comment` |

## Notes

The data is kept as close to the Boomkat pages as possible. A few things to be aware of:

- **`charts.id`** is the ID from the Boomkat chart URLs. From 2026 on there are no IDs in the URLs anymore, so the IDs are made up here (year + position on the index page, e.g. `2026001`).
- **`curators.name_key`** is the curator's name in lowercase with underscores (e.g. `annie_hogan`). It helps to find curators that show up under different spellings (e.g. `Annie Hogan` and `ANNIE HOGAN`).
- **`items.shop_item_id`** is the ID from the Boomkat shop link (empty if there is none).
- **`chart_items.rank`** is empty for unranked charts, `chart_items.position` is always the order on the page.
- **`items.genre` and `chart_items.curator_comment`** are only available from 2026 on.


## Code

Most of the code is a few years old but seems to work still. It relies on Selenium and an undetected Chromedriver. If you want to re-create this database, you can run the following commands:

```bash
# Install dependencies
pip install -r requirements.txt
# Save the chart pages to html/ (pages that are already there are skipped)
python boomkat.py
# Build the database and the CSV files from the saved pages
python build.py
```
