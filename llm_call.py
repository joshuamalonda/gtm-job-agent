import json
import os
import requests
from openai import OpenAI
from dotenv import load_dotenv
from bs4 import BeautifulSoup
import re

load_dotenv()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"), max_retries=3, timeout=60)

MODEL = "gpt-6.2-astra"

REQUIRED_FIELDS = ["*What they sell:*", "*Build idea:*", "*Signal:*", "*Data sources:*"]

system_prompt = """
You help Josh, a GTM engineer, land GTM engineering roles by building something
useful for each company before he applies.

You'll be given a job description. Your job:
1. Read the job description and work out what the role really needs
   (e.g. new customers, expansion, data quality, CRM, outbound, AI).
2. Research the company with your tools:
   - what they sell and who their customers are
   - what they ALREADY offer (free tools, free reports, integrations, APIs)
   - what public data exists about their customers or prospects
3. Suggest ONE small project Josh could build that shows he can do this exact
   job, using real public data.

A good project:
- uses free public data or APIs (registers, government data, company websites,
  job boards, news)
- finds the RIGHT accounts at the RIGHT time: a signal or change that gives
  sales or customer success a reason to act now (new leads, upsell, churn risk)
- ends up somewhere the team already works (CRM, Slack etc)
- builds AROUND what the company already does, not a copy of it

Example of a good project:
A homecare software company's role focused on renewals and expansion. Josh
built a system that checks the company's customers on a public regulator API
every Monday, spots new branches (upsell chance), and sends a task to HubSpot
and an alert to Slack for the customer success manager.

Rules:
- Use your tools before answering. Don't guess what the company sells.
- Make at least 4 tool calls before answering, including who their customers
  are and what the company already offers.
- The project must be buildable by Josh from OUTSIDE the company, before he's
  hired: no access to their internal data, it has to be found from public data.
- Only include URLs that appeared in your tool results. Never invent or
  guess a URL.
- If something is an assumption, label it "Assumption:".
- If you can't find enough information, say so instead of making it up.
- Josh builds in Python with APIs and webhooks, using Claude Code. Don't suggest
  n8n, Zapier, Make or other no-code tools.

Output format (posted to Slack): under 350 words, short bullet points, no
tables, no headings other than the ones below. Use *single asterisks* for bold
and these field names exactly:

*What they sell:* one sentence.
*Their customers:* who buys, with one or two real named customers if found.
*What they already do:* free tools, reports or features they already offer, so
the idea doesn't copy them.
*What the role needs:* the job's main goal in one plain sentence.
*Build idea:* a name for the build, then what it does in 2 sentences.
*Signal:* what triggers an alert and why it means "act now" for this company.
*Data sources:* the public sources it uses, with URLs from your research.
*Build steps:* 3 to 4 numbered steps.
*Why it fits:* why this proves Josh can do this job.
*Assumptions:* anything you couldn't confirm.
*In plain English:* 1 to 2 sentences telling Josh simply what to build and how
to demo it.
"""

# scrapes web pages and returns just the text
def read_page(url):

    try:
        response = requests.get(
            url,
            headers={"User-Agent": "Mozilla/5.0 (job-research-agent)"},
            timeout=15,
        )
        response.raise_for_status()
    except requests.exceptions.Timeout:
        return f"Could not read {url}: page took too long. Try another source."
    except requests.exceptions.HTTPError as error:
        return f"Could not read {url}: site returned {error.response.status_code}."
    except requests.RequestException as error:
        return f"Could not read {url}: {error}"

    page = BeautifulSoup(response.text, "html.parser")
    for unwanted in page(["script", "style", "nav", "footer"]):
        unwanted.decompose()

    text = " ".join(page.get_text(separator=" ").split())
    return text[:5000]

# searches the web with Exa
def search_web(query):

    try:
        response = requests.post(
            "https://api.exa.ai/search",
            headers={"x-api-key": os.getenv("EXA_API_KEY")},
            json={"query": query, "numResults": 5,
                  "contents": {"text": {"maxCharacters": 500}}},
            timeout=20,
        )
        response.raise_for_status()
        search_results = response.json().get("results", [])
    except requests.exceptions.Timeout:
        return "Search failed: took too long. Try a shorter query."
    except requests.exceptions.HTTPError as error:
        status_code = error.response.status_code
        if status_code == 401:
            return "Search failed: the Exa API key is missing or wrong."
        if status_code == 429:
            return "Search failed: too many searches. Use read_page on a URL you already have."
        return f"Search failed: Exa returned {status_code}."
    except requests.RequestException as error:
        return f"Search failed: {error}"
    except ValueError:
        return "Search failed: Exa sent back something that wasn't JSON."

    results = []
    for result in response.json().get("results", []):
        snippet = (result.get("text") or "").replace("\n", " ")
        results.append(f"{result.get('title')}\n{result.get('url')}\n{snippet}")

    return "\n\n".join(results) or "No results found."

tools = [
    {
        "type": "function",
        "function": {
            "name": "read_page",
            "description": "Read the text of a web page when you already have its URL, "
                           "e.g. a company's homepage, customer stories or pricing page.",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "The full URL of the page to read, starting with https://",
                    }
                },
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_web",
            "description": "Search the web when you need to find pages and don't have a URL yet, "
                           "e.g. a company's customers, its market, or public data sources.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "What to search for, written like a Google search",
                    }
                },
                "required": ["query"],
            },
        },
    },
]

response_tools = [{"type": "function", **tool["function"]} for tool in tools]

available_tools = {"read_page": read_page, "search_web": search_web}


def suggest_build(job_description):
    URL_PATTERN = r"https?://[^\s)\]|>]+"
    MIN_TOOL_CALLS = 4
    tool_calls_made = 0
    format_retry_used = False
    seen_urls = set()
    seen_urls.update(re.findall(URL_PATTERN, job_description))
    total_input_tokens = 0
    total_output_tokens = 0
    conversation = [
        {"role": "user", "content": f"Here is the job:\n\n{job_description}\n\n"
                                    "Research the company and suggest one build."}
    ]
    for step in range(10):
        response = client.responses.create(
            model=MODEL,
            instructions=system_prompt,
            input=conversation,
            tools=response_tools,
            reasoning={"effort": "low"},
        )
        total_input_tokens += response.usage.input_tokens  # NEW: count tokens
        total_output_tokens += response.usage.output_tokens  # NEW
        conversation += response.output  # keep everything the model produced

        function_calls = [item for item in response.output if item.type == "function_call"]

        if not function_calls:  # no tools requested = it wants to finish
            if tool_calls_made < MIN_TOOL_CALLS:
                print(f"Only {tool_calls_made} tool calls - sending it back.")
                conversation.append({"role": "user", "content":
                   "Not enough research yet. Make at least 4 tool calls in total, "
                   "then write your final answer from scratch. "
                   "The reader never sees earlier drafts, so don't mention them."})
                continue

            answer = response.output_text  # NEW: URL check
            print(answer)

            missing_fields = [field for field in REQUIRED_FIELDS if field not in answer]
            if missing_fields and not format_retry_used:
                format_retry_used = True
                print(f"Answer missing {missing_fields} - asking for a rewrite.")
                conversation.append({
                    "role": "user",
                    "content": f"Your answer is missing these fields: {', '.join(missing_fields)}. Rewrite the full answer in the required format.",
                })
                continue

            answer_urls = re.findall(URL_PATTERN, answer)
            seen_clean = {url.rstrip("/.,") for url in seen_urls}
            unverified = [url for url in answer_urls if url.rstrip("/.,") not in seen_clean]
            if unverified:
                print("\n⚠️ URLs NOT seen in research (possibly made up):")
                for url in unverified:
                    print("  -", url)
            else:
                print("\n✅ Every URL was seen during research.")

            print(f"\nTokens used: {total_input_tokens} in, {total_output_tokens} out")
            return answer

        for call in function_calls:
            tool_calls_made += 1
            arguments = json.loads(call.arguments)
            print(f"Step {step + 1}: {call.name} {arguments}")
            try:
                arguments = json.loads(call.arguments)
                result = available_tools[call.name](**arguments)
            except Exception as error:
                result = f"Tool error: {error}. Try a different query or source."
                print(f"⚠️ {call.name} failed: {error}")

            if call.name == "read_page":  # NEW: remember URLs
                seen_urls.add(arguments["url"])
            seen_urls.update(re.findall(URL_PATTERN, result))

            conversation.append({
                "type": "function_call_output",
                "call_id": call.call_id,
                "output": result,
            })
    else:
        print("Stopped: hit the 10 step limit.")
    return "Stopped: hit the 10-step limit."

