import os # operating system (computer environment)
import requests # Library for sending HTTP requests (GET, POST etc.# ) to APIs
import json
from dotenv import load_dotenv # Loads the variables in .env so os.getenv can read them
from datetime import date, timedelta # importing date and time
import time

# settings
DATA_DIR = os.getenv("DATA_DIR", ".")
CACHE_FILE = os.path.join(DATA_DIR, "jobs_cache.json")
CACHE_MAX_AGE_HOURS = 12
SEARCH_TERMS = ["GTM Engineer", "Go-To-Market Engineer"]
DAYS_BACK = 30            # first run: last week. Later, daily runs can use 2
MAX_PAGES_PER_SEARCH = 2

load_dotenv()
api_key = os.getenv("RAPIDAPI_KEY") # Gets the API key from the env file

# Headers: my API key (proves I'm allowed in) and which API on RapidAPI I'm calling
headers = {"x-rapidapi-key": api_key,
           "x-rapidapi-host": "ats-jobs-db.p.rapidapi.com"
           }

url = "https://ats-jobs-db.p.rapidapi.com/api/jobs"


# Fetches every page of results for one search, and returns all the jobs in one list, the params allows us to get the data we need from the API
def fetch_all_pages(search_term, days_back): # Search term could be SDR or BDR
    posted_after = (date.today() - timedelta(days=days_back)).isoformat()
    params = {
        "q": '"' + search_term + '"',
        "location": "United Kingdom",
        "posted_after": posted_after,
        "employment_type": "full-time",
        "search_description": "false",
        "include_fields": "description",
        "include_facets": "",
        "page_size": "100",
        "page": "1",
    }

    all_jobs = []
    page = 1
    total_pages = 1

    # Each page is one API request (100 jobs). The first answer says how many pages there are.
    while page <= total_pages and page <= MAX_PAGES_PER_SEARCH:
        params["page"] = str(page)
        response = requests.get(url, headers=headers, params=params, timeout=60)
        if response.status_code != 200:
            # Raise instead of returning half the jobs, so a failed fetch is never counted as a successful run
            raise RuntimeError(f"Jobs API failed on page {page} of '{search_term}': "
                               f"{response.status_code} {response.text[:200]}")
        data = response.json()
        all_jobs.extend(data["jobs"])
        total_pages = data.get("total_pages") or 1
        print(f"'{search_term}': page {page} of {total_pages} ({data.get('total')} jobs in total)")
        page += 1

    if total_pages > MAX_PAGES_PER_SEARCH:
        print(f"Stopped at {MAX_PAGES_PER_SEARCH} pages for '{search_term}' (safety cap) - "
              f"{total_pages - MAX_PAGES_PER_SEARCH} page(s) not fetched")
    return all_jobs


def fetch_gtme_jobs(days_back=DAYS_BACK):
    jobs_by_id = {}
    for search_term in SEARCH_TERMS:
        for job in fetch_all_pages(search_term, days_back):
            jobs_by_id[job["id"]] = job      # same id = same job, so it's only kept once
    print(f"{len(jobs_by_id)} unique GTM jobs found")
    return list(jobs_by_id.values())

def cache_is_fresh(path):
    if not os.path.exists(path):
        return False
    age_in_hours = (time.time() - os.path.getmtime(path)) / 3600
    return age_in_hours < CACHE_MAX_AGE_HOURS

def fetch_gtme_jobs_cached():
    if cache_is_fresh(CACHE_FILE):
        print("Using cached jobs (delete jobs_cache.json to fetch fresh ones)")
        with open(CACHE_FILE) as cache:
            return json.load(cache)
    jobs = fetch_gtme_jobs()
    with open(CACHE_FILE, "w") as cache:
        json.dump(jobs, cache, indent=2)
    return jobs

