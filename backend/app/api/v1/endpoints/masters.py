from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.dependencies import get_current_user
from app.models import Customer, Supplier, Product, User
from app.schemas import CustomerIn, CustomerOut, SupplierIn, SupplierOut, ProductIn, ProductOut

customers = APIRouter()
suppliers = APIRouter()
products = APIRouter()

@customers.post("", response_model=CustomerOut, status_code=201)
def add_customer(data: CustomerIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    obj = Customer(shop_id=user.shop_id, **data.model_dump())
    db.add(obj); db.commit(); db.refresh(obj); return obj

@customers.get("", response_model=list[CustomerOut])
def list_customers(skip: int = 0, limit: int = 100, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return db.scalars(select(Customer).where(Customer.shop_id == user.shop_id, Customer.is_active.is_(True)).order_by(Customer.name).offset(skip).limit(min(limit, 200))).all()

@customers.patch("/{customer_id}", response_model=CustomerOut)
def update_customer(customer_id: str, data: CustomerIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    obj = db.scalar(select(Customer).where(Customer.id == customer_id, Customer.shop_id == user.shop_id))
    if not obj: raise HTTPException(404, "Customer not found")
    for k,v in data.model_dump().items(): setattr(obj,k,v)
    db.commit(); db.refresh(obj); return obj

@suppliers.post("", response_model=SupplierOut, status_code=201)
def add_supplier(data: SupplierIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    obj = Supplier(shop_id=user.shop_id, **data.model_dump())
    db.add(obj); db.commit(); db.refresh(obj); return obj

@suppliers.get("", response_model=list[SupplierOut])
def list_suppliers(skip: int = 0, limit: int = 100, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return db.scalars(select(Supplier).where(Supplier.shop_id == user.shop_id, Supplier.is_active.is_(True)).order_by(Supplier.name).offset(skip).limit(min(limit,200))).all()

@products.post("", response_model=ProductOut, status_code=201)
def add_product(data: ProductIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    obj = Product(shop_id=user.shop_id, **data.model_dump())
    db.add(obj); db.commit(); db.refresh(obj); return obj

@products.get("", response_model=list[ProductOut])
def list_products(skip: int = 0, limit: int = 100, low_stock: bool = False, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    q = select(Product).where(Product.shop_id == user.shop_id, Product.is_active.is_(True))
    if low_stock: q = q.where(Product.stock_qty <= Product.low_stock_threshold)
    return db.scalars(q.order_by(Product.name).offset(skip).limit(min(limit,200))).all()

@products.patch("/{product_id}", response_model=ProductOut)
def update_product(product_id: str, data: ProductIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    obj = db.scalar(select(Product).where(Product.id == product_id, Product.shop_id == user.shop_id))
    if not obj: raise HTTPException(404, "Product not found")
    for k,v in data.model_dump().items(): setattr(obj,k,v)
    db.commit(); db.refresh(obj); return obj
