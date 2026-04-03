import subprocess
import re
import logging
from kubernetes import client, config
from kubernetes.client.rest import ApiException
from langchain_core.tools import tool

try:
    config.load_incluster_config()
except Exception:
    try:
        config.load_kube_config()
    except Exception as e:
        logging.warning(f"Kube config loading failed: {e}. Tools may fail.")

# --- CLI based tools ---

@tool
def get_pods(namespace: str = "default") -> str:
    """Lists all pods in a given Kubernetes namespace."""
    try:
        result = subprocess.run(
            ["kubectl", "get", "pods", "-n", namespace],
            capture_output=True, text=True, timeout=15
        )
        return result.stdout if result.returncode == 0 else f"Error: {result.stderr}"
    except subprocess.TimeoutExpired:
        return "Error: kubectl get pods timed out after 15s."
    except Exception as e:
        return f"Unexpected error executing kubectl get pods: {str(e)}"

@tool
def get_logs(pod_name: str, namespace: str = "default", tail: int = 50) -> str:
    """Fetches the last N lines of logs from a specific pod."""
    try:
        result = subprocess.run(
            ["kubectl", "logs", pod_name, "-n", namespace, f"--tail={tail}"],
            capture_output=True, text=True, timeout=20
        )
        return result.stdout if result.returncode == 0 else f"Error: {result.stderr}"
    except subprocess.TimeoutExpired:
        return f"Error: kubectl logs for {pod_name} timed out after 20s."
    except Exception as e:
        return f"Unexpected error fetching logs: {str(e)}"

@tool
def describe_pod(pod_name: str, namespace: str = "default") -> str:
    """Provides detailed information about a specific pod."""
    try:
        result = subprocess.run(
            ["kubectl", "describe", "pod", pod_name, "-n", namespace],
            capture_output=True, text=True, timeout=15
        )
        return result.stdout if result.returncode == 0 else f"Error: {result.stderr}"
    except subprocess.TimeoutExpired:
        return f"Error: kubectl describe pod {pod_name} timed out."
    except Exception as e:
        return f"Unexpected error describing pod: {str(e)}"

# --- SDK based tools ---

@tool
def get_pod_metrics(pod_name: str, namespace: str = "default") -> str:
    """Fetches real-time CPU and Memory usage for a specific pod."""
    try:
        api = client.CustomObjectApi()
        resource = api.get_namespaced_custom_object(
            group="metrics.k8s.io",
            version="v1beta1",
            namespace=namespace,
            plural="pods",
            name=pod_name
        )
        
        container_stats = []
        for c in resource.get('containers', []):
            name = c['name']
            usage = c['usage']
            container_stats.append(f"- {name}: CPU {usage['cpu']}, Mem {usage['memory']}")
            
        return f"Pod: {pod_name} Metrics:\n" + "\n".join(container_stats)
    except Exception as e:
        return f"Failed to retrieve metrics: {str(e)}"

@tool
def analyze_log_patterns(log: str) -> str:
    """Scans logs for known Kubernetes failure patterns."""
    patterns = {
        "Out of Memory": r"(OOM|Out of Memory|Killed|Limit Reached)",
        "Database/Network": r"(Connection Refused|Timeout|Service Unavailable|503|504)",
        "Application Crash": r"(Segmentation fault|Panic|Traceback|Exception|Error:)",
        "Permissions": r"(AccessDenied|Forbidden|401|403|Permission denied)"
    }
    
    findings = []
    for category, regex in patterns.items():
        matches = re.findall(regex, log, re.IGNORECASE)
        if matches:
            findings.append(f"Detected {category} patterns ({len(matches)} occurrences)")
            
    return "\n".join(findings) if findings else "No common failure patterns detected."

@tool
def restart_pod(pod_name: str, namespace: str = "default") -> str:
    """Restarts a pod by deleting it. Kubernetes will recreate it."""
    try:
        v1 = client.CoreV1Api()
        v1.delete_namespaced_pod(name=pod_name, namespace=namespace)
        return f"Successfully triggered restart for pod {pod_name}."
    except ApiException as e:
        return f"Failed to restart pod: {e.reason}"
    except Exception as e:
        return f"Unexpected error: {str(e)}"

@tool
def scale_deployment(deployment_name: str, replicas: int, namespace: str = "default") -> str:
    """Scales a deployment to a specific number of replicas."""
    try:
        apps_v1 = client.AppsV1Api()
        body = {"spec": {"replicas": replicas}}
        apps_v1.patch_namespaced_deployment_scale(
            name=deployment_name, 
            namespace=namespace, 
            body=body
        )
        return f"Scaled deployment {deployment_name} to {replicas} replicas."
    except ApiException as e:
        return f"Scaling failed: {e.reason}"
    except Exception as e:
        return f"Unexpected error scaling deployment: {str(e)}"

@tool
def get_events(pod_name: str, namespace: str = "default") -> str:
    """Fetches Kubernetes events related to a specific pod."""
    try:
        v1 = client.CoreV1Api()
        events = v1.list_namespaced_event(namespace, field_selector=f"involvedObject.name={pod_name}")
        if not events.items:
            return "No recent events found."
        return "\n".join([f"[{e.type}] {e.reason}: {e.message}" for e in events.items])
    except Exception as e:
        return f"Error fetching events: {str(e)}"

@tool
def top_pod(pod_name: str, namespace: str = "default") -> str:
    """Returns CPU and Memory usage for a pod (similar to kubectl top)."""
    
    return get_pod_metrics(pod_name, namespace)

@tool
def list_namespaces() -> str:
    """Returns a list of all namespaces in the Kubernetes cluster."""
    try:
        v1 = client.CoreV1Api()
        namespaces = v1.list_namespace()
        ns_list = [ns.metadata.name for ns in namespaces.items]
        return f"Namespaces found: {', '.join(ns_list)}"
    except Exception as e:
        return f"Error listing namespaces: {str(e)}"

SENSITIVE_TOOLS = {
    "restart_pod": "⚠️ Deletes pod (auto-recreated)",
    "scale_deployment": "⚠️ Changes replica count"
}
