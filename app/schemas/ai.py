from pydantic import BaseModel, Field


class DiagnoseRequest(BaseModel):
    symptoms: str = Field(min_length=3, max_length=500)


class DiagnoseResponse(BaseModel):
    possible_disease: str
    possible_disease_ar: str
    cause: str
    cause_ar: str
    treatment: str
    treatment_ar: str
    confidence: str
    disclaimer: str
    disclaimer_ar: str = ''

