# Saves the Boomkat end of year chart pages to html/. Pages that are already saved are skipped.
# Run build.py afterwards to build the database from the saved pages.

import os
import math
import time
import urllib.parse

from undetected_chromedriver import Chrome
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.by import By

from tqdm import tqdm

from parsing import HTML_FOLDER, INDEX_URL, html_file, parse_index

YEARS = [
    2018,
    2019,
    2020,
    2021,
    2022,
    2023,
    2024,
    2025,
    2026
]

driver = None


def fetch(url, selector):
    # load a page, wait until the selector is present and save the page

    global driver

    if driver is None:
        driver = Chrome()

    driver.get(url)

    WebDriverWait(driver, 120).until(EC.presence_of_element_located((By.CSS_SELECTOR, selector)))

    assert 'Boomkat' in driver.title

    with open(html_file(url), 'w') as f:
        f.write(driver.page_source)


if __name__ == '__main__':

    os.makedirs(HTML_FOLDER, exist_ok=True)

    for year in YEARS:

        print(f'Collecting charts for {year}')

        index_url = INDEX_URL.format(year=year)

        if not os.path.exists(html_file(index_url)):
            print(f'Requesting {index_url}')
            fetch(index_url, 'a[href*="/entries/"]')

        with open(html_file(index_url)) as f:
            charts = parse_index(f.read(), year)

        urls = [urllib.parse.urljoin('https://boomkat.com/', chart['url']) for chart in charts]
        to_fetch = [url for url in urls if not os.path.exists(html_file(url))]

        print(f'\t{len(urls) - len(to_fetch)} of {len(urls)} charts already saved')

        if not to_fetch:
            continue

        # wait longer between requests the fewer charts of the year are saved, to avoid cloudflare blocking
        pause = math.sqrt(abs(math.log(1 - len(to_fetch) / len(urls) + 0.001) * 100))

        for i, url in enumerate(tqdm(to_fetch)):

            time.sleep(pause)

            # every 10 charts, wait for a longer time
            if i % 10 == 0 and i != 0:
                time.sleep(pause)

            # retry 3 times in case of error
            for attempt in range(3):
                try:
                    fetch(url, '.chart-items')
                    break
                except Exception as e:
                    print(f'Error while requesting {url} (try {attempt + 1}): {e}')
                    if 'selenium' in str(e):
                        print('Waiting for a longer time...')
                        time.sleep(pause * 100)
            else:
                print(f'Giving up on {url}')

    if driver is not None:
        driver.quit()
