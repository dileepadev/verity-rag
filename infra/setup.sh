#!/usr/bin/env bash
# One-time Google Cloud setup for the API (docs/runbook.md, "Deploy the API"). Safe to
# run again: it skips what exists. Needs gcloud, signed in as the project's owner.
#
#   GCP_PROJECT_ID=... BILLING_ACCOUNT=... infra/setup.sh
set -euo pipefail

: "${GCP_PROJECT_ID:?the Google Cloud project ID}"
: "${BILLING_ACCOUNT:?the billing account ID, for the budget alert}"
REGION="${REGION:-europe-west1}"
GITHUB_REPOSITORY="${GITHUB_REPOSITORY:-dileepadev/verity-rag}"
SECRETS=(database-url groq-api-key supabase-secret-key otel-headers)

here="$(cd "$(dirname "$0")" && pwd)"
api_account="verity-rag-api@${GCP_PROJECT_ID}.iam.gserviceaccount.com"
deploy_account="verity-rag-deploy@${GCP_PROJECT_ID}.iam.gserviceaccount.com"

say() { printf '\n== %s\n' "$*"; }
gc() { gcloud --project "$GCP_PROJECT_ID" --quiet "$@"; }
exists() { gc "$@" >/dev/null 2>&1; }

say "Services"
gc services enable run.googleapis.com artifactregistry.googleapis.com \
  secretmanager.googleapis.com iamcredentials.googleapis.com sts.googleapis.com \
  billingbudgets.googleapis.com

say "Budget alert at 1 (in the billing account's currency)"
if [ -z "$(gc billing budgets list --billing-account "$BILLING_ACCOUNT" \
  --filter 'displayName=verity-rag' --format 'value(name)')" ]; then
  gc billing budgets create --billing-account "$BILLING_ACCOUNT" --display-name verity-rag \
    --budget-amount 1 --filter-projects "projects/$GCP_PROJECT_ID" \
    --threshold-rule percent=0.5 --threshold-rule percent=1.0
fi

say "Image registry, keeping only the latest image"
exists artifacts repositories describe verity-rag --location "$REGION" ||
  gc artifacts repositories create verity-rag --location "$REGION" --repository-format docker
gc artifacts repositories set-cleanup-policies verity-rag --location "$REGION" \
  --policy "$here/cleanup-policy.json" --no-dry-run

say "Service accounts: one runs the API, one deploys it"
exists iam service-accounts describe "$api_account" ||
  gc iam service-accounts create verity-rag-api --display-name "Verity RAG API"
exists iam service-accounts describe "$deploy_account" ||
  gc iam service-accounts create verity-rag-deploy --display-name "Verity RAG deploys"

say "Secrets, readable by the API only"
for secret in "${SECRETS[@]}"; do
  exists secrets describe "$secret" ||
    gc secrets create "$secret" --replication-policy automatic
  gc secrets add-iam-policy-binding "$secret" --member "serviceAccount:$api_account" \
    --role roles/secretmanager.secretAccessor >/dev/null
  if [ -z "$(gc secrets versions list "$secret" --filter state=enabled --format 'value(name)')" ]; then
    read -rsp "Value for $secret (not shown): " value && echo
    printf '%s' "$value" | gc secrets versions add "$secret" --data-file=-
    unset value
  fi
done

say "What the deploy account may do"
gc projects add-iam-policy-binding "$GCP_PROJECT_ID" --condition None \
  --member "serviceAccount:$deploy_account" --role roles/run.developer >/dev/null
gc artifacts repositories add-iam-policy-binding verity-rag --location "$REGION" \
  --member "serviceAccount:$deploy_account" --role roles/artifactregistry.writer >/dev/null
gc iam service-accounts add-iam-policy-binding "$api_account" \
  --member "serviceAccount:$deploy_account" --role roles/iam.serviceAccountUser >/dev/null

say "GitHub Actions signs in without a key, from main in $GITHUB_REPOSITORY only"
exists iam workload-identity-pools describe github --location global ||
  gc iam workload-identity-pools create github --location global
exists iam workload-identity-pools providers describe verity-rag \
  --workload-identity-pool github --location global ||
  gc iam workload-identity-pools providers create-oidc verity-rag \
    --workload-identity-pool github --location global \
    --issuer-uri https://token.actions.githubusercontent.com \
    --attribute-mapping 'google.subject=assertion.sub,attribute.repository=assertion.repository' \
    --attribute-condition "assertion.repository == '$GITHUB_REPOSITORY' && assertion.ref == 'refs/heads/main'"
pool="$(gc iam workload-identity-pools describe github --location global --format 'value(name)')"
gc iam service-accounts add-iam-policy-binding "$deploy_account" \
  --member "principalSet://iam.googleapis.com/$pool/attribute.repository/$GITHUB_REPOSITORY" \
  --role roles/iam.workloadIdentityUser >/dev/null

say "No request logs: they hold callers' IP addresses (docs/privacy.md)"
exclusions="$(gc logging sinks describe _Default --format 'value(exclusions[].name)')"
[[ "$exclusions" == *cloud-run-requests* ]] ||
  gc logging sinks update _Default --add-exclusion \
    'name=cloud-run-requests,filter=resource.type="cloud_run_revision" AND log_id("run.googleapis.com/requests")'

cat <<DONE

Done. Set these GitHub Actions variables, then run the deploy workflow:

  gh variable set GCP_PROJECT_ID --body "$GCP_PROJECT_ID"
  gh variable set GCP_REGION --body "$REGION"
  gh variable set GCP_IDENTITY_PROVIDER --body "$pool/providers/verity-rag"
  gh variable set SUPABASE_URL --body "https://[project ref].supabase.co"
  gh variable set WEB_ORIGIN --body "https://[web app address]"
DONE
