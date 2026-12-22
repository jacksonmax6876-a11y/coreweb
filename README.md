# COREWEB PROPULSE NG

**One Network. More Property Opportunities.**

A Nigerian real-estate agent network for approved property listings, saved client requirements, automatic property matching and agent collaboration.

## Platform features

- Public marketplace search and property details show administrator-approved listings only.
- Each agent has a public profile showing their verification status and approved listings. Property pages can be shared by WhatsApp or copied as a link, with listing image and description previews for social platforms.
- The marketplace is linked from both the agent and administrator dashboards.
- Account types are **Real Estate Agent** and **Administrator**. Agent signup requires a WhatsApp number; administrators are promoted privately.
- Agents submit genuine property listings with a distinct photo uploaded from their device. Duplicate listing details and identical image files are rejected. An administrator reviews each listing.
- An agent's client property search and saved requests unlock after five distinct properties belonging to that agent have been approved. Administrators can grant or revoke early search access for an individual agent; the agent must still complete WhatsApp setup.
- Saved client requests match approved listings by sale/rent, location, budget, property type and bedroom requirements. Both participating agents receive an in-app notification.
- Collaboration is optional and disabled until an agent enables it in dashboard profile settings. Disabled agents cannot send or accept platform requests; uploads, search, matching and subscriptions remain available. Matches never create collaboration requests automatically. Agents can still contact one another via WhatsApp from property details. Participating agents can agree commission terms; a property connection is successful only after both agents confirm the client was contacted.
- Each agent gets one free successful connection. Further successful connections require an active Pro or Premium subscription.
- Pro costs **₦5,000 per month**. Premium costs **₦10,000 per month** and includes up to three featured, approved properties.
- Manual PalmPay subscription payment uses a receipt upload and administrator approval. Receipt files are stored privately and can be retrieved only by the submitting agent or an administrator.
- A referral is successful when the referred agent completes setup and has five distinct properties approved. Five successful referrals grant one free Pro month; ten grant one free Premium month.
- The administrator dashboard covers agents, property approvals, private payment receipts, subscriptions and expiry, referrals, collaborations, featured placements, and platform analytics.
- The installable PWA includes a manifest, 192px/512px app icons, a service worker, offline fallback, in-app notifications, and optional web push.
- Existing buyer records are preserved during migration as agent accounts that must complete WhatsApp setup. Existing administrator records and passwords remain unchanged.

Administrator approval is an operational review, not a guarantee of ownership, availability or title. Agents and clients must verify property information independently.

## Quick start

### Local development without Docker

Backend:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

The backend uses `backend/propulse.db` when started from the `backend` folder. On startup it creates new tables, applies additive legacy schema updates, preserves existing records and migrates legacy buyer-role accounts into agent onboarding.

Frontend, in a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Set `NEXT_PUBLIC_API_URL=http://localhost:8000` in `frontend/.env.local` if needed. The frontend is at http://localhost:3000.

### Docker Compose

Copy `.env.example` to `.env`, set a strong `SECRET_KEY` and database password, then run:

```powershell
docker compose up --build
```

PostgreSQL data, uploaded property photos and private payment receipts are persisted by the Compose volumes.

### Deploying the frontend to Vercel

The Next.js frontend can be deployed to Vercel. The FastAPI API can run on Render's free web service, with PostgreSQL and uploaded files hosted separately on Supabase Free. Vercel does not provide the persistent backend storage this app needs.

1. Deploy the frontend from the `frontend` directory with the Vercel CLI. The included `render.yaml` is a Render Blueprint for a free API web service backed by Supabase Postgres and Storage.
2. For a Git-connected Vercel project, set **Root Directory** to `frontend` and keep the framework preset as **Next.js**.
3. Add these Production environment variables, replacing the example URLs with your deployed domains:

   ```text
   NEXT_PUBLIC_API_URL=https://api.example.com
   API_INTERNAL_URL=https://api.example.com
   NEXT_PUBLIC_SITE_URL=https://www.example.com
   ```

   `NEXT_PUBLIC_API_URL` is used by browser requests. `API_INTERNAL_URL` is used by the server-rendered property sharing metadata. Set both to the publicly reachable HTTPS API URL.
4. Create a Supabase Free project. Create a public `property-images` bucket and a private `private-receipts` bucket. Configure the Render Blueprint's `DATABASE_URL`, `SUPABASE_URL`, and `SUPABASE_SERVICE_ROLE_KEY` with your Supabase project's values. Use the Supabase session pooler connection string for `DATABASE_URL`; keep the service-role key only in the backend environment.
5. Keep `CORS_ORIGINS` limited to the exact Vercel production and custom-domain origins, for example `https://coreweb-propulse-ng.vercel.app,https://www.example.com`.
6. Redeploy the Vercel frontend after setting its environment variables. Check `/api/health` on the API and test agent sign-in, listing uploads, and payment receipt uploads on the deployed site.

Supabase Free includes 500 MB of database storage and 1 GB of file storage; free projects may pause after a week without activity. Render's free web service can spin down after 15 minutes of inactivity and has an ephemeral filesystem, so database and uploaded-file data must use Supabase. Render does not migrate local accounts, listings, or enquiries; do not upload the local database or expose the service-role key to the frontend.

## Administrator access

Register an agent account, then promote its email from the backend folder:

```powershell
cd backend
python -m app.promote_admin your-email@example.com
```

For Docker:

```powershell
docker compose exec backend python -m app.promote_admin your-email@example.com
```

Sign in again; administrator accounts are directed to `/admin`. Public registration cannot create administrator accounts.

Administrators can update the PalmPay transfer instructions shown to agents from the **Payment setup** section of the dashboard. Payment approval creates a subscription only after the receipt is reviewed.

## Web push setup

In-app match notifications work without additional setup. Web push requires a VAPID key pair and browser permission.

Generate a key pair (the private key is written outside the project directory):

```powershell
cd backend
python -m app.generate_vapid
```

Set `VAPID_PUBLIC_KEY` to the printed public key, `VAPID_PRIVATE_KEY` to the generated PEM file path, and `VAPID_SUBJECT` to a contact URI in the environment used by the backend. For Docker, configure these in the root `.env`; for local development, configure them in `backend/.env`. Restart the backend, sign in as an agent, and choose **Enable push notifications** from the agent dashboard.

Never commit the VAPID private key or `.env` files.

## Verification

Backend tests:

```powershell
cd backend
python -m unittest discover -s tests -v
```

Frontend type-check and production build:

```powershell
cd frontend
npx tsc --noEmit
npm run build
```

No sample agents, properties, referrals or payments are inserted by application startup.

## Before production

- Back up the configured database before applying schema updates.
- Use a managed secrets store for database credentials, JWT signing keys and VAPID private keys.
- Configure HTTPS, monitoring, rate limits, email verification, password recovery, consent/privacy notices, NDPA review, retention and backups.
- Verify agent identities, listing authorization, ownership and legal title through an operational review process.
- Consider Alembic migrations and PostGIS/search indexing as data volume grows.
