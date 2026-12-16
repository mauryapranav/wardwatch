# WardWatch Security Setup

## Service Account: Least-Privilege Principle

### Why NOT to use the default compute service account

Google Cloud projects come with a "default compute service account" that is automatically
assigned to Cloud Run services if you don't specify one. **DO NOT USE IT** for WardWatch because:

1. **Over-permissioned**: The default compute SA has `roles/editor` which grants read/write
   access to almost all GCP services — far more than WardWatch needs.
2. **Blast radius**: If the Cloud Run container is compromised, an attacker with the default SA
   could read/write to all GCP services in your project.
3. **Compliance**: DPDP (India's data protection law) requires access controls proportional
   to data sensitivity. Granting excessive roles violates this principle.

### WardWatch Service Account: `wardwatch-api-sa`

This SA has exactly 4 roles — no more, no less:

| Role | Why Needed |
|------|------------|
| `roles/datastore.user` | Read/write Firestore documents |
| `roles/storage.objectAdmin` | Upload/manage campaign photos in GCS |
| `roles/secretmanager.secretAccessor` | Read API keys from Secret Manager |
| `roles/logging.logWriter` | Write audit logs to Cloud Logging |

### Setup
```bash
# Run the setup script (idempotent)
./scripts/setup_service_account.sh wardwatch-2c4fd

# Deploy Cloud Run with this service account
gcloud run deploy wardwatch-api \
  --service-account=wardwatch-api-sa@wardwatch-2c4fd.iam.gserviceaccount.com \
  ...
```

### What NOT to do
- ❌ Do NOT use the default compute SA (`{project_number}-compute@developer.gserviceaccount.com`)
- ❌ Do NOT grant `roles/editor` or `roles/owner`
- ❌ Do NOT use a service account key file (use Workload Identity instead)
- ❌ Do NOT commit service account key JSON files

## Secrets Management

All secrets are stored in Google Cloud Secret Manager:
- `gemini-api-key` — Gemini API key
- `sendgrid-api-key` — SendGrid API key  
- `maps-api-key` — Google Maps API key (geocoding only, backend use)

Secrets are NEVER:
- Hardcoded in source code
- Stored in environment variables in Cloud Run (use Secret Manager)
- Logged or printed
- Committed to git

## App Check

Firebase App Check prevents unauthorized clients from accessing Firebase resources.
See `mobile/APP_CHECK_SETUP.md` for configuration instructions.

## Firestore Rules

Production-ready rules in `firebase/firestore.rules`. Key points:
- No `allow read, write: if true` anywhere
- Every collection has specific auth conditions
- Campaign creation requires `phone_verified` claim
- Official reads restricted to self or admin
- Audit logs are admin-only

## Storage Rules

Production-ready rules in `firebase/storage.rules`. Key points:
- No public read access to campaign photos
- Write restricted to authenticated users with valid image type and size
- AI analysis folder restricted to system agents
