<<<<<<< HEAD
# ShareMeal

**AI-assisted surplus food redistribution and volunteer logistics** — a three-role application for Donors, NGOs and Volunteers. There is intentionally no Administrator role or dashboard in this implementation.

## Product workflow

1. A **Donor** publishes surplus food with its name, category, veg/non-veg type, portions, preparation time, expiry/collection deadline, storage conditions, allergens and pickup location.
2. The backend runs configurable eligibility checks and a food-category suggestion. Eligibility is a preliminary rules screen, not a food-safety certification.
3. An **NGO** reviews eligible donations, sees explainable matching factors and chooses **Yes, book food** or **No, skip**. A skip is remembered for that NGO only; other NGOs can still see the donation.
4. On booking, ShareMeal assigns the nearest available volunteer with coordinates and no active task. If none is available, the task enters the volunteer queue.
5. A **Volunteer** accepts a queued task if needed, confirms pickup, follows the donor-to-NGO route when OSRM is available, and confirms delivery.
6. The **NGO** confirms receipt. Only then does the donation become `completed` and count toward completed impact statistics.

A requirement can also be posted by an NGO and fulfilled through multiple donations. Allocations validate category/type and remaining quantity, and each allocated donation creates its own volunteer handover.

## Technology

- Frontend: React 18, Vite, React Router, custom responsive CSS (ShareMeal forest-green/off-white visual system), Leaflet + OpenStreetMap.
- Backend: FastAPI, SQLAlchemy 2, Pydantic 2, JWT, Argon2.
- Database: PostgreSQL/PostGIS in Docker/production; SQLite for quick local tests.
- ML: TF-IDF + Logistic Regression for food category classification after enough real donor-selected labels; transparent keyword fallback during cold start. Random Forest and Gradient Boosting demand regressors train only after sufficient real NGO requirement history. Matching is an explainable weighted scoring algorithm, not mislabeled as a trained ML model.
- External services: OSRM for road routes, Cloudinary for image uploads (optional credentials).

## Project structure

```text
sharemeal/
├── backend/
│   ├── app/
│   │   ├── api/                 # auth, donor, NGO, volunteer and ML endpoints
│   │   ├── core/                # settings, database, JWT and password security
│   │   ├── ml/                  # food NLP and demand forecasting
│   │   ├── services/            # eligibility, matching and PostGIS helpers
│   │   ├── main.py
│   │   ├── models.py
│   │   └── schemas.py
│   ├── migrations/              # Alembic migration
│   ├── tests/
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── src/                     # React routes, role workspaces and design system
│   ├── package.json
│   └── Dockerfile
├── database/                    # PostGIS notes
├── docs/
├── ml/                          # model notes and future training data guidance
├── tests/
├── scripts/                    # one-command local launchers
├── docker-compose.yml
└── .env.example
```

## Quick start scripts

For a local development setup, the repository includes launch scripts that install backend/frontend dependencies and open the two development servers:

**Windows PowerShell** (run from the project root):

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\scripts\start-sharemeal.ps1
```

**macOS / Linux** (run from the project root):

```bash
chmod +x ./scripts/start-sharemeal.sh
./scripts/start-sharemeal.sh
```

The scripts require Python 3.11+ and Node.js 20+ with npm, plus internet access for the first dependency installation. They start the API at `http://localhost:8000`, the frontend at `http://localhost:5173`, and the API documentation at `http://localhost:8000/docs`. The default local backend uses SQLite and creates its tables automatically.

## Run locally — easiest path (Docker)

1. Install Docker Desktop / Docker Engine with Compose.
2. From the repository root run:

   ```bash
   docker compose up --build
   ```

3. Open the frontend at `http://localhost:5173`.
4. Open interactive API docs at `http://localhost:8000/docs`.

Docker Compose starts PostGIS, runs the Alembic migration, starts FastAPI and serves the Vite-built frontend via Nginx.

## Run locally — separate development servers

### Backend

```bash
cd backend
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp ../.env.example .env   # Windows: copy ..\\.env.example .env
uvicorn app.main:app --reload --port 8000
```

SQLite is the default local database. Tables are created on application startup. For PostgreSQL/PostGIS, set `DATABASE_URL` to a PostgreSQL connection string and run `alembic upgrade head` from `backend/` before starting the API.

### Frontend

```bash
cd frontend
npm install
# Create frontend/.env.local with VITE_API_URL=http://localhost:8000/api
npm run dev
```

The frontend expects Node 20+ and npm. If your machine is behind a restricted network, install dependencies when npm registry access is available.

## Environment variables

See `.env.example`. At minimum, production must set:

- `SECRET_KEY`: long random secret (never use the local example value).
- `DATABASE_URL`: Supabase/PostgreSQL connection string.
- `CORS_ORIGINS`: exact deployed frontend origin(s).
- `OSRM_BASE_URL`: routing service endpoint.
- `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET`: optional image uploads.

Never commit real credentials or `.env` files.

## Main API routes

| Method | Endpoint | Role |
|---|---|---|
| POST | `/api/auth/register` | Donor / NGO / Volunteer |
| POST | `/api/auth/login` | All three roles |
| GET | `/api/auth/me` | Authenticated |
| POST | `/api/donations` | Donor |
| GET | `/api/donations/mine` | Donor |
| GET | `/api/donations/available` | NGO |
| POST | `/api/donations/{id}/book` | NGO |
| POST | `/api/donations/{id}/decline` | NGO |
| POST | `/api/requirements` | NGO |
| GET | `/api/requirements/mine` | NGO |
| POST | `/api/requirements/{requirement_id}/allocate/{donation_id}` | NGO |
| GET | `/api/volunteer/assignments` | Volunteer |
| POST | `/api/volunteer/assignments/{id}/accept` | Volunteer |
| POST | `/api/volunteer/assignments/{id}/pickup` | Volunteer |
| POST | `/api/volunteer/assignments/{id}/deliver` | Volunteer |
| POST | `/api/ngo/assignments/{id}/confirm-receipt` | NGO |
| GET | `/api/routing/assignment/{id}` | Assigned volunteer / receiving NGO |
| GET | `/api/ml/classify?text=...` | Authenticated |
| GET | `/api/ml/forecast?category=meals&days_ahead=7` | NGO |
| GET | `/api/analytics/summary` | Authenticated |

## ML behaviour and honest cold starts

- **Food NLP:** Donor-selected categories are stored as labelled examples. Once at least 20 examples across at least two categories exist, the API fits a TF-IDF + Logistic Regression model. Until then, a keyword-based cold-start suggestion is returned with a confidence and explanation. A donor's manual category selection remains authoritative.
- **Demand forecasting:** Requirement records are the training observations. Fewer than 30 records returns a clearly labelled recent-average baseline (or no estimate if no history exists). At 30+ observations, Random Forest and Gradient Boosting are compared on a chronological holdout; the selected model is persisted as a Joblib artifact and MAE/RMSE are reported from that holdout.
- **Matching:** Weighted score: distance 30%, category 25%, quantity 20%, food type 10%, deadline feasibility 10%, urgency 5%. Incompatible requirements are filtered before ranking. Straight-line distance is labelled as such; PostGIS geography supports nearby discovery in PostgreSQL. OSRM supplies actual road distance/duration when available.
- **Food eligibility:** Expired items and invalid expiry order are blocked; uncertain preparation/storage conditions go to human review. These rules are configurable and are not a substitute for local food-safety policy or inspection.

## Tests

Backend tests are in `backend/tests` (currently 9 automated tests, including role boundaries, notification privacy, notification read state and the no-coordinate volunteer-queue fallback). Run:

```bash
cd backend
pytest -q
```

The end-to-end test covers three-role registration, donor publishing, NGO booking, volunteer handover, NGO receipt confirmation and role separation. A second workflow test covers 40 + 35 + 25 portions fulfilling a 100-portion NGO requirement without over-allocation.

## Current implementation status / known limitations

This is a complete runnable project foundation for the stated three-role workflow; external credentials and real-world deployment configuration remain environment-specific.

Implemented in this build:
- Three-role registration/login, Argon2 password hashes, JWT auth and backend role checks.
- Donor donation publishing and history.
- Eligibility checks with explanations.
- NGO available-donation feed, yes/no decision, weighted matching, food requirements and multi-donor allocation.
- Nearest available volunteer assignment when coordinates exist; volunteer queue fallback otherwise.
- Pickup, delivery and NGO receipt confirmation with lifecycle statuses.
- Leaflet map and OSRM route lookup when coordinates and routing service are available.
- Food category NLP cold-start and learned classifier path; demand forecast baseline and trained model path.
- Role-specific responsive dashboards and OpenAPI docs.

Still needed before production:
- Frontend dependency installation/build verification could not be completed in this build environment because npm registry installation timed out. The JSX and PWA source were syntax/manifest checked; run `npm install` and `npm run build` on a machine with npm registry access.
- Real-world food-safety policy review and human-review operations.
- External email/SMS/push delivery and password reset / phone OTP are not configured; in-app notifications are implemented.
- NGO legal-document verification workflow (there is intentionally no admin role; define a trusted external verification process if required).
- Multi-stop dispatch, vehicle-capacity constraints, dispatch fairness and automated reassignment after a missed pickup; current auto-dispatch selects the nearest available volunteer only when donor and volunteer coordinates are both present, otherwise it correctly leaves the task in the volunteer queue.
- PostGIS spatial columns are added by the PostgreSQL migration; verify this migration against your target Supabase project before deployment.
- Cloudinary credentials, Supabase credentials, Vercel/Render deployment and end-to-end browser tests.
- Persistent model registry/versioning and retraining schedule for ML models.

Do not deploy with the example `SECRET_KEY` or local database password.


## Latest build update — in-app notifications

ShareMeal now records role-specific in-app notifications for important events: eligible food listings for NGOs, NGO bookings for donors, volunteer assignments, pickup confirmation, delivery arrival, and final NGO receipt confirmation. The workspace header includes a notification bell with unread count, a recent notification list, individual read actions, and a mark-all-read action. Notifications are private to the signed-in account.

Database migration `0002_notifications` adds the notification store to existing deployments. Fresh installs also create the table through the application metadata.

## Install ShareMeal on Android / mobile

The frontend includes a lightweight Progressive Web App (PWA) shell. After deploying the frontend over HTTPS (or opening it on `localhost`), open ShareMeal in Chrome on Android, use the browser menu, and choose **Install app** or **Add to Home screen**. It opens in a standalone app-like window. The service worker caches the application shell and same-origin static assets for quicker repeat loads and an offline shell; authenticated API actions still require a network connection.

PWA assets live in `frontend/public/manifest.webmanifest`, `frontend/public/icon.svg`, and `frontend/public/sw.js`. The service worker is registered only in production builds.


## Build verification

- Backend automated suite: 9 passed.
- Alembic fresh SQLite upgrade: passed for `0001_initial` and `0002_notifications`.
- Frontend JSX syntax and PWA manifest: checked.
- Full Vite production bundle: not verified because `npm install` timed out in the build environment.
- Docker image build and live browser E2E: not run in this environment.

Do not interpret the food eligibility screen as a food-safety certification. Before real-world use, have the operating NGO and relevant food-safety authority define and enforce the actual handling, temperature, allergen, transport and distribution procedures.
=======
# sharemeal
>>>>>>> bf9aefd9234f1605a8dd0dbe44f3c0e5fe994ade
