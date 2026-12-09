from pydantic import BaseModel, Field


class ProductSuggestion(BaseModel):
    """One real product from our own catalogue, so the price and the stock are true."""
    id: int
    name: str
    name_ar: str | None = None
    price: float
    stock: int
    image_url: str | None = None
    usage: str | None = None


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
    # The shop's own answer to "what do I do about it": one real product.
    product: ProductSuggestion | None = None


class PhotoDiagnoseResponse(DiagnoseResponse):
    photo_read: bool = False
    product: ProductSuggestion | None = None
