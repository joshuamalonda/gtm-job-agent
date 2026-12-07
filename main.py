import sqlite3
from fetch_jobs import fetch_gtm_jobs_cached
from llm_call import suggest_build


MAX_JOBS_PER_RUN = 3   # keep it small while testing, so it can't run up a bill

def setup_database():
    connection = sqlite3.connect("jobs.db")
    connection.execute("""
        CREATE TABLE IF NOT EXISTS processed_jobs (
            job_id TEXT PRIMARY KEY,
            title TEXT,
            company TEXT,
            listing_url TEXT,
            date_posted TEXT,
            build_idea TEXT,
            processed_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    return connection


def already_processed(connection, job_id):
    row = connection.execute(
        "SELECT 1 FROM processed_jobs WHERE job_id = ?", (job_id,)
    ).fetchone()
    return row is not None


def job_to_text(job):
    return (
        f"Title: {job['title']}\n"
        f"Company: {job['company']['name']} ({job['company'].get('website')})\n"
        f"Workplace: {job.get('workplace_type')}, level: {job.get('experience_level')}\n"
        f"Link: {job.get('listing_url')}\n\n"
        f"{job.get('description', '')}"
    )


def run_daily():
    connection = setup_database()
    new_jobs = [job for job in fetch_gtm_jobs_cached() if not already_processed(connection, job["id"])]
    print(f"{len(new_jobs)} new jobs, processing up to {MAX_JOBS_PER_RUN}")

    for job in new_jobs[:MAX_JOBS_PER_RUN]:
        print(f"\n=== {job['title']} at {job['company']['name']} ===")
        build_idea = suggest_build(job_to_text(job))
        connection.execute(
            "INSERT INTO processed_jobs (job_id, title, company, listing_url, date_posted, build_idea) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (job["id"], job["title"], job["company"]["name"],
             job.get("listing_url"), job.get("date_posted"), build_idea),
        )
        connection.commit()


run_daily()