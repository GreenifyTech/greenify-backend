from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.deps import get_current_admin
from app.schemas.activity import ActivityResponse
from app.schemas.bouquet import BouquetAdminResponse
from app.schemas.support import (
    ReplyCreate,
    ReplyResponse,
    TicketDetailResponse,
    TicketResponse,
    TicketStatusUpdate,
)
from app.services.activity_service import activity_row, list_activity, record
from app.services.bouquet_service import (
    admin_bouquet_row,
    admin_get_bouquet,
    admin_list_bouquets,
    admin_reply_bouquet,
    admin_set_bouquet_status,
)
from app.services.support_service import (
    add_reply,
    admin_list_tickets,
    admin_set_status,
    get_ticket,
    reply_out,
    ticket_detail,
    ticket_out,
)
from app.database import get_db
from app.models.user import User
from app.schemas.order import AdminOrderCustomer, AdminOrderDetail, OrderResponse
from app.schemas.seller_application import SellerApplicationAdminOut, SellerRejectionIn
from app.schemas.user import UserResponse
from app.services import seller_application_service
from app.services.product_service import set_product_active
from app.services.review_service import admin_delete_review
from app.services.auth_service import list_all_users, set_user_active, set_user_role
from app.services.order_service import (
    admin_order_detail,
    admin_all_orders,
    admin_order_lines,
    admin_dashboard_stats,
    admin_update_order_status,
    admin_update_payment_status,
)

router = APIRouter(prefix="/api/admin", tags=["Admin"])


class OrderStatusUpdate(BaseModel):
    status: str


class PaymentStatusUpdate(BaseModel):
    payment_status: str


class ProductActiveUpdate(BaseModel):
    is_active: bool


class UserActiveUpdate(BaseModel):
    is_active: bool


class UserRoleSet(BaseModel):
    role: str


class BouquetStatusUpdate(BaseModel):
    status: str


class BouquetReply(BaseModel):
    message: str


@router.get("/stats")
def dashboard_stats(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    return admin_dashboard_stats(db=db)


@router.get("/orders", response_model=list[OrderResponse])
def all_orders(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
    status: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    return admin_all_orders(db=db, status=status, page=page, page_size=page_size)


@router.get("/orders/{order_id}", response_model=AdminOrderDetail)
def order_detail(
    order_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    order = admin_order_detail(db=db, order_id=order_id)
    detail = AdminOrderDetail.model_validate(order)
    if order.user is not None:
        detail.customer = AdminOrderCustomer.model_validate(order.user)
        detail.user_id = order.user.id
    return detail


@router.put("/orders/{order_id}/status")
@router.patch("/orders/{order_id}/status")
def update_order_status(
    order_id: int,
    payload: OrderStatusUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    admin_update_order_status(db=db, order_id=order_id, status=payload.status)
    record(db, admin, "status", "order", order_id, subject=f"Order #{order_id}", detail=payload.status,
           summary=f"Order #{order_id} set to {payload.status}")
    return {"message": f"Order #{order_id} status updated to {payload.status}"}


@router.patch("/orders/{order_id}/payment")
def update_payment_status(
    order_id: int,
    payload: PaymentStatusUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    admin_update_payment_status(db=db, order_id=order_id, payment_status=payload.payment_status)
    record(db, admin, "status", "order", order_id, subject=f"Order #{order_id}", detail=payload.payment_status,
           summary=f"Order #{order_id} payment set to {payload.payment_status}")
    return {"message": f"Order #{order_id} payment status updated to {payload.payment_status}"}


@router.get("/users", response_model=list[UserResponse])
def all_users(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    return list_all_users(db=db)


@router.patch("/users/{user_id}/active")
def admin_set_user_active(
    user_id: int,
    payload: UserActiveUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    """Open or close an account. The server refuses to strand the last admin."""
    result = set_user_active(db=db, actor=admin, user_id=user_id, is_active=payload.is_active)
    record(
        db,
        admin,
        "activate" if payload.is_active else "deactivate",
        "user",
        user_id,
        subject=f"Account {user_id}",
        detail="opened" if payload.is_active else "closed",
        summary=f"Account {user_id} {'opened' if payload.is_active else 'closed'}",
    )
    return result


@router.patch("/users/{user_id}/role")
def admin_set_user_role(
    user_id: int,
    payload: UserRoleSet,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    result = set_user_role(db=db, actor=admin, user_id=user_id, role=payload.role)
    record(db, admin, "role", "user", user_id, subject=f"Account {user_id}", detail=payload.role,
           summary=f"Account {user_id} role set to {payload.role}")
    return result


@router.get("/order-lines")
def order_lines(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    return admin_order_lines(db=db, limit=limit, offset=offset)


@router.patch("/products/{product_id}/active")
def toggle_product_active(
    product_id: int,
    payload: ProductActiveUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    product = set_product_active(db, product_id, payload.is_active)
    record(
        db,
        admin,
        "update",
        "product",
        product.id,
        subject=product.name,
        detail="visible" if payload.is_active else "hidden",
        summary=f"{product.name} {'shown in the shop' if payload.is_active else 'hidden from the shop'}",
    )
    return {"id": product.id, "is_active": product.is_active}


@router.delete("/reviews/{review_id}")
def delete_review(
    review_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    admin_delete_review(db, review_id)
    record(db, admin, "delete", "review", review_id, subject=f"Review #{review_id}",
           summary=f"Review #{review_id} deleted")
    return {"message": f"Review #{review_id} deleted"}


@router.get("/sellers")
def sellers(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    """Who sells here, and whether their account is still open."""
    from app.models.product import Product

    rows = (
        db.query(User, func.count(Product.id))
        .outerjoin(Product, Product.seller_id == User.id)
        .filter(User.role == "seller")
        .group_by(User.id)
        .order_by(User.full_name.asc())
        .all()
    )
    return [
        {
            "id": user.id,
            "full_name": user.full_name,
            "email": user.email,
            "phone": user.phone,
            "is_active": user.is_active,
            "product_count": int(count),
        }
        for user, count in rows
    ]


@router.get("/support/tickets", response_model=list[TicketResponse])
def admin_support_tickets(
    status: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=200),
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    tickets = admin_list_tickets(db, status, q, limit)
    return [ticket_out(ticket, admin) for ticket in tickets]


@router.get("/support/tickets/{ticket_id}", response_model=TicketDetailResponse)
def admin_support_ticket(
    ticket_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    return ticket_detail(get_ticket(db, admin, ticket_id), admin)


@router.patch("/support/tickets/{ticket_id}/status", response_model=TicketResponse)
def admin_support_ticket_status(
    ticket_id: int,
    payload: TicketStatusUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    return ticket_out(admin_set_status(db, admin, ticket_id, payload.status), admin)


@router.post(
    "/support/tickets/{ticket_id}/replies",
    response_model=ReplyResponse,
    status_code=201,
)
def admin_support_ticket_reply(
    ticket_id: int,
    payload: ReplyCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    return reply_out(add_reply(db, admin, ticket_id, payload.body), admin)


@router.get("/bouquets", response_model=list[BouquetAdminResponse])
def admin_bouquets(
    status: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=200),
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    return [admin_bouquet_row(db, row) for row in admin_list_bouquets(db, status, q, limit)]


@router.get("/bouquets/{bouquet_id}", response_model=BouquetAdminResponse)
def admin_bouquet(
    bouquet_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    return admin_get_bouquet(db, bouquet_id)


@router.patch("/bouquets/{bouquet_id}/status", response_model=BouquetAdminResponse)
def admin_bouquet_status(
    bouquet_id: int,
    payload: BouquetStatusUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    return admin_set_bouquet_status(db, admin, bouquet_id, payload.status)


@router.post("/bouquets/{bouquet_id}/reply", response_model=BouquetAdminResponse)
def admin_bouquet_reply(
    bouquet_id: int,
    payload: BouquetReply,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    return admin_reply_bouquet(db, admin, bouquet_id, payload.message)


@router.get("/activity", response_model=list[ActivityResponse])
def activity_log(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
    entity_type: Optional[str] = Query(None),
    action: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500),
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
):
    """What changed, who changed it, newest first. A date is a whole day."""
    rows = list_activity(
        db,
        entity_type=entity_type,
        action=action,
        q=q,
        limit=limit,
        date_from=date_from,
        date_to=date_to,
    )
    return [activity_row(row) for row in rows]


@router.get("/seller-applications", response_model=list[SellerApplicationAdminOut])
def seller_applications(
    status_filter: Optional[str] = Query(None, alias="status"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    """Every shop that asked to sell here, newest first, with who asked."""
    return seller_application_service.list_applications(db, status_filter)


@router.post("/seller-applications/{application_id}/approve", response_model=SellerApplicationAdminOut)
def approve_seller_application(
    application_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    """Approving turns the applicant's account into a seller account."""
    application = seller_application_service.approve(db, admin, application_id)
    record(
        db,
        admin,
        "role",
        "seller_application",
        application.id,
        subject=application.shop_name,
        detail="seller",
        summary=f"{application.shop_name} approved as a seller",
    )
    rows = seller_application_service.list_applications(db, "approved")
    return next(row for row in rows if row.id == application.id)


@router.post("/seller-applications/{application_id}/reject", response_model=SellerApplicationAdminOut)
def reject_seller_application(
    application_id: int,
    payload: SellerRejectionIn,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    """A rejection carries a reason the applicant can read and act on."""
    application = seller_application_service.reject(db, admin, application_id, payload.reason)
    record(
        db,
        admin,
        "status",
        "seller_application",
        application.id,
        subject=application.shop_name,
        detail="rejected",
        summary=f"{application.shop_name} turned down: {application.reason}",
    )
    rows = seller_application_service.list_applications(db, "rejected")
    return next(row for row in rows if row.id == application.id)
