from tenacity import retry, stop_after_attempt, wait_exponential

@retry(
    stop=stop_after_attempt(3), 
    wait=wait_exponential(multiplier=1, min=1, max=5),
    reraise=True
)
def detect_issue(logs: str, describe: str) -> str:
    """
    Analyzes logs and describe output to categorize the failure.
    Wrapped with retries to ensure stability in the analysis pipeline.
    """
    # 1. Check Infrastructure/Lifecycle issues first (from 'describe')
    k8s_signatures = [
        ("OOMKilled", "OOMKilled"),
        ("CrashLoopBackOff", "CrashLoopBackOff"),
        ("ImagePullBackOff", "ImagePullError"),
        ("ErrImagePull", "ImagePullError"),
        ("Pending", "Pending/SchedulingIssue")
    ]

    for signature, label in k8s_signatures:
        if signature.lower() in describe.lower():
            return label

    # 2. Check Application issues (from 'logs')
    if "error" in logs.lower():
        return "ApplicationError"

    return "Unknown"
