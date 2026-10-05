from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.alert import AlertBatchUpdate, AlertBatchUpdateOut, AlertOut, AlertUpdate
from app.services import alert_service

router = APIRouter()


@router.post("/generate", response_model=list[AlertOut])
def generate_alerts(db: Session = Depends(get_db)):
    return alert_service.generate_alerts(db)


@router.get("/unread", response_model=list[AlertOut])
def unread_alerts(
    limit: int = Query(default=alert_service.UNREAD_ALERT_LIMIT, ge=1, le=alert_service.UNREAD_ALERT_MAX),
    db: Session = Depends(get_db),
):
    return alert_service.unread_alerts(db, limit=limit)


# 注意：必须注册在 /{alert_id} 之前，否则 "batch-status" 会被当作 int 路径参数解析成 422
@router.patch("/batch-status", response_model=AlertBatchUpdateOut)
def update_alerts_batch(payload: AlertBatchUpdate, db: Session = Depends(get_db)):
    try:
        updated = alert_service.update_alerts_status(db, payload.ids, payload.status)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"updated": updated}


@router.patch("/{alert_id}", response_model=AlertOut)
def update_alert(alert_id: int, payload: AlertUpdate, db: Session = Depends(get_db)):
    try:
        alert = alert_service.update_alert_status(db, alert_id, payload.status)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    return alert
