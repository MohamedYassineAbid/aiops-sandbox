from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from .graph import build_graph
from .render import to_markdown

app = FastAPI(title="diagnosis-assistant")
_graph = build_graph()


class DiagnoseRequest(BaseModel):
    incident_id: str


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/diagnose")
def diagnose(req: DiagnoseRequest):
    state = _graph.invoke({"incident_id": req.incident_id})
    if state.get("errors"):
        raise HTTPException(404, state["errors"])
    report = state["report"]
    inc = state["context"]["incident"]
    return {
        "incident_id": req.incident_id,
        "signal": state.get("signal"),
        "report": report.model_dump(),
        "evidence": [e.model_dump() for e in state["evidence"]],
        "markdown": to_markdown(req.incident_id, inc["alertname"], report, state["evidence"]),
    }
