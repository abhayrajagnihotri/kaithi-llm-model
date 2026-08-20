# KaithiAI Web — PostgreSQL + Prisma

Next.js frontend with **PostgreSQL**, **Prisma ORM**, and local file storage for Kaithi dataset collection.

## Architecture

```text
Frontend (React)
    ↓ fetch()
API Routes (/api/*)
    ↓
Services (business logic)
    ↓
Repositories (Prisma queries)
    ↓
PostgreSQL

File uploads → StorageProvider → /public/uploads/kaithi/
                                 (future: S3StorageProvider)
```

## Tech Stack

- Next.js App Router + TypeScript + Tailwind
- PostgreSQL 16
- Prisma ORM 6
- Local filesystem storage (S3-ready abstraction)
- HTTP-only session cookies (jose)

## Folder Structure

```text
web/
├── docker-compose.yml
├── prisma/
│   ├── schema.prisma
│   ├── seed.ts
│   └── migrations/
├── public/uploads/kaithi/     # Local image storage
└── src/
    ├── app/api/               # REST API routes
    ├── repositories/          # Prisma data access
    ├── services/              # Business logic (user, dataset, auth)
    ├── lib/storage/           # StorageProvider abstraction
    └── lib/api/client.ts      # Frontend API client
```

## Database Models

### User
| Field | Type |
|-------|------|
| id | cuid |
| name | string |
| email | string (unique) |
| password | string (bcrypt) |
| role | user \| admin |

### DatasetEntry
| Field | Type |
|-------|------|
| id | cuid |
| userId | FK → User |
| kaithiImagePath | string? (`/uploads/kaithi/...`) |
| kaithiText | string? |
| hindiTranslation | string |
| status | pending \| approved \| rejected |
| createdAt / updatedAt | DateTime |

## Setup

### 1. Start PostgreSQL

```bash
cd web
docker compose up -d
```

### 2. Configure environment

```bash
cp .env.example .env
```

Edit `.env` if needed. Default connects to Docker Postgres.

### 3. Run migrations & seed

```bash
npm install
npm run db:migrate    # or: npx prisma migrate deploy
npm run db:seed
```

### 4. Start dev server

```bash
npm run dev
```

Open [http://localhost:3000](http://localhost:3000)

### Seeded admin

| Email | Password |
|-------|----------|
| admin@test.com | admin123 |

## Storage Provider

Set in `.env`:

```env
STORAGE_PROVIDER=local   # default — saves to /public/uploads/kaithi/
STORAGE_PROVIDER=s3      # future — S3StorageProvider (stub)
```

Switching to S3 later only requires implementing `S3StorageProvider` — services and API routes stay unchanged.

## API Routes

| Method | Route | Description |
|--------|-------|-------------|
| POST | /api/auth/signup | Register user |
| POST | /api/auth/login | Login + session cookie |
| POST | /api/auth/logout | Clear session |
| GET | /api/auth/session | Current user |
| GET | /api/datasets?scope=mine\|all | List datasets |
| POST | /api/datasets | Create dataset (multipart) |
| GET | /api/datasets/stats | Dashboard analytics |
| PATCH | /api/datasets/bulk | Bulk approve/reject/delete |
| GET | /api/test-db | Verify PostgreSQL connection |
| GET | /api/datasets/user | Current user's datasets |
| PATCH | /api/admin/datasets/[id]/approve | Approve dataset |
| PATCH | /api/admin/datasets/[id]/reject | Reject dataset |
| DELETE | /api/admin/datasets/[id] | Delete dataset |

## Upload Flow

```
User selects image → POST /api/datasets (FormData)
    ↓
LocalFileStorageProvider saves to /public/uploads/kaithi/{uuid}.png
    ↓
Prisma creates DatasetEntry with kaithiImagePath + status=pending
    ↓
Admin reviews at /admin/uploads → approve/reject
```

## Scripts

```bash
npm run dev          # Dev server
npm run build        # Production build
npm run db:migrate   # Run migrations
npm run db:seed      # Seed admin user
npm run db:studio    # Prisma Studio GUI
```

## Dev Notes

- Uploaded images are gitignored under `public/uploads/kaithi/*`
- Session cookie: `kaithi_session`
- No AWS/Firebase — ready for S3 swap via `StorageProvider`
