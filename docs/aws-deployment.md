# AWS deployment checklist

1. Build and scan the backend container image in CI.
2. Push the image to Amazon ECR.
3. Provision PostgreSQL on Amazon RDS in private subnets; enable encryption and automated backups.
4. Store `SECRET_KEY` and database credentials in AWS Secrets Manager; inject at runtime.
5. Deploy API to ECS Fargate behind an Application Load Balancer with HTTPS.
6. Restrict database security group ingress to the API task security group only.
7. Run `alembic upgrade head` as a one-off deployment/migration task, not concurrently in every API replica.
8. Send structured application logs to CloudWatch; configure alarms and health checks.
9. Configure allowed CORS origins to the real mobile/web origins (or keep empty for native mobile-only API).
10. Add WAF/rate limiting, dependency/container scanning, backup restore tests, and operational alerts before public launch.

Never commit `.env`, database passwords, JWT secrets, or production credentials.
