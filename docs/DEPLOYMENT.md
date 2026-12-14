# Deployment

Everything runs on free tiers. Nothing is hosted on Render any more.

| Part | Where | Notes |
|---|---|---|
| Frontend (React/Vite, `frontend/`) | Vercel project `eshag-website` | Serves eshag.construction and www.eshag.construction |
| Backend (Django, `backend/`) | Vercel project `eshag-api` | https://eshag-api.vercel.app, runs in Frankfurt (`fra1`) |
| Database | Supabase project `eshag-website` (eu-central-1) | Postgres, free tier |
| Uploaded images | Cloudinary (`dce9e8zz5`) | |

Both Vercel projects deploy automatically on every push to `main`.

## How requests flow

The frontend calls `/api/v1/...` on its own domain. `frontend/vercel.json` proxies
`/api/*` to `https://eshag-api.vercel.app` and redirects `/admin` there.

## Backend environment variables (Vercel project `eshag-api`)

- `DATABASE_URL`: Supabase transaction pooler (port 6543), user `django_app.<project-ref>`
- `SECRET_KEY`, `DEBUG=False`
- `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`
- `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET` (the last two are needed for uploads)
- `GEMINI_API_KEY` (website chatbot; free key from https://aistudio.google.com/api-keys). Optional `GEMINI_MODEL`, default `gemini-flash-latest`. Without a key the chatbot answers from the FAQs and knowledge base only.

## Database changes (new Django migrations)

Vercel does not run `migrate` for you. After adding a migration, run it once from
your own computer against Supabase:

```bash
cd backend
DATABASE_URL="<the DATABASE_URL from Vercel>" python manage.py migrate
```

Supabase exposes the `public` schema through its Data API. Every Django table has
Row Level Security switched on with no policies, so that API cannot read them; Django
connects as the table owner and is not affected. An event trigger
(`rls_on_new_tables`) switches RLS on for tables that future migrations create.

## Supabase free tier

A free project is paused after 7 days without any database activity. Normal site
traffic keeps it awake. If it does pause, restore it from the Supabase dashboard.
