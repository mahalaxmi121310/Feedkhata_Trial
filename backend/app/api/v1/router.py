from fastapi import APIRouter

from app.api.v1.endpoints import (
    admin,
    auth,
    books,
    customers,
    dashboard,
    products,
    purchases,
    reports,
    sales,
    settings,
    suppliers,
)

api_router = APIRouter()
api_router.include_router(admin.router, prefix="/admin", tags=["Admin"])
api_router.include_router(auth.router, prefix="/auth", tags=["Authentication"])
# Spec places GET /me at /api/v1/me
api_router.add_api_route("/me", auth.me, methods=["GET"], tags=["Authentication"])
api_router.include_router(dashboard.router, prefix="/dashboard", tags=["Dashboard"])
api_router.include_router(customers.router, prefix="/customers", tags=["Customers"])
api_router.include_router(suppliers.router, prefix="/suppliers", tags=["Suppliers"])
api_router.include_router(products.router, prefix="/products", tags=["Products & Stock"])
api_router.include_router(products.adjustments, prefix="/stock-adjustments", tags=["Products & Stock"])
api_router.include_router(sales.router, prefix="/sales", tags=["Sales"])
api_router.include_router(purchases.router, prefix="/purchases", tags=["Purchases"])
api_router.include_router(books.router, prefix="/books", tags=["Books"])
api_router.include_router(reports.router, prefix="/reports", tags=["Reports"])
api_router.include_router(settings.router, prefix="/settings", tags=["Settings"])
