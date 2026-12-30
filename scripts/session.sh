#!/usr/bin/env bash
# Start from a clean checkout. Only a Google login and interactive inputs are needed.
set -euo pipefail
set +x
cd "$(dirname "$0")/.."
if [[ -x "$HOME/.local/opt/humanis/google-cloud-sdk/bin/gcloud" ]]; then
  export PATH="$HOME/.local/opt/humanis/google-cloud-sdk/bin:$PATH"
fi
export CLOUDSDK_CORE_LOG_HTTP=false CLOUDSDK_CORE_DISABLE_FILE_LOGGING=true
mode=${1:-plan}
case "$mode" in
  plan|apply) project=${2:-humanis-stg-$(python3 -c 'import secrets; print(secrets.token_hex(5))')} ;;
  resume) project=${2:?Identifiant du projet de test requis} ;;
  *) echo "Usage: bash scripts/session.sh plan|apply|resume [ID]" >&2; exit 2 ;;
esac
python3 scripts/provision.py plan "$project"
if [[ "$mode" == plan ]]; then exit 0; fi
for program in git tar gcloud; do
  command -v "$program" >/dev/null || { echo "Outil absent · $program" >&2; exit 2; }
done
[[ -z $(git status --porcelain) ]] || { echo 'Modifications locales en attente.' >&2; exit 2; }
python3 -m unittest discover -b -s tests -p 'test_*.py'
if [[ -z $(gcloud auth list --filter=status:ACTIVE --format='value(account)') ]]; then
  gcloud auth login
fi
gcloud auth list --filter=status:ACTIVE
gcloud billing accounts list
printf 'Conserver cet identifiant pour une reprise éventuelle · %s\n' "$project"
exec python3 scripts/provision.py "$mode" "$project"
