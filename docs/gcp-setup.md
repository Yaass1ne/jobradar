# Google Cloud setup

One-time steps to connect jobradar to BigQuery in **sandbox mode** (no card, no cost).

## 1. Project and login

1. Open <https://console.cloud.google.com/bigquery>, accept the terms and create a project.
   Do not enable billing.
2. Install the CLI: `winget install Google.CloudSDK`, then open a new terminal.
3. Log in, once for the CLI and once for Python and dbt:

```bash
gcloud auth login
gcloud config set project YOUR_PROJECT_ID
gcloud auth application-default login
```

Then try the pipeline from the repo root (Git Bash):

```bash
export GCP_PROJECT_ID=YOUR_PROJECT_ID
uv run python -m ingest
uv run python -m ingest.load
cd warehouse/dbt && uv run --group dbt dbt build --profiles-dir .
```

## 2. Keyless login for GitHub Actions

**Why:** a service-account key is a password that can leak. With *workload identity federation*,
GitHub signs a short-lived token saying "this is the main branch of this repo", and Google swaps
it for temporary access. Nothing secret is stored.

Run in Git Bash:

```bash
PROJECT_ID=YOUR_PROJECT_ID
REPO=Yaass1ne/jobradar
NUMBER=$(gcloud projects describe $PROJECT_ID --format='value(projectNumber)')
SA=jobradar-ingest@$PROJECT_ID.iam.gserviceaccount.com

gcloud services enable iam.googleapis.com iamcredentials.googleapis.com sts.googleapis.com bigquery.googleapis.com
gcloud iam service-accounts create jobradar-ingest

# May run queries and write tables, nothing else.
for ROLE in roles/bigquery.jobUser roles/bigquery.dataEditor; do
  gcloud projects add-iam-policy-binding $PROJECT_ID --member="serviceAccount:$SA" --role=$ROLE --condition=None
done

gcloud iam workload-identity-pools create github --location=global
gcloud iam workload-identity-pools providers create-oidc jobradar \
  --location=global --workload-identity-pool=github \
  --issuer-uri=https://token.actions.githubusercontent.com \
  --attribute-mapping="google.subject=assertion.sub,attribute.repository=assertion.repository" \
  --attribute-condition="assertion.repository == '$REPO' && assertion.ref == 'refs/heads/main'"

gcloud iam service-accounts add-iam-policy-binding $SA \
  --role=roles/iam.workloadIdentityUser \
  --member="principalSet://iam.googleapis.com/projects/$NUMBER/locations/global/workloadIdentityPools/github/attribute.repository/$REPO"

gh variable set GCP_SERVICE_ACCOUNT --body "$SA"
gh variable set GCP_WIF_PROVIDER --body "projects/$NUMBER/locations/global/workloadIdentityPools/github/providers/jobradar"
gh variable set GCP_PROJECT_ID --body "$PROJECT_ID" # last: this one switches the daily run on
```

Check it with `gh workflow run daily.yml`, then `gh run watch`.
