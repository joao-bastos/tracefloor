"""The dossier: what a triage delivers. The API and the model's submit tool share it (AD-004)."""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

# Postgres cannot store the NUL character.
Text = Annotated[str, Field(min_length=1, max_length=1000, pattern=r"^[^\x00]+$")]


class Cause(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: Literal["material_lot", "equipment", "changeover", "external"]
    cause_id: str | None = Field(
        description="ID of the record at fault, such as a lot or a station; null if none is"
    )
    summary: Text = Field(description="What happened and why the evidence points to this cause")
    confidence: float = Field(ge=0, le=1)
    evidence_ids: list[str] = Field(
        min_length=1, max_length=20, description="IDs of the records that support this cause"
    )


class RecommendedAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["segregate_lot", "adjust_equipment", "field_check", "no_action"]
    target_id: str | None = Field(description="ID of the record to act on; null if there is none")
    rationale: Text


class Dossier(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["diagnosed", "insufficient_evidence"]
    causes: list[Cause] = Field(max_length=3, description="Most likely cause first")
    recommended_actions: list[RecommendedAction] = Field(max_length=5)
    missing_evidence: list[Text] = Field(
        max_length=10,
        description="What is missing to be sure; required if evidence is insufficient",
    )

    @model_validator(mode="after")
    def status_matches_content(self) -> Self:
        if self.status == "diagnosed" and not self.causes:
            raise ValueError("a diagnosed dossier needs at least one cause")
        if self.status == "insufficient_evidence" and not self.missing_evidence:
            raise ValueError("insufficient_evidence must say what is missing")
        return self

    def ids(self) -> list[str]:
        """The IDs in the fields that must hold one."""
        found = [id for cause in self.causes for id in (cause.cause_id, *cause.evidence_ids)]
        found += [action.target_id for action in self.recommended_actions]
        return [id for id in found if id is not None]

    def texts(self) -> list[str]:
        """What the model wrote in its own words."""
        return [
            *(cause.summary for cause in self.causes),
            *(action.rationale for action in self.recommended_actions),
            *self.missing_evidence,
        ]
