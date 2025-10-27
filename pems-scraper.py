"""
Caltrans PeMS Data Scraper
--------------------------

Author: Alex Wang
Description:
    This script logs into the Caltrans PeMS (Performance Measurement System) website
    and downloads loop detector data (flow, speed, occupancy) as XLS files.

    The user specifies a list of station IDs, date range, and day-of-week (e.g., Tuesdays),
    and the script downloads data for each matching day.

    The script is designed for research use and to facilitate reproducible data collection
    from PeMS within Caltrans data policies.

Usage:
    - Configure the parameters under "USER CONFIGURATION".
    - Run: `python pems_scraper.py`
"""

import os
import time
import logging
import datetime
from urllib.parse import urlencode
import requests
import pytz


# USER CONFIGURATION

# --- PeMS account credentials ---
USERNAME = os.getenv("PEMS_USERNAME", "your_email@example.com")
PASSWORD = os.getenv("PEMS_PASSWORD", "your_password_here")

# --- Data collection settings ---
STATION_IDS = [1203506]           # List of station IDs to download
START_DATE_STR = "2011-01-01"     # Beginning of date range (YYYY-MM-DD)
END_DATE_STR   = "2017-12-31"     # End of date range (YYYY-MM-DD)
DAY_OF_WEEK    = 3                # Day of week (0=Mon, 6=Sun); 3 = Thursday
QUANTITY_FIRST = 'flow'
QUANTITY_SECOND = 'speed'

# --- Output configuration ---
OUTPUT_DIR     = "pems_downloads"  # Folder where XLS files are saved
DOWNLOAD_DELAY = 0.25                # Delay between requests (seconds)
MAX_ATTEMPTS   = 3                   # Retry attempts per download

# --- Timezone configuration ---
TIMEZONE       = "GMT"               # Timezone for data window alignment

# --- Base URL for PeMS ---
BASE_URL = "https://pems.dot.ca.gov/"


def login(session, username, password):
    """
    Log into PeMS with the provided credentials.

    Raises
    ------
    RuntimeError
        If login fails.
    """
    payload = {
        "username": username,
        "password": password,
        "login": "Login"
    }
    r = session.post(BASE_URL, data=payload)
    r.raise_for_status()
    if "Logout" not in r.text:
        raise RuntimeError("Login failed — check username/password.")
    print("Login successful.")


def generate_weekdays(start_date, end_date, dow, tz_name=TIMEZONE):
    """
    Generate timestamps for all specified weekdays within a date range.

    Parameters
    ----------
    start_date : datetime.date
    end_date   : datetime.date
    dow        : int
        Day of week (0=Monday, 6=Sunday)
    tz_name    : str
        Timezone name (default: GMT)

    Yields
    ------
    (date, start_timestamp, end_timestamp)
    """
    tz = pytz.timezone(tz_name)
    d = start_date
    while d <= end_date:
        if d.weekday() == dow:
            start_local = tz.localize(datetime.datetime(d.year, d.month, d.day, 0, 0, 0))
            end_local   = tz.localize(datetime.datetime(d.year, d.month, d.day, 23, 59, 59))
            s_ts = int(start_local.astimezone(pytz.UTC).timestamp())
            e_ts = int(end_local.astimezone(pytz.UTC).timestamp())
            yield d, s_ts, e_ts
        d += datetime.timedelta(days=1)


def build_export_url(station_id, s_ts, e_ts):
    """
    Build the PeMS export URL for a single station and time range.

    Parameters
    ----------
    station_id : int
    s_ts : int
        Start timestamp (UNIX UTC)
    e_ts : int
        End timestamp (UNIX UTC)

    Returns
    -------
    str
        A formatted URL for XLS export.

    dow variables indicate day of the week.

    tod variables indicate time of day.
    """
    params = {
        'report_form': '1',
        'dnode': 'VDS',
        'content': 'loops',
        'export': 'xls',
        'station_id': str(station_id),
        's_time_id': str(s_ts),
        'e_time_id': str(e_ts),
        'tod': 'all',
        'tod_from': '0',
        'tod_to': '0',
        'dow_0': 'on','dow_1': 'on','dow_2': 'on','dow_3': 'on',
        'dow_4': 'on','dow_5': 'on','dow_6': 'on',
        'holidays': 'on',
        'q': QUANTITY_FIRST, 'q2': QUANTITY_SECOND,
        'gn': '5min',
        'agg': 'on',
        'chart.x': '22',
        'chart.y': '13'
    }
    return BASE_URL + "?" + urlencode(params)


def download_one(session, url, out_file, attempts=MAX_ATTEMPTS):
    """
    Download a single XLS file with retry logic.

    Parameters
    ----------
    session : requests.Session
    url : str
    out_file : str
    attempts : int

    Returns
    -------
    str
        Path to saved file.

    Raises
    ------
    RuntimeError
        If all attempts fail.
    """
    for i in range(1, attempts + 1):
        try:
            with session.get(url, stream=True, timeout=60) as r:
                r.raise_for_status()
                with open(out_file, 'wb') as fh:
                    for chunk in r.iter_content(8192):
                        if chunk:
                            fh.write(chunk)
            return out_file
        except Exception as ex:
            logging.warning("Attempt %d failed for %s: %s", i, url, ex)
            time.sleep(1 + i)
    raise RuntimeError(f"Failed after {attempts} attempts: {url}")


def main():
    """Main execution routine."""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    start_date = datetime.date.fromisoformat(START_DATE_STR)
    end_date   = datetime.date.fromisoformat(END_DATE_STR)

    session = requests.Session()
    session.headers.update({'User-Agent': 'Mozilla/5.0 (pems-scraper/1.0)'})
    login(session, USERNAME, PASSWORD)

    for station in STATION_IDS:
        for dt, s_ts, e_ts in generate_weekdays(start_date, end_date, DAY_OF_WEEK):
            filename = f"{station}_{dt.isoformat()}.xls"
            out_file = os.path.join(OUTPUT_DIR, filename)
            if os.path.exists(out_file):
                print("SKIP (exists):", out_file)
                continue

            url = build_export_url(station, s_ts, e_ts)
            print(f"Downloading {dt.isoformat()} → {filename}")
            try:
                saved = download_one(session, url, out_file)
                print("Saved:", saved)
            except Exception as e:
                print("ERROR downloading", dt.isoformat(), ":", e)

            time.sleep(DOWNLOAD_DELAY)


if __name__ == "__main__":
    main()
