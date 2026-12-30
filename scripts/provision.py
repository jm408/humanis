"""One-session private staging bootstrap. No credentials in arguments or state."""
import getpass
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time
import urllib.request
import urllib.error
import warnings

ROOT = Path(__file__).resolve().parents[1]
LOCAL_SDK = Path.home()/".local/opt/humanis/google-cloud-sdk/bin"
if (LOCAL_SDK/"gcloud").is_file():
    os.environ["PATH"] = str(LOCAL_SDK)+os.pathsep+os.environ.get("PATH","")
REGION = "europe-west1"
SERVICE = "humanis-staging"
PROD_REF = "pcgxeefgmiwjmsrwpmmd"
PROD_NUMBER = "621197441599"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def project_id(value):
    require(re.fullmatch(r"humanis-stg-[a-z0-9]{6,16}", value), "ID de préproduction invalide")
    return value


def reference(value):
    require(re.fullmatch("[a-z]{20}", value) and value != PROD_REF, "Référence Supabase refusée")
    return value


def private_input(label):
    require(sys.stdin.isatty(), "Terminal interactif requis")
    warnings.simplefilter("error", getpass.GetPassWarning)
    value = getpass.getpass(label + " (saisie masquée) ")
    require(value and not any(c.isspace() for c in value), "Valeur vide ou espaces")
    return value


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def request(url, token, body=None, method=None, headers=None):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url, data, {
        "Content-Type": "application/json",
        **({"Authorization": "Bearer " + token} if token else {}),
        **(headers or {})}, method=method)
    with urllib.request.build_opener(NoRedirect).open(req, timeout=90) as response:
        return json.loads(response.read() or b"null")


def cloud(*args, data=None):
    # Never print command output or exceptions containing credentials.
    result = subprocess.run(["gcloud", *args, "--quiet", "--verbosity=error"],
                            text=True, input=data, capture_output=True, timeout=600,
                            env=dict(os.environ, CLOUDSDK_CORE_LOG_HTTP="false", CLOUDSDK_CORE_DISABLE_FILE_LOGGING="true"))
    require(result.returncode == 0, "Échec gcloud " + " ".join(args[:2]) +
            " (vérifier droits, quotas et disponibilité des API)")
    return result.stdout.strip()


def configure_cloud(project, resume):
    project_id(project)
    if not resume:
        billing = input("Compte de facturation GCP autorisé ").strip()
        require(re.fullmatch(r"[A-Z0-9]{6}(-[A-Z0-9]{6}){2}", billing), "Compte invalide")
        cloud("projects", "create", project, "--labels=humanis=staging")
        print("Projet créé. Pour une reprise utiliser resume.", flush=True)
        cloud("billing", "projects", "link", project, "--billing-account="+billing)
    meta = json.loads(cloud("projects", "describe", project, "--format=json"))
    number = str(meta["projectNumber"])
    require(number.isdigit() and number != PROD_NUMBER and meta["projectId"] == project
            and meta.get("labels", {}).get("humanis") == "staging", "Isolation GCP non vérifiée")
    flag = "--project="+project

    def g(*args, **kwargs):
        return cloud(*args, flag, **kwargs)

    g("services", "enable", *[name+".googleapis.com" for name in
       "run cloudtasks secretmanager cloudbuild artifactregistry iam apikeys generativelanguage iamcredentials".split()])
    accounts = g("iam", "service-accounts", "list", "--format=value(email)").splitlines()
    runtime, worker, gemini = [f"humanis-{suffix}@{project}.iam.gserviceaccount.com"
                               for suffix in ("runtime", "tasks", "gemini")]
    for email in (runtime, worker, gemini):
        if email not in accounts:
            g("iam", "service-accounts", "create", email.split("@")[0])
    if not g("artifacts", "repositories", "list", "--location="+REGION,
             "--filter=name:cloud-run-source-deploy", "--format=value(name)"):
        g("artifacts", "repositories", "create", "cloud-run-source-deploy",
          "--repository-format=docker", "--location="+REGION)
    builder = g("builds", "get-default-service-account", "--region="+REGION).split("/")[-1]
    require(builder == number+"@cloudbuild.gserviceaccount.com" or
            builder == number+"-compute@developer.gserviceaccount.com", "Identité Cloud Build inattendue")
    g("projects", "add-iam-policy-binding", project, "--member=serviceAccount:"+builder,
      "--role=roles/cloudbuild.builds.builder", "--condition=None")
    location = "--location="+REGION
    if not g("tasks", "queues", "list", location, "--filter=name:"+SERVICE, "--format=value(name)"):
        g("tasks", "queues", "create", SERVICE, location)
    g("tasks", "queues", "update", SERVICE, location, "--max-concurrent-dispatches=1",
      "--max-dispatches-per-second=1", "--max-attempts=5", "--min-backoff=180s",
      "--max-backoff=600s", "--max-retry-duration=3600s")
    g("tasks", "queues", "add-iam-policy-binding", SERVICE, location,
      "--member=serviceAccount:"+runtime, "--role=roles/cloudtasks.enqueuer")
    g("iam", "service-accounts", "add-iam-policy-binding", worker,
      "--member=serviceAccount:"+runtime, "--role=roles/iam.serviceAccountUser")
    agent = f"service-{number}@gcp-sa-cloudtasks.iam.gserviceaccount.com"
    g("iam", "service-accounts", "add-iam-policy-binding", worker,
      "--member=serviceAccount:"+agent, "--role=roles/iam.serviceAccountTokenCreator")
    existing = g("secrets", "list", "--format=value(name.basename())").splitlines()

    def store(name, value, runtime_access=True):
        require(value, "Secret vide")
        if name not in existing:
            g("secrets", "create", name, "--replication-policy=automatic")
            existing.append(name)
        g("secrets", "versions", "add", name, "--data-file=-", data=value)
        if runtime_access:
            g("secrets", "add-iam-policy-binding", name, "--member=serviceAccount:"+runtime,
              "--role=roles/secretmanager.secretAccessor")

    if "stage-gemini" not in existing or not g("secrets", "versions", "list", "stage-gemini",
                                               "--filter=state=ENABLED", "--format=value(name)"):
        print("Création de la clé Gemini restreinte", flush=True)
        name = "humanis-qa-"+secrets.token_hex(4)
        g("services", "api-keys", "create", "--key-id="+name, "--display-name="+name,
          "--service-account="+gemini, "--api-target=service=generativelanguage.googleapis.com")
        key = g("services", "api-keys", "get-key-string", name, "--location=global",
                "--format=value(keyString)")
        store("stage-gemini", key)
    else:
        g("secrets", "add-iam-policy-binding", "stage-gemini", "--member=serviceAccount:"+runtime,
          "--role=roles/secretmanager.secretAccessor")
    return g, store, worker, f"https://{SERVICE}-{number}.{REGION}.run.app"


def database(project, url, store):
    org = input("Slug organisation Supabase autorisée ").strip()
    require(re.fullmatch("[a-z0-9-]+", org), "Organisation invalide")
    token = private_input("Jeton de gestion Supabase temporaire")
    api = "https://api.supabase.com/v1/projects"
    projects = request(api, token)
    bound = cloud("projects", "describe", project, "--format=value(labels.supabase)")
    matches = [p for p in projects if p["name"] == project and p["organization_slug"] == org]
    require(len(matches) <= 1, "Plusieurs projets homonymes")
    require(not bound or (matches and matches[0]["id"] == bound), "Liaison Supabase incohérente")
    if not matches:
        password = secrets.token_urlsafe(36)
        store("stage-db-admin", password, False)
        created = request(api, token, {"name": project, "organization_slug": org,
                          "db_pass": password, "region": "eu-west-2",
                          "auth_site_url": "http://127.0.0.1:8080"})
        ref = reference(created["id"])
    else:
        ref = reference(matches[0]["id"])
        require(input("Reprise, confirmer la référence de test "+ref+" ") == ref, "Reprise refusée")
    if not bound:
        cloud("projects", "update", project, "--update-labels=supabase="+ref)
    print("Supabase", ref, flush=True)
    base = api+"/"+ref
    for _ in range(60):
        p = request(base, token)
        require(p["name"] == project and p["organization_slug"] == org and p["id"] == ref
                and p["region"] == "eu-west-2", "Isolation Supabase non vérifiée")
        if p["status"] == "ACTIVE_HEALTHY":
            break
        time.sleep(10)
    else:
        raise ValueError("Projet en démarrage, reprendre avec resume")

    def sql(query):
        return request(base+"/database/query", token, {"query": query})

    tables = sql("select tablename from pg_tables where schemaname='public'")
    require(all(t["tablename"].startswith("humanis_") for t in tables), "Tables étrangères détectées")
    request(base+"/config/auth", token, {"disable_signup": True, "site_url": "http://127.0.0.1:8080",
            "uri_allow_list": "http://127.0.0.1:8080/,"+url+"/"}, "PATCH")
    require(request(base+"/config/auth", token)["disable_signup"], "Inscription ouverte")
    for marker, filename in [("humanis_photos", "202610110001_gallery.sql"),
                             ("humanis_albums", "202612300001_albums.sql")]:
        if not any(t["tablename"] == marker for t in tables):
            sql((ROOT/"supabase/migrations"/filename).read_text())
    check = sql("""select (select count(*) from pg_class where relnamespace='public'::regnamespace
      and relname in ('humanis_photos','humanis_jobs','humanis_albums','humanis_usage','humanis_erasing')
      and relrowsecurity)=5 and exists(select from storage.buckets where id='humanis-private' and not public)
      and not has_function_privilege('anon','public.humanis_shared(text)','EXECUTE') as ok""")
    require(check == [{"ok": True}], "RLS, bucket ou RPC non conforme")
    keys = request(base+"/api-keys?reveal=true", token)
    for kind, name in [("publishable", "stage-public"), ("secret", "stage-server")]:
        key = next((k["api_key"] for k in keys if k["type"] == kind and k.get("api_key")), None)
        if not key:
            key = request(base+"/api-keys", token, {"type": kind, "name": "humanis_"+kind})["api_key"]
        require(key.startswith("sb_"+kind+"_"), "Type de clé invalide")
        store(name, key)
        if kind == "secret":
            server = key
    users = request("https://"+ref+".supabase.co/auth/v1/admin/users", server,
                    headers={"apikey": server})["users"]
    testers = private_input("Deux adresses de recette séparées par ;").lower().split(";")
    require(len(set(testers)) == len(testers) == 2 and
            all(re.fullmatch(r"[\w.+-]+@[\w.-]+\.[a-z]+", t) for t in testers), "Deux comptes distincts requis")
    for email in testers:
        if not any(u.get("email") == email for u in users):
            request("https://"+ref+".supabase.co/auth/v1/admin/users", server,
                    {"email": email, "email_confirm": True}, headers={"apikey": server})
    sql((ROOT/"scripts/check-isolation.sql").read_text())
    store("stage-testers", ";".join(testers))
    return ref


def main():
    os.chdir(ROOT)
    require(len(sys.argv) == 3 and sys.argv[1] in ("plan", "apply", "resume"),
            "python3 scripts/provision.py plan|apply|resume humanis-stg-xxxxxx")
    project = project_id(sys.argv[2])
    print("Cible", project, "· Europe · Cloud Run privé · Supabase distinct · Gemini dédié")
    if sys.argv[1] == "plan":
        print("Simulation locale, aucune requête. Voir docs/OPERATEUR.md pour les coûts.")
        return
    require(not subprocess.check_output(["git", "status", "--porcelain"]), "Checkout non propre")
    require(input("Après validation des coûts GCP, Gemini et Supabase, saisir "+project+" ") == project,
            "Aucune création autorisée")
    g, store, worker, url = configure_cloud(project, sys.argv[1] == "resume")
    ref = database(project, url, store)
    env = dict(os.environ, STAGE_PROJECT=project, STAGE_SUPABASE_REF=ref)
    subprocess.run(["bash", "scripts/staging.sh", "deploy"], check=True, env=env)
    g("run", "services", "add-iam-policy-binding", SERVICE, "--region="+REGION,
      "--member=serviceAccount:"+worker, "--role=roles/run.invoker")
    print("Préproduction", url, "· Supabase", ref)
    policy = json.loads(g("run", "services", "get-iam-policy", SERVICE, "--region="+REGION, "--format=json"))
    require(all(member not in ("allUsers", "allAuthenticatedUsers") for b in policy.get("bindings", [])
                for member in b["members"]), "IAM trop large")
    try:
        request(url+"/api/health", None)
    except urllib.error.HTTPError as error:
        require(error.code in (401, 403), "Statut anonyme inattendu")
    else:
        raise ValueError("Échec isolation, endpoint accessible sans IAM")
    version = request(url+"/api/version", cloud("auth", "print-identity-token"))
    require(version["commit"] == subprocess.check_output(["git","rev-parse","HEAD"],text=True)[:7],
            "La révision servie ne correspond pas au checkout")
    print("Contrôles IAM et version réussis", version["commit"])


if __name__ == "__main__":
    try:
        main()
    except urllib.error.HTTPError as error:
        sys.exit(f"Échec HTTP {error.code}, réponse masquée. Vérifier la dernière étape.")
    except ValueError as error:
        sys.exit(str(error) if type(error) is ValueError else "Réponse JSON invalide")
    except Exception as error:
        sys.exit("Arrêt sécurisé "+type(error).__name__+" · voir le guide de reprise")
