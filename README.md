# GTME Job Agent

An AI agent that reads GTM Engineer job postings and suggests one small,
buildable project for each company, using only public data.

- Fetches new UK GTM Engineer jobs from a jobs API (deduped, remembered in SQLite)
- Agent loop with tools (web search, page reader), built from scratch in Python
  with the OpenAI Responses API
- Enforces a minimum amount of research in code before it can answer
- Checks every URL in the answer was actually seen during research
- Tracks tokens per run to control cost