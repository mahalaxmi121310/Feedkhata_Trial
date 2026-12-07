from datetime import date, timedelta
from decimal import Decimal
from getpass import getpass

import typer
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models import Customer, Product, Shop, Supplier, User
from app.schemas import PurchaseIn, PurchaseItemIn, SaleIn, SaleItemIn
from app.services import purchases as purchase_service
from app.services import sales as sales_service

cli = typer.Typer(help="Feedkhata administrative commands")


@cli.command("create-owner")
def create_owner(
    email: str = typer.Option(...),
    name: str = typer.Option(...),
    shop_name: str = typer.Option("My Feed Shop"),
):
    password = getpass("Set owner password (minimum 12 characters): ")
    confirmation = getpass("Confirm password: ")
    if password != confirmation:
        raise typer.BadParameter("Passwords do not match")
    db: Session = SessionLocal()
    try:
        if db.query(User).filter(User.email == email.lower()).first():
            raise typer.BadParameter("Email already exists")
        shop = Shop(name=shop_name, owner_name=name)
        db.add(shop)
        db.flush()
        user = User(
            shop_id=shop.id,
            name=name,
            email=email.lower(),
            password_hash=hash_password(password),
            role="owner",
        )
        db.add(user)
        db.commit()
        typer.echo(f"Owner created for shop '{shop_name}'")
    finally:
        db.close()


@cli.command("seed")
def seed(
    email: str = typer.Option("owner@example.com"),
    password: str = typer.Option("Feedkhata@123"),
    reset: bool = typer.Option(False, help="Delete existing shop data first (dev only)"),
):
    """Seed demo shop with products, 2 batches each, customers, suppliers, and sample sales."""
    db: Session = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email.lower()).first()
        if not user:
            shop = Shop(name="Demo Feed Shop", owner_name="Shop Owner", opening_cash=Decimal("5000"))
            db.add(shop)
            db.flush()
            user = User(
                shop_id=shop.id,
                name="Shop Owner",
                email=email.lower(),
                password_hash=hash_password(password),
                role="owner",
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            typer.echo(f"Created owner {email}")
        else:
            typer.echo(f"Using existing owner {email}")

        # Simple user proxy for services
        class U:
            pass

        u = U()
        u.id = user.id
        u.shop_id = user.shop_id

        supplier_a = Supplier(shop_id=user.shop_id, name="Supplier A", phone="9000000001", village="Pune")
        supplier_b = Supplier(shop_id=user.shop_id, name="Supplier B", phone="9000000002", village="Nashik")
        customer = Customer(shop_id=user.shop_id, name="Ramesh Patil", phone="9800000001", village="Shirur")
        product = Product(
            shop_id=user.shop_id,
            name="Cattle Feed 50kg",
            brand="X",
            unit="bag",
            low_stock_limit=Decimal("20"),
        )
        db.add_all([supplier_a, supplier_b, customer, product])
        db.commit()
        db.refresh(supplier_a)
        db.refresh(supplier_b)
        db.refresh(customer)
        db.refresh(product)

        today = date.today()
        purchase_service.create_purchase(
            db,
            u,
            PurchaseIn(
                supplier_id=supplier_a.id,
                purchase_date=today - timedelta(days=10),
                items=[
                    PurchaseItemIn(
                        product_id=product.id,
                        qty=Decimal("100"),
                        purchase_price=Decimal("80"),
                        selling_price=Decimal("100"),
                    )
                ],
                payment_mode="credit",
                paid_amount=Decimal("0"),
            ),
        )
        purchase_service.create_purchase(
            db,
            u,
            PurchaseIn(
                supplier_id=supplier_b.id,
                purchase_date=today - timedelta(days=5),
                items=[
                    PurchaseItemIn(
                        product_id=product.id,
                        qty=Decimal("80"),
                        purchase_price=Decimal("100"),
                        selling_price=Decimal("120"),
                    )
                ],
                payment_mode="credit",
                paid_amount=Decimal("0"),
            ),
        )
        sales_service.preview_or_create_sale(
            db,
            u,
            SaleIn(
                customer_id=customer.id,
                sale_date=today,
                items=[SaleItemIn(product_id=product.id, qty=Decimal("60"))],
                discount=Decimal("0"),
                payment_mode="cash",
                paid_amount=Decimal("6000"),
                note="Seed sale",
            ),
            persist=True,
        )
        typer.echo("Seed data created:")
        typer.echo(f"  email={email}")
        typer.echo(f"  password={password}")
        typer.echo(f"  product={product.name} with 2 batches (100@100 then 80@120), one sale of 60 bags")
    finally:
        db.close()


if __name__ == "__main__":
    cli()
