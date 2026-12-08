import sqlite3
import os
from fetch_jobs import fetch_gtme_jobs_cached
from llm_call import suggest_build
from slack_message import send_to_slack

DATA_DIR = os.getenv("DATA_DIR", ".")
DATABASE_FILE = os.path.join(DATA_DIR, "jobs.db")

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
            description TEXT,
            answer TEXT,
            processed_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    return connection


def already_processed(job_id):
    connection = sqlite3.connect("jobs.db")
    row = connection.execute(
        "SELECT 1 FROM processed_jobs WHERE job_id = ?", (job_id,)
    ).fetchone()
    connection.close()
    return row is not None

def job_to_text(job):
    return (
        f"Title: {job['title']}\n"
        f"Company: {job['company']['name']} ({job['company'].get('website')})\n"
        f"Workplace: {job.get('workplace_type')}, level: {job.get('experience_level')}\n"
        f"Link: {job.get('listing_url')}\n\n"
        f"{job.get('description', '')}"
    )

def is_near_duplicate(description, seen_descriptions):
    words = set(description.lower().split())
    for seen in seen_descriptions:
        seen_words = set(seen.lower().split())
        overlap = len(words & seen_words) / len(words | seen_words)
        if overlap > 0.6:
            return True
    return False


def load_seen_descriptions():
    connection = sqlite3.connect("jobs.db")
    rows = connection.execute("SELECT description FROM processed_jobs").fetchall()
    connection.close()
    return [row[0] for row in rows if row[0]]


def mark_processed(job, answer):
    connection = sqlite3.connect("jobs.db")
    connection.execute(
        "INSERT OR IGNORE INTO processed_jobs (job_id, company, title, description, answer) VALUES (?, ?, ?, ?, ?)",
        (job["id"], job["company"]["name"], job["title"], job["description"], answer),
    )
    connection.commit()
    connection.close()


def run_daily():
    setup_database()
    jobs = fetch_gtme_jobs_cached()
    seen_descriptions = load_seen_descriptions()

    jobs_to_process = []
    for job in jobs:
        if already_processed(job["id"]):
            continue
        if is_near_duplicate(job["description"], seen_descriptions):
            print(f"Skipping {job['company']['name']}: same ad as one already seen")
            continue
        jobs_to_process.append(job)
        seen_descriptions.append(job["description"])
        if len(jobs_to_process) == MAX_JOBS_PER_RUN:
            break

    print(f"{len(jobs_to_process)} new jobs to process")

    for job in jobs_to_process:
        print(f"\n=== {job['title']} at {job['company']['name']} ===")
        answer = suggest_build(job_to_text(job))
        send_to_slack(job, answer)
        mark_processed(job, answer)


run_daily()