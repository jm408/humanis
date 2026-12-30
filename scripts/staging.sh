#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
project="${STAGE_PROJECT:?Supply an isolated Google Cloud project}"
region=europe-west1
service=humanis-staging
[[ "$project" =~ ^[a-z][a-z0-9-]+$ && "$project" != humanis-511115 ]] || exit 2
scope=(--project "$project" --region "$region")
if [[ ${1:-} == rollback ]]; then
  [[ ${2:-} =~ ^humanis-staging-[a-z0-9-]+$ ]] || exit 2
  gcloud run services update-traffic "$service" "${scope[@]}" --to-revisions="$2=100"
  exit
fi
[[ ${1:-} == deploy && -z "$(git status --porcelain)" ]] || exit 2
[[ ${STAGE_SUPABASE_REF:?} =~ ^[a-z0-9]{20}$ && "$STAGE_SUPABASE_REF" != pcgxeefgmiwjmsrwpmmd ]] || exit 2
commit=$(git rev-parse HEAD)
image="$region-docker.pkg.dev/$project/cloud-run-source-deploy/$service:$commit"
number=$(gcloud projects describe "$project" --format='value(projectNumber)')
[[ "$number" =~ ^[0-9]+$ && "$number" != 621197441599 ]] || exit 2
url="https://$service-$number.$region.run.app"
gcloud tasks queues describe "$service" --location "$region" --project "$project" >/dev/null
# Upload only files in the exact commit, excluding untracked files and credentials.
directory=$(mktemp -d)
git archive "$commit" | tar -x -C "$directory"
gcloud builds submit "$directory" "${scope[@]}" --config cloudbuild.yaml \
  --substitutions="_COMMIT=$commit,_IMAGE=$image"
gcloud run deploy "$service" "${scope[@]}" --image "$image" \
  --service-account="humanis-runtime@$project.iam.gserviceaccount.com" \
  --no-allow-unauthenticated --port 8080 --timeout 300 --memory 1Gi --concurrency 4 --max-instances 2 \
  --set-secrets="GEMINI_API_KEY=stage-gemini:latest,SUPABASE_SECRET_KEY=stage-server:latest,SUPABASE_PUBLISHABLE_KEY=stage-public:latest,AUTH_ALLOWED_EMAILS=stage-testers:latest" \
  --set-env-vars="SUPABASE_URL=https://$STAGE_SUPABASE_REF.supabase.co,APP_URL=$url,TASKS_PROJECT=$project,TASKS_LOCATION=$region,TASKS_QUEUE=$service,TASKS_SERVICE_ACCOUNT=humanis-tasks@$project.iam.gserviceaccount.com"
gcloud run services update-traffic "$service" "${scope[@]}" --to-latest
gcloud run services describe "$service" "${scope[@]}" --format='value(status.url,status.latestReadyRevisionName)'
