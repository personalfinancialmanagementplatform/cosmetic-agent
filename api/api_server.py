"""BLINK AI 後端 API — FastAPI 包裝 MAS（第一段：welcome/chat/session）"""
import sys
sys.path.insert(0, '/var/lib/jenkins/tomod/cosmetic-agent')

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional

from agents.root.orchestrator import RootAgentOrchestrator

app = FastAPI(title="BLINK AI MAS API", version="0.1")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_sessions = {}

def get_agent(user_id: str) -> RootAgentOrchestrator:
    if user_id not in _sessions:
        _sessions[user_id] = RootAgentOrchestrator(user_id=user_id)
    return _sessions[user_id]


class ChatRequest(BaseModel):
    user_id: str = "anonymous"
    message: str
    flow: Optional[str] = None


@app.get("/api/v1/health")
def health():
    return {"status": "ok", "sessions": len(_sessions)}


@app.get("/api/v1/welcome")
def welcome(user_id: str = "anonymous"):
    return get_agent(user_id).get_welcome()


@app.post("/api/v1/chat")
def chat(req: ChatRequest):
    agent = get_agent(req.user_id)
    if req.flow == "skin_record" and agent.state.active_agent != "skin_tracking" \
            and not agent.state.history:
        agent.process("cycle_skin_tracking")
    return agent.process(req.message)


@app.post("/api/chat/message")
def chat_message(req: ChatRequest):
    agent = get_agent(req.user_id)
    if agent.state.active_agent != "skin_tracking":
        agent.process("cycle_skin_tracking")
    return agent.process(req.message)


@app.post("/api/v1/session/clear")
def clear_session(user_id: str = "anonymous"):
    if user_id in _sessions:
        _sessions[user_id].state.reset()
    return {"ok": True, "message": "已建立新對話"}
