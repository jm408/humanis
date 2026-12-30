#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
project="${STAGE_PROJECT:?Supply an isolated Google Cloud project}"
region=europe-west1
service=humanis-staging
[[ "$project" =~ ^humanis-stg-[a-z0-9]{6,16}$ && "$project" != humanis-511115 ]] || exit 2
scope=(--project "$project" --region "$region")
[[ ${1:-} == deploy || ${1:-} == rollback ]] || exit 2
if [[ $1 == deploy ]]; then
  [[ ${STAGE_SUPABASE_REF:?} =~ ^[a-z]{20}$ && "$STAGE_SUPABASE_REF" != pcgxeefgmiwjmsrwpmmd ]] || exit 2
fi
number=$(gcloud projects describe "$project" --format='value(projectNumber)')
[[ "$number" =~ ^[0-9]+$ && "$number" != 621197441599 ]] || exit 2
[[ $(gcloud projects describe "$project" --format='value(labels.humanis)') == staging ]] || exit 2
if [[ ${1:-} == rollback ]]; then
  [[ ${2:-} =~ ^humanis-staging-[a-z0-9-]+$ ]] || exit 2
  gcloud run services update-traffic "$service" "${scope[@]}" --to-revisions="$2=100"
  exit
fi
[[ ${1:-} == deploy && -z "$(git status --porcelain)" ]] || exit 2
[[ $(gcloud projects describe "$project" --format='value(labels.supabase)') == "$STAGE_SUPABASE_REF" ]] || exit 2
commit=$(git rev-parse HEAD)
image="$region-docker.pkg.dev/$project/cloud-run-source-deploy/$service:$commit"
url="https://$service-$number.$region.run.app"
gcloud tasks queues describe "$service" --location "$region" --project "$project" >/dev/null
# Upload only files in the exact commit, excluding untracked files and credentials.
directory=$(mktemp -d)
git archive "$commit" | tar -x -C "$directory"
gcloud builds submit "$directory" "${scope[@]}" --config cloudbuild.yaml \
  --substitutions="_COMMIT=$commit,_IMAGE=$image"
bindings=""
for pair in GEMINI_API_KEY:stage-gemini SUPABASE_SECRET_KEY:stage-server SUPABASE_PUBLISHABLE_KEY:stage-public AUTH_ALLOWED_EMAILS:stage-testers; do
  secret=${pair#*:}
  version=$(gcloud secrets versions list "$secret" --project "$project" --filter='state=ENABLED' --sort-by='~createTime' --limit=1 --format='value(name.basename())')
  [[ $version =~ ^[0-9]+$ ]] || exit 2
  bindings+="${pair%:*}=$secret:$version,"
done
gcloud run deploy "$service" "${scope[@]}" --image "$image" \
  --service-account="humanis-runtime@$project.iam.gserviceaccount.com" \
  --invoker-iam-check --no-allow-unauthenticated --port 8080 --timeout 300 --memory 1Gi --concurrency 4 --max-instances 2 \
  --set-secrets="${bindings%,}" \
  --set-env-vars="SUPABASE_URL=https://$STAGE_SUPABASE_REF.supabase.co,APP_URL=$url,TASKS_PROJECT=$project,TASKS_LOCATION=$region,TASKS_QUEUE=$service,TASKS_SERVICE_ACCOUNT=humanis-tasks@$project.iam.gserviceaccount.com"
gcloud run services update-traffic "$service" "${scope[@]}" --to-latest
gcloud run services describe "$service" "${scope[@]}" --format='value(status.url,status.latestReadyRevisionName)'
