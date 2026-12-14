from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.tables import User
from app.services.reports import generate_excel_export, generate_pdf_report


router = APIRouter(prefix="/reports", tags=["Module 12: PDF & Excel Reports"])


@router.get("/pdf/{report_type}")
def download_pdf_report(
    report_type: str,
    location: Optional[str] = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    try:
        pdf_bytes = generate_pdf_report(db, report_type=report_type, location=location)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename=smart_canteen_{report_type}_report.pdf"
        },
    )


@router.get("/excel/{export_type}")
def download_excel_export(
    export_type: str,
    location: Optional[str] = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    try:
        xlsx_bytes = generate_excel_export(db, export_type=export_type, location=location)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f"attachment; filename=smart_canteen_{export_type}.xlsx"
        },
    )
