from datetime import datetime

from pydantic import BaseModel, Field


class CompanyResponse(BaseModel):
    id: int
    inn: str
    name: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class AddCompanyRequest(BaseModel):
    inn: str = Field(min_length=10, max_length=12, pattern=r"^\d+$")
    name: str = Field(min_length=1, max_length=300)


class MessageResponse(BaseModel):
    message: str


class BulkImportSkipped(BaseModel):
    row: int
    inn: str
    name: str
    reason: str


class BulkImportError(BaseModel):
    row: int
    inn: str | None
    name: str | None
    reason: str


class BulkImportResult(BaseModel):
    added: list[CompanyResponse]
    skipped: list[BulkImportSkipped]
    errors: list[BulkImportError]
