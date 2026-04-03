import os
from langchain_ollama import ChatOllama
from langgraph.prebuilt import create_react_agent
from langgraph.checkpoint.memory import MemorySaver
from tools import get_pods, get_logs, describe_pod, restart_pod, scale_deployment, SENSITIVE_TOOLS

memory = MemorySaver()

llm = ChatOllama(model="qwen2.5-coder:3b", temperature=0)
tools = [get_pods, get_logs, describe_pod, restart_pod, scale_deployment]


agent = create_react_agent(
    llm, 
    tools=tools, 
    checkpointer=memory
)
