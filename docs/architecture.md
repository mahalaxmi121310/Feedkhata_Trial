# Architecture

Flutter mobile app (future) -> HTTPS REST API -> FastAPI routers -> Pydantic schemas -> service layer -> SQLAlchemy -> PostgreSQL.

The `shop_id` on business data is the tenant boundary. Every read and write must scope by the authenticated user's `shop_id`. Do not trust a shop identifier supplied by the client.

For AWS, a reasonable initial target is ECS Fargate or App Runner, RDS for PostgreSQL, Secrets Manager for secrets, CloudWatch for logs/alarms, and S3 for future backups/exports. Use private networking for RDS, TLS at the ingress, automated backups, and a migration job during deployment.
