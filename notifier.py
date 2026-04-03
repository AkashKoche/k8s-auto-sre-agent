import os
import requests
import logging
from dotenv import load_dotenv
from tenacity import retry, stop_after_attempt, wait_exponential


load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

SLACK_WEBHOOK_URL = os.environ.get("SLACK_WEBHOOK_URL")

def create_approval_blocks(pod_id: str, diagnosis: str):
    """
    Constructs Slack Block Kit components for interactive SRE alerts.
    """
    return [
        {
            "type": "header",
            "text": {"type": "plain_text", "text": "🚨 SRE Remediation Required"}
        },
        {
            "type": "section",
            "text": {"type": "mrkdwn", "text": f"*Diagnosis:* {diagnosis}\n*Pod:* `{pod_id}`"}
        },
        {
            "type": "actions",
            "elements": [
                {
                    "type": "button",
                    "text": {"type": "plain_text", "text": "Approve Restart"},
                    "style": "primary",
                    "value": str(pod_id),
                    "action_id": "approve_remediation"
                },
                {
                    "type": "button",
                    "text": {"type": "plain_text", "text": "Ignore"},
                    "value": str(pod_id),
                    "action_id": "reject_remediation"
                }
            ]
        }
    ]

@retry(
    stop=stop_after_attempt(3), 
    wait=wait_exponential(multiplier=1, min=2, max=10),
    reraise=True
)
def send_slack(message: str, blocks: list = None):
    if not SLACK_WEBHOOK_URL:
        logger.error("SLACK_WEBHOOK_URL is not set. Notification aborted.")
        return 

    payload = {"text": message}
    if blocks:
        payload["blocks"] = blocks

    try:
        response = requests.post(SLACK_WEBHOOK_URL, json=payload, timeout=10)
        response.raise_for_status()
        logger.info("Notification sent successfully.")
    except requests.exceptions.RequestException as e:
        logger.warning(f"Failed to send Slack notification: {e}")
        raise 
