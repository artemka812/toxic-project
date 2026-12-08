from fastapi import APIRouter, Depends, HTTPException

from app.dependencies import get_conn, require_moderator
from app.repositories import rules as rules_repo
from app.schemas import RuleIn
from app.services import moderation_service

router = APIRouter(tags=["Модерация"], dependencies=[Depends(require_moderator)])


@router.get("/api/moderation/events")
def events(status: str | None = None, limit: int = 50,
           offset: int = 0, conn=Depends(get_conn)):
    return moderation_service.get_journal(conn, status, limit, offset)


@router.get("/api/rules")
def rules(conn=Depends(get_conn)):
    return {"items": rules_repo.all_rules(conn)}


@router.post("/api/rules", status_code=201)
def create_rule(body: RuleIn, conn=Depends(get_conn)):
    return {"rule": moderation_service.create_rule(conn, **body.model_dump())}


@router.put("/api/rules/{rule_id}")
def update_rule(rule_id: int, body: RuleIn, conn=Depends(get_conn)):
    rule = moderation_service.edit_rule(conn, rule_id, **body.model_dump())
    if rule is None:
        raise HTTPException(404, "Правило не найдено")
    return {"rule": rule}
