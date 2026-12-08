"""One writer for order status, restock exactly once, and admin guards."""

import os

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ["DATABASE_URL"] = "sqlite:///./test_greenify.db"

from decimal import Decimal

import pytest
from fastapi import HTTPException

from app.core.security import hash_password
from app.database import Base, SessionLocal, engine
from app.models.category import Category
from app.models.order import Order, OrderItem
from app.models.product import Product
from app.models.user import User
from app.schemas.order import OrderCreate, OrderItemCreate
from app.services.auth_service import set_user_active, set_user_role
from app.services.order_service import admin_update_order_status, place_order
from app.services.product_service import house_seller
from app.services.seller_service import set_item_status

PASSWORD = "Passw0rd!x"


@pytest.fixture(scope="module")
def world():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        admin = User(full_name="Root", email="root@writer.example.com", password=hash_password(PASSWORD),
                     role="admin", is_admin=True, is_active=True)
        other_admin = User(full_name="Second", email="second@writer.example.com", password=hash_password(PASSWORD),
                           role="admin", is_admin=True, is_active=True)
        buyer = User(full_name="Mona", email="mona@writer.example.com", password=hash_password(PASSWORD),
                     role="customer", is_active=True)
        seller = User(full_name="Delta Nursery", email="delta@writer.example.com",
                      password=hash_password(PASSWORD), role="seller", is_active=True)
        db.add_all([admin, other_admin, buyer, seller])
        db.flush()
        category = Category(name="Plants", name_ar="نباتات")
        db.add(category)
        db.flush()
        house = house_seller(db)
        db.flush()
        yield {"db": db, "admin": admin, "other_admin": other_admin, "buyer": buyer,
               "seller": seller, "category": category, "house": house}
    finally:
        db.close()


def _product(db, world, name, stock=10, price="40.00", seller_id=None):
    row = Product(category_id=world["category"].id, name=name, price=Decimal(price), stock=stock,
                  seller_id=seller_id if seller_id is not None else world["seller"].id,
                  search_text=name.lower())
    db.add(row)
    db.flush()
    return row


def _order_with_two_lines(db, world, qty_a=2, qty_b=1):
    a = _product(db, world, f"Basil {qty_a}{qty_b}", stock=10)
    b = _product(db, world, f"Mint {qty_a}{qty_b}", stock=10)
    order = Order(user_id=world["buyer"].id, total_amount=Decimal("0.00"), status="pending",
                  payment_method="cash_on_delivery", payment_status="pending",
                  shipping_address="12 El Nasr St, Maadi")
    db.add(order)
    db.flush()
    line_a = OrderItem(order_id=order.id, product_id=a.id, seller_id=world["seller"].id,
                       item_name=a.name, unit_price=a.price, quantity=qty_a,
                       subtotal=a.price * qty_a)
    line_b = OrderItem(order_id=order.id, product_id=b.id, seller_id=world["seller"].id,
                       item_name=b.name, unit_price=b.price, quantity=qty_b,
                       subtotal=b.price * qty_b)
    db.add_all([line_a, line_b])
    db.flush()
    order.total_amount = line_a.subtotal + line_b.subtotal
    # The order was placed, so the units already left the shelf.
    a.stock -= qty_a
    b.stock -= qty_b
    db.commit()
    return order, line_a, line_b, a, b


def test_seller_cancel_restocks_once_and_rolls_up(world):
    db = world["db"]
    order, line_a, line_b, a, b = _order_with_two_lines(db, world)

    set_item_status(db, world["seller"], line_a.id, "cancelled")
    db.refresh(a)
    db.refresh(order)
    assert a.stock == 10, "the cancelled line's units go back on the shelf"
    assert line_a.status == "cancelled"
    assert order.status == "pending", "the other line is still waiting to be packed"

    # Asking again must not restock a second time.
    set_item_status(db, world["seller"], line_a.id, "cancelled")
    db.refresh(a)
    assert a.stock == 10

    with pytest.raises(HTTPException) as raised:
        set_item_status(db, world["seller"], line_a.id, "processing")
    assert raised.value.status_code == 409, "a cancelled line stays cancelled"


def test_order_cancels_itself_when_every_line_is_gone(world):
    db = world["db"]
    order, line_a, line_b, a, b = _order_with_two_lines(db, world, 1, 1)
    set_item_status(db, world["seller"], line_a.id, "cancelled")
    set_item_status(db, world["seller"], line_b.id, "cancelled")
    db.refresh(order)
    assert order.status == "cancelled"


def test_buyer_sees_the_least_advanced_line(world):
    db = world["db"]
    order, line_a, line_b, a, b = _order_with_two_lines(db, world, 1, 1)
    set_item_status(db, world["seller"], line_a.id, "delivered")
    db.refresh(order)
    assert order.status == "pending", "one nursery shipping does not speak for the other"
    set_item_status(db, world["seller"], line_b.id, "processing")
    db.refresh(order)
    assert order.status == "processing"
    set_item_status(db, world["seller"], line_b.id, "delivered")
    db.refresh(order)
    assert order.status == "delivered"


def test_admin_status_lands_on_the_lines(world):
    db = world["db"]
    order, line_a, line_b, a, b = _order_with_two_lines(db, world, 1, 1)

    admin_update_order_status(db, order.id, "shipped")
    db.refresh(line_a)
    db.refresh(line_b)
    db.refresh(order)
    assert (line_a.status, line_b.status, order.status) == ("shipped", "shipped", "shipped")

    # A seller's later update must build on that, not wipe it out.
    set_item_status(db, world["seller"], line_a.id, "delivered")
    db.refresh(order)
    assert order.status == "shipped"
    assert line_b.status == "shipped"


def test_admin_cancel_restocks_each_line_once(world):
    db = world["db"]
    order, line_a, line_b, a, b = _order_with_two_lines(db, world, 2, 3)

    admin_update_order_status(db, order.id, "cancelled")
    db.refresh(a)
    db.refresh(b)
    db.refresh(order)
    assert (a.stock, b.stock) == (10, 10)
    assert (line_a.status, line_b.status, order.status) == ("cancelled", "cancelled", "cancelled")

    admin_update_order_status(db, order.id, "cancelled")
    db.refresh(a)
    db.refresh(b)
    assert (a.stock, b.stock) == (10, 10), "a second cancel adds nothing back"


def test_retried_checkout_places_one_order(world):
    db = world["db"]
    product = _product(db, world, "Rosemary", stock=10)
    payload = OrderCreate(
        items=[OrderItemCreate(product_id=product.id, quantity=2)],
        shipping_address="12 El Nasr St, Maadi",
        contact_name="Mona",
        contact_phone="+201000000000",
        idempotency_key="checkout-key-0001",
    )
    first = place_order(db, world["buyer"], payload)
    second = place_order(db, world["buyer"], payload)
    db.refresh(product)
    assert first.id == second.id
    assert product.stock == 8, "the retry must not hold the stock twice"
    assert db.query(Order).filter(Order.idempotency_key == "checkout-key-0001").count() == 1

    fresh = payload.model_copy(update={"idempotency_key": "checkout-key-0002"})
    third = place_order(db, world["buyer"], fresh)
    db.refresh(product)
    assert third.id != first.id
    assert product.stock == 6


def test_admin_cannot_change_their_own_access(world):
    db = world["db"]
    with pytest.raises(HTTPException) as raised:
        set_user_active(db, world["admin"], world["admin"].id, False)
    assert raised.value.status_code == 400

    with pytest.raises(HTTPException) as raised:
        set_user_role(db, world["admin"], world["admin"].id, "customer")
    assert raised.value.status_code == 400


def test_the_house_seller_and_shops_are_not_role_targets(world):
    db = world["db"]
    with pytest.raises(HTTPException) as raised:
        set_user_active(db, world["admin"], world["house"].id, False)
    assert raised.value.status_code == 400

    with pytest.raises(HTTPException) as raised:
        set_user_role(db, world["admin"], world["seller"].id, "customer")
    assert raised.value.status_code == 400


def test_the_last_admin_cannot_be_demoted(world):
    db = world["db"]
    admin, other_admin = world["admin"], world["other_admin"]

    # One admin closes the other's account, leaving a single active admin.
    set_user_active(db, other_admin, admin.id, False)
    db.refresh(admin)
    assert admin.is_active is False

    # A non-admin caller stands in for a script or a stale token: the service
    # still refuses to leave the site without an admin.
    with pytest.raises(HTTPException) as raised:
        set_user_role(db, world["buyer"], other_admin.id, "customer")
    assert raised.value.status_code == 400

    with pytest.raises(HTTPException) as raised:
        set_user_active(db, world["buyer"], other_admin.id, False)
    assert raised.value.status_code == 400

    set_user_active(db, other_admin, admin.id, True)


def test_repeated_product_lines_merge(world):
    db = world["db"]
    product = _product(db, world, "Oregano", stock=10)
    order = place_order(
        db,
        world["buyer"],
        OrderCreate(
            items=[
                OrderItemCreate(product_id=product.id, quantity=2),
                OrderItemCreate(product_id=product.id, quantity=1),
            ],
            shipping_address="12 El Nasr St, Maadi",
            contact_name="Mona",
            contact_phone="+201000000000",
            idempotency_key="merge-key-0001",
        ),
    )
    lines = db.query(OrderItem).filter(OrderItem.order_id == order.id).all()
    db.refresh(product)
    assert len(lines) == 1, "the same plant twice is one line"
    assert lines[0].quantity == 3
    assert product.stock == 7
    assert Decimal(str(order.total_amount)) == Decimal("120.00")


def test_a_zero_discount_is_a_real_price(world):
    db = world["db"]
    product = _product(db, world, "Sample Sachet", stock=5, price="40.00")
    product.discount_price = Decimal("0.00")
    db.commit()
    order = place_order(
        db,
        world["buyer"],
        OrderCreate(
            items=[OrderItemCreate(product_id=product.id, quantity=1)],
            shipping_address="12 El Nasr St, Maadi",
            contact_name="Mona",
            contact_phone="+201000000000",
            idempotency_key="free-key-0001",
        ),
    )
    line = db.query(OrderItem).filter(OrderItem.order_id == order.id).first()
    assert Decimal(str(line.unit_price)) == Decimal("0.00")
    assert Decimal(str(order.total_amount)) == Decimal("0.00")


def test_a_basket_of_fifty_one_lines_is_refused(world):
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        OrderCreate(
            items=[OrderItemCreate(product_id=1, quantity=1) for _ in range(51)],
            shipping_address="12 El Nasr St, Maadi",
        )


def test_category_names_ignore_case_and_loops_are_refused(world):
    from app.schemas.product import CategoryCreate, CategoryUpdate
    from app.services.product_service import create_category, update_category

    db = world["db"]
    parent = create_category(db, CategoryCreate(name="Seedlings"))
    with pytest.raises(HTTPException) as raised:
        create_category(db, CategoryCreate(name="  seedlings "))
    assert raised.value.status_code == 400

    child = create_category(db, CategoryCreate(name="Seed Trays", parent_id=parent.id))
    with pytest.raises(HTTPException) as raised:
        update_category(db, parent.id, CategoryUpdate(parent_id=child.id))
    assert raised.value.status_code == 400, "a parent cannot become its child's child"


def test_email_case_cannot_open_a_second_account(world):
    from app.schemas.user import UserRegister
    from app.services.auth_service import login_user_with_credentials, register_user

    db = world["db"]
    first = register_user(
        db,
        UserRegister(full_name="Case One", email="Case@Writer.Example.com", password="Passw0rd!x"),
    )
    assert first.email == "case@writer.example.com"

    with pytest.raises(HTTPException) as raised:
        register_user(
            db,
            UserRegister(full_name="Case Two", email="case@writer.example.com", password="Passw0rd!x"),
        )
    assert raised.value.status_code == 400

    # The login form accepts whatever case the person types.
    token = login_user_with_credentials(db, "CASE@writer.example.com", "Passw0rd!x")
    assert token.access_token
