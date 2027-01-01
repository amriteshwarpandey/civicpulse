from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select

from app.core.errors import Conflict, NotFound, Unprocessable
from app.core.security import DB, require_role
from app.models import Department, User

router = APIRouter(prefix="/users", tags=["administration"])
Admin = Annotated[User, Depends(require_role("admin"))]


class RoleIn(BaseModel):
    role: Literal["citizen", "staff", "admin"]
    department_id: str | None = None


def _row(user: User) -> dict:
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "department_id": user.department_id,
    }


@router.get("")
def users(db: DB, _: Admin) -> list[dict]:
    return [_row(u) for u in db.scalars(select(User).order_by(User.role, User.name).limit(500))]


@router.put("/{user_id}/role")
def set_role(user_id: str, body: RoleIn, db: DB, admin: Admin) -> dict:
    """Staff belong to a department, because that decides which incidents they can change."""
    if user_id == admin.id:
        raise Conflict("You cannot change your own role.")
    user = db.get(User, user_id)
    if user is None:
        raise NotFound("User not found.")
    if body.role == "staff" and (not body.department_id or db.get(Department, body.department_id) is None):
        raise Unprocessable("Choose a department for staff.")
    user.role, user.department_id = body.role, body.department_id if body.role == "staff" else None
    db.commit()
    return _row(user)
