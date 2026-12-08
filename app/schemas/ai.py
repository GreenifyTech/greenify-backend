from pydantic import BaseModel, Field


class DiagnoseRequest(BaseModel):
    symptoms: str = Field(min_length=3, max_length=500)
    lang: str = Field(default="en", pattern="^(en|ar)$")
    mode: str = Field(default="model", pattern="^(fast|model)$")


class DiagnoseResponse(BaseModel):
    # The original contract: always populated for a rules answer, and populated
    # in the asked language when the model answers.
    possible_disease: str = ""
    possible_disease_ar: str = ""
    cause: str = ""
    cause_ar: str = ""
    treatment: str = ""
    treatment_ar: str = ""
    confidence: str = "low"
    disclaimer: str = ""
    disclaimer_ar: str = ""

    # Who answered, and why if it was not the model.
    source: str = "rules"          # "model" | "rules"
    reason: str | None = None      # no_key | daily_cap | timeout | model_error
    model: str | None = None
    answer: str | None = None      # the model's prose reply, in the asked language
    follow_up: list[str] = Field(default_factory=list)
    language: str = "en"
    plant: str | None = None
    cached: bool = False
    elapsed_ms: int | None = None
