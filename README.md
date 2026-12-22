# Boomkat End of Year in machine-readable format


This is a collection of the end of year lists from [Boomkat](https://boomkat.com/) in a machine-readable format.

The lists are available as SQLite database with a joined dump and individual chart CSV files:

- [boomkat.db](boomkat.db) (SQLite database)
- [boomkat.db.csv](boomkat.db.csv) (CSV file)
- [`csv/raw/`](csv/raw/) (CSV files for each chart)

## Structure

The database has four tables.

| Table | One row per | Columns |
|---|---|---|
| `curators` | curator name | `id`, `name` |
| `charts` | chart | `id`, `curator_id`, `year`, `type`, `url` |
| `items` | release or other entry | `id`, `shop_item_id`, `artist`, `release`, `label`, `genre`, `title_full`, `description`, `boomkat_url`, `img_url` |
| `chart_items` | entry on a chart | `id`, `chart_id`, `item_id`, `position`, `rank`, `curator_comment` |

`boomkat.db.csv` holds the four tables joined, with one row per entry on a chart. The files under `csv/raw/` hold the same rows split by chart.

## Notes on the data

- Chart IDs up to 2025 are the numbers Boomkat used in its chart URLs. Since 2026 the chart URLs contain a name instead of a number, so the chart IDs from 2026 on are assigned here. They consist of the year followed by the three-digit position of the chart on that year's index page (2026001 is the first chart listed for 2026).
- Item IDs are assigned here as running numbers. Entries with a link to the Boomkat shop are the same item when they link to the same release. Entries without a link (about 40 percent) are the same item only when artist and release text are identical apart from capitalization and spacing. Different spellings of one release are therefore different items.
- `shop_item_id` is Boomkat's own identifier of a release, taken from the shop link. Boomkat changed these identifiers in 2026. A release from 2026 is treated as the same item as an earlier one when the title part of the link and the artist are the same.
- `position` is the place of an entry on the chart page. `rank` is the number Boomkat shows next to it. Up to 2025 every chart was numbered. Since 2026 charts that a curator did not rank show no number and have an empty `rank`.
- Entries without a shop link are stored as the curator typed them. A label is only available for entries with a shop link. Entries that consist of a single text have that text in `artist` and an empty `release`.
- `description` is Boomkat's text on a release. In the pages saved up to 2025 it is cut off after a few lines.
- `genre` is Boomkat's genre tag and `curator_comment` is the text a curator wrote about an entry. Both exist on the pages from 2026 on.
- Curators are stored under the name shown on the chart. The same person can appear under several names across years.
- Item attributes come from the most recent chart that shows the item.
- The 2019 index page links to a chart named "Boomkat Charts" (ID 941) whose page has no entries. It is kept as a chart without entries and has no file under `csv/raw/`.

## Code

The code relies on Selenium and an undetected Chromedriver. `boomkat.py` saves the chart pages to `html/` and skips pages that are already saved. `build.py` builds the database and the CSV files from the saved pages.

```bash
# Install dependencies
pip install -r requirements.txt
# Save the chart pages
python boomkat.py
# Build the database and the CSV files
python build.py
```
