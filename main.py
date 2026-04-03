import os
import logging
import uvicorn
from dotenv import load_dotenv
from pydantic import BaseModel
from typing import Optional
from fastapi import FastAPI, HTTPException, BackgroundTasks, Header
from tenacity import retry, stop_after_attempt, wait_exponential

# Local Imports
from engine import agent
from analyzer import detect_issue
from notifier import send_slack, create_approval_blocks
from tools import (
    get_pods, get_logs, describe_pod, restart_pod, scale_deployment
)


load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="SRE Agent Webhook")


API_KEYS = [key.strip() for key in os.getenv("API_KEYS", "").split(",") if key.strip()]

class KubernetesAlert(BaseModel):
    pod_name: str
    namespace: str = "default"
    reason: Optional[str] = None

@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
def perform_analysis(alert: KubernetesAlert, thread_id: str):
    """Business logic for analyzing the pod failure."""
    try:
        
        raw_logs = get_logs.invoke({
            "pod_name": alert.pod_name,
            "namespace": alert.namespace,
            "tail": 200
        })
        raw_describe = describe_pod.invoke({"pod_name": alert.pod_name, "namespace": alert.namespace})
        
       
        issue_type = detect_issue(raw_logs, raw_describe)
        query = f"Investigate pod '{alert.pod_name}' in '{alert.namespace}'. Issue: {issue_type}."
        
        
        config = {"configurable": {"thread_id": thread_id}}
        
        response = agent.invoke(
            {"messages": [{"role": "user", "content": query}]},
            config=config
        )

        state = agent.get_state(config)

        
        if state.next:
            diagnosis = response["messages"][-1].content
            blocks = create_approval_blocks(thread_id, diagnosis)
            send_slack(message=f"Pending Approval: {alert.pod_name}", blocks=blocks)
        else:
            result = response["messages"][-1].content
            blocks = [{"type": "section", "text": {"type": "mrkdwn", "text": f"🚨 *SRE Analysis Complete*\n{result}"}}]
            send_slack(message=f"Analysis for {alert.pod_name}", blocks=blocks)

    except Exception as e:
        logger.error(f"Error in background task: {e}")
        send_slack(message=f"❌ *SRE Agent Error*: {str(e)}")
        raise e

@app.get("/")
async def root():
    return {
        "status": "SRE Agent is online",
        "endpoint": "/webhook/alert",
        "api_key_configured": bool(API_KEYS)
    }

@app.post("/alert")
async def trigger_analysis(
    alert: KubernetesAlert, 
    background_tasks: BackgroundTasks, 
    api_key: str = Header(...)
):
    
    if API_KEYS and api_key not in API_KEYS:
        raise HTTPException(status_code=403, detail="Invalid API Key")

    try:
        thread_id = f"{alert.namespace}:{alert.pod_name}"
        
        background_tasks.add_task(perform_analysis, alert, thread_id)
        return {"status": "accepted"}
    except Exception as e:
        logger.exception("Failed to schedule background task")
        raise HTTPException(status_code=500, detail=f"Internal error: {str(e)}")

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
