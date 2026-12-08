import os
import re
import requests
from dotenv import load_dotenv

load_dotenv()
SLACK_WEBHOOK_URL = os.getenv("SLACK_WEBHOOK_URL")


def markdown_to_slack(text):
    # Links: [text](url) becomes <url|text>
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"<\2|\1>", text)
    # Bold: **text** becomes *text*
    text = re.sub(r"\*\*(.+?)\*\*", r"*\1*", text)
    return text


def send_to_slack(job, build_idea):
    company_name = job["company"]["name"]
    message = (
        f"*{job['title']}* at *{company_name}*\n"
        f"{job['listing_url']}\n\n"
        f"{markdown_to_slack(build_idea)}"
    )
    response = requests.post(SLACK_WEBHOOK_URL, json={"text": message})
    response.raise_for_status()

