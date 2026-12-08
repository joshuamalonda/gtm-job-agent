# GTME Job Agent

An AI agent that reads new GTM Engineer job postings every morning and suggests
one small, buildable project for each company, using only public data. Each
idea is posted to a Slack channel.

## What it does

- Fetches new UK GTM Engineer jobs from a jobs API, cached for 12 hours
- Skips jobs it has already processed (SQLite), plus near-duplicate ads where
  one company posts the same role under several brands (word-overlap check)
- Researches each company with an agent loop (web search and page reader),
  built from scratch in Python with the OpenAI Responses API
- Makes the agent do a minimum amount of research, enforced in code, before
  it can answer
- Checks that every URL in the answer was actually seen during research, and
  flags any that weren't
- Posts each build idea to Slack and saves it to the database
- Tracks tokens per run to control cost
- Runs on a daily schedule on Railway, with a volume so its memory persists

## How it works

    jobs API → dedupe → agent (search + read pages) → URL check → Slack + SQLite

## Files

- `main.py`: daily run: picks new jobs, runs the agent, posts to Slack
- `fetch_jobs.py`: fetches jobs from the API, with a 12-hour cache
- `llm_call.py`: the agent: system prompt, tools and the tool-calling loop
- `slack_message.py`: formats the answer for Slack and sends it via webhook

## Run it locally

    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    python3 main.py

Create a `.env` file with:

    OPENAI_API_KEY=
    EXA_API_KEY=
    RAPIDAPI_KEY=
    SLACK_WEBHOOK_URL=

Optional: `DATA_DIR` sets where `jobs.db` and `jobs_cache.json` are stored.
It defaults to the current folder.

## Deploy (Railway)

- Deploy from this repo and add the variables above
- Add a volume mounted at `/data` and set `DATA_DIR=/data`
- Start command: `python main.py`
- Cron schedule: `0 7 * * *` (07:00 UTC daily)