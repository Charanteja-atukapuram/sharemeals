# Deployment checklist

## Render demo deployment

The root `render.yaml` Blueprint defines the FastAPI backend, React static site, and PostgreSQL database. The backend runs Alembic migrations before starting Uvicorn, the frontend gets the backend URL from Render, and CORS is limited to the deployed frontend origin. The database is configured for private networking and PostGIS.

To deploy:

1. Push this repository to a Git provider supported by Render.
2. In Render, create a Blueprint instance and select this repository and branch.
3. Review the services before confirming. This demo Blueprint uses free plans: the backend can spin down when idle, and the PostgreSQL database expires 30 days after creation. Upgrade the database before expiry to retain data; choose paid plans for production use.
4. Wait for the database, backend, and frontend to finish deploying. Check the backend's `/health` endpoint and open the frontend URL shown by Render.
5. Keep generated secrets in Render's environment settings. Do not copy production credentials into the repository or share them in chat.

The blueprint generates `SECRET_KEY`, wires the private database URL, and configures CORS for `https://sharemeal-frontend.onrender.com`. If Render assigns a different frontend hostname or you add a custom domain, update `CORS_ORIGINS` in the backend service settings to the exact frontend origin and redeploy. Image uploads remain disabled until you add Cloudinary credentials in the backend service settings.

## Production readiness

- Replace free plans with paid plans and confirm database backup/retention settings before relying on hosted data.
- Review CORS and HTTPS settings if adding custom domains.
- Replace the public OSRM demo endpoint with a service whose usage limits and availability meet your needs.
- Configure Cloudinary and test upload limits.
- Run migrations against a staging database before production traffic.
- Add password reset and verified contact channels.
- Review food eligibility policy with local food-safety experts.
- Add monitoring, backups, alerting and operational escalation for unmatched donations or unassigned volunteer tasks.
- Do not use local/demo credentials in production.
