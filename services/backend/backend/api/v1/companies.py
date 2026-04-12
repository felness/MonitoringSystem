import csv
import io
import re

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.config import settings
from backend.core.dependencies import get_current_user, get_db
from backend.repositories.company import CompanyRepository
from backend.schemas.company import (
    AddCompanyRequest,
    BulkImportError,
    BulkImportResult,
    BulkImportSkipped,
    CompanyResponse,
    MessageResponse,
)
from backend.services.dadata import extract_aliases, lookup_by_inn
from shared.db.models import AppUser

router = APIRouter(prefix="/companies", tags=["companies"])

_INN_RE = re.compile(r"^\d{10}(\d{2})?$")

_NAME_HEADERS = {"name", "название", "наименование", "компания"}
_INN_HEADERS = {"inn", "инн"}


def _parse_rows(content: bytes, filename: str) -> list[tuple[int, str | None, str | None]]:
    """Return list of (row_number, name, inn) from xlsx or csv file."""
    rows: list[tuple[int, str | None, str | None]] = []

    if filename.lower().endswith(".xlsx"):
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        ws = wb.active
        all_rows = list(ws.iter_rows(values_only=True))
        if not all_rows:
            return rows

        name_col: int | None = None
        inn_col: int | None = None

        header = [str(c).strip().lower() if c is not None else "" for c in all_rows[0]]
        for i, h in enumerate(header):
            if h in _NAME_HEADERS:
                name_col = i
            if h in _INN_HEADERS:
                inn_col = i

        data_rows = all_rows[1:] if (name_col is not None or inn_col is not None) else all_rows
        if name_col is None:
            name_col = 0
        if inn_col is None:
            inn_col = 1

        for row_idx, row in enumerate(data_rows, start=2):
            name = str(row[name_col]).strip() if len(row) > name_col and row[name_col] is not None else None
            inn = str(row[inn_col]).strip() if len(row) > inn_col and row[inn_col] is not None else None
            if inn:
                inn = re.sub(r"\D", "", inn)
            rows.append((row_idx, name, inn))

    else:
        text = content.decode("utf-8-sig", errors="replace")
        reader = csv.reader(io.StringIO(text))
        all_rows = list(reader)
        if not all_rows:
            return rows

        name_col = 0
        inn_col = 1

        header = [h.strip().lower() for h in all_rows[0]]
        has_header = any(h in _NAME_HEADERS | _INN_HEADERS for h in header)
        if has_header:
            for i, h in enumerate(header):
                if h in _NAME_HEADERS:
                    name_col = i
                if h in _INN_HEADERS:
                    inn_col = i
            data_rows = all_rows[1:]
            start = 2
        else:
            data_rows = all_rows
            start = 1

        for row_idx, row in enumerate(data_rows, start=start):
            name = row[name_col].strip() if len(row) > name_col else None
            inn = row[inn_col].strip() if len(row) > inn_col else None
            if inn:
                inn = re.sub(r"\D", "", inn)
            rows.append((row_idx, name or None, inn or None))

    return rows


@router.get("", response_model=list[CompanyResponse])
async def list_companies(
    current_user: AppUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    repo = CompanyRepository(db)
    return await repo.get_user_companies(current_user.id)


@router.post("", response_model=CompanyResponse, status_code=status.HTTP_201_CREATED)
async def add_company(
    body: AddCompanyRequest,
    current_user: AppUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    repo = CompanyRepository(db)

    company = await repo.get_by_inn(body.inn)
    is_new = company is None
    if not company:
        company = await repo.create(inn=body.inn, name=body.name)

    # Обогащаем алиасами из DaData только при первом создании компании
    if is_new:
        dadata_info = await lookup_by_inn(body.inn, settings.dadata_api_key)
        aliases = []
        # Всегда добавляем имя, введённое пользователем, как алиас
        aliases.append({"alias": body.name, "type": "user", "weight": 8})
        if dadata_info:
            aliases.extend(extract_aliases(dadata_info))
        await repo.save_aliases(company.id, aliases)

    existing_link = await repo.get_user_link(current_user.id, company.id)
    if existing_link:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Компания уже добавлена в ваш список",
        )

    await repo.add_user_company(current_user.id, company.id)
    return company


@router.delete("/{company_id}", response_model=MessageResponse)
async def remove_company(
    company_id: int,
    current_user: AppUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    repo = CompanyRepository(db)
    removed = await repo.remove_user_company(current_user.id, company_id)
    if not removed:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Компания не найдена в вашем списке",
        )
    return MessageResponse(message="Компания удалена")


@router.post("/bulk-import", response_model=BulkImportResult, status_code=status.HTTP_200_OK)
async def bulk_import_companies(
    file: UploadFile = File(...),
    current_user: AppUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    filename = file.filename or ""
    if not (filename.lower().endswith(".xlsx") or filename.lower().endswith(".csv")):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Поддерживаются только файлы .xlsx и .csv",
        )

    content = await file.read()

    # Проверка размера (макс. 5 МБ)
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Файл слишком большой. Максимальный размер: 5 МБ",
        )

    if len(content) == 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Файл пустой",
        )
    try:
        raw_rows = _parse_rows(content, filename)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Не удалось прочитать файл. Проверьте формат.",
        )

    repo = CompanyRepository(db)
    added: list[CompanyResponse] = []
    skipped: list[BulkImportSkipped] = []
    errors: list[BulkImportError] = []

    for row_num, name, inn in raw_rows:
        if not inn and not name:
            continue

        if not inn or not _INN_RE.match(inn):
            errors.append(BulkImportError(
                row=row_num,
                inn=inn,
                name=name,
                reason="Некорректный ИНН (должен содержать 10 или 12 цифр)",
            ))
            continue

        if not name:
            errors.append(BulkImportError(
                row=row_num,
                inn=inn,
                name=None,
                reason="Не указано название компании",
            ))
            continue

        company = await repo.get_by_inn(inn)
        is_new = company is None
        if not company:
            company = await repo.create(inn=inn, name=name)

        if is_new:
            dadata_info = await lookup_by_inn(inn, settings.dadata_api_key)
            aliases = [{"alias": name, "type": "user", "weight": 8}]
            if dadata_info:
                aliases.extend(extract_aliases(dadata_info))
            await repo.save_aliases(company.id, aliases)

        existing_link = await repo.get_user_link(current_user.id, company.id)
        if existing_link:
            skipped.append(BulkImportSkipped(
                row=row_num,
                inn=inn,
                name=company.name,
                reason="Компания уже добавлена в ваш список",
            ))
            continue

        await repo.add_user_company(current_user.id, company.id)
        added.append(CompanyResponse.model_validate(company))

    return BulkImportResult(added=added, skipped=skipped, errors=errors)
