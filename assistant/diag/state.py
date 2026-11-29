from typing import Literal, TypedDict

from pydantic import BaseModel, Field


class Evidence(BaseModel):
    id: str                       # M1, L1, D1, G1, C1
    kind: Literal["metric", "log", "deployment", "graph", "coverage"]
    source: str                   # prometheus | loki | incident-service | neo4j
    query: str                    # exact query used, so a human can reproduce it
    window: tuple[str, str]
    summary: str                  # deterministic summary computed in code
    data: dict | list
    link: str | None = None

    @property
    def empty(self) -> bool:
        return self.summary.startswith("NO ")


class Claim(BaseModel):
    text: str
    evidence_ids: list[str] = Field(default_factory=list, description="IDs such as M1, L2, D1, G1, C1")


class Hypothesis(BaseModel):
    text: str
    evidence_ids: list[str] = Field(default_factory=list)
    confidence: Literal["low", "medium", "high"]
    how_to_verify: str = Field(description="A read-only way to confirm or rule out the hypothesis")


class DiagnosisReport(BaseModel):
    status: Literal["ok", "degraded"] = "ok"
    summary: str
    timeline: list[Claim] = Field(default_factory=list)
    observations: list[Claim] = Field(default_factory=list)
    hypotheses: list[Hypothesis] = Field(default_factory=list)
    impact: Claim
    deployment_assessment: str = Field(
        description="What deployment evidence shows. Say explicitly if no deployment evidence exists.")
    deployment_evidence_ids: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    safe_checks: list[str] = Field(default_factory=list, description="Read-only investigation steps only")


class DiagState(TypedDict, total=False):
    incident_id: str
    context: dict
    evidence: list[Evidence]
    gaps: list[str]
    signal: str                   # which evidence plan was used (diag/plans.py)
    report: DiagnosisReport
    errors: list[str]
