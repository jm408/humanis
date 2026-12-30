"""Exercise the actual deployment shell without any external resources."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from unittest import TestCase

from scripts import provision as kit


class PrivateDeployment(TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        repo = self.root / "repo"
        (repo / "scripts").mkdir(parents=True)
        self.script = repo / "scripts/staging.sh"
        shutil.copyfile(kit.ROOT / "scripts/staging.sh", self.script)
        for args in [["init","-q"],["add","scripts"],["-c","user.name=Test","-c","user.email=test@example.org",
                     "commit","-qm","fixture"]]:
            subprocess.run(["git",*args],cwd=repo,check=True)
        self.log = self.root / "calls"
        self.env = dict(os.environ, PATH=str(self.root)+os.pathsep+os.environ["PATH"],
                        TMPDIR=str(self.root), RECORD=str(self.log), STAGE_PROJECT="humanis-stg-example",
                        STAGE_SUPABASE_REF="abcdefghijklmnopqrst")
        stub = self.root / "gcloud"
        stub.write_text("""#!/bin/bash
echo "$*" >> "$RECORD"
case "$*" in
  *projectNumber*) echo "${NUMBER:-12345}" ;;
  *labels.humanis*) echo staging ;;
  *labels.supabase*) echo "${BOUND:-abcdefghijklmnopqrst}" ;;
  'secrets versions list'*) echo "${VERSION:-7}" ;;
  'builds submit'*) test -f "$3/scripts/staging.sh" ;;
  'tasks queues describe'*|'run deploy'*|'run services update-traffic'*|'run services describe'*) exit 0 ;;
  *) exit 88 ;;
esac
""")
        stub.chmod(0o700)

    def invoke(self, *args, **changes):
        return subprocess.run(["bash",str(self.script),*args],env={**self.env,**changes},
                              text=True,capture_output=True).returncode

    def test_build_deploy_and_rollback(self):
        self.assertEqual(self.invoke("deploy"),0)
        self.assertEqual(self.invoke("rollback","humanis-staging-00001-abc"),0)
        calls = self.log.read_text()
        self.assertIn("--invoker-iam-check --no-allow-unauthenticated",calls)
        self.assertIn("SUPABASE_SECRET_KEY=stage-server:7",calls)
        self.assertNotIn(":latest",calls)
        self.assertIn("--to-revisions=humanis-staging-00001-abc=100",calls)
        self.assertNotIn(kit.PROD_REF,calls)
        self.assertNotIn(kit.PROD_NUMBER,calls)

    def test_wrong_binding_never_builds(self):
        self.assertEqual(self.invoke("deploy",BOUND="aaaaaaaaaaaaaaaaaaaa"),2)
        self.assertNotIn("builds submit",self.log.read_text())

    def test_production_reference_before_any_call(self):
        self.assertEqual(self.invoke("deploy",STAGE_SUPABASE_REF=kit.PROD_REF),2)
        self.assertFalse(self.log.exists())

    def test_production_number_blocks_rollback(self):
        self.assertEqual(self.invoke("rollback","humanis-staging-old",NUMBER=kit.PROD_NUMBER),2)
        self.assertNotIn("update-traffic",self.log.read_text())

    def test_invalid_version_never_deploys(self):
        self.assertEqual(self.invoke("deploy",VERSION="latest"),2)
        self.assertNotIn("run deploy",self.log.read_text())

    def test_operator_session_to_private_version(self):
        from unittest.mock import patch
        from urllib.error import HTTPError

        repo = self.script.parents[1]
        shutil.copytree(kit.ROOT/"supabase", repo/"supabase")
        shutil.copyfile(kit.ROOT/"scripts/check-isolation.sql",repo/"scripts/check-isolation.sql")
        subprocess.run(["git","add","."],cwd=repo,check=True)
        subprocess.run(["git","-c","user.name=Test","-c","user.email=test@example.org",
                        "commit","-qm","fixture schema"],cwd=repo,check=True)
        sha = subprocess.check_output(["git","rev-parse","HEAD"],cwd=repo,text=True)[:7]
        project = self.env["STAGE_PROJECT"]
        ref = self.env["STAGE_SUPABASE_REF"]
        metadata = dict(name=project,organization_slug="org",id=ref,
                        region="eu-west-2",status="ACTIVE_HEALTHY")
        calls = [[],metadata,metadata,[],{},{"disable_signup":True},[],[],[{"ok":True}],
                 [{"type":"publishable","api_key":"sb_publishable_fake"},
                  {"type":"secret","api_key":"sb_secret_fake"}],
                 {"users":[]},{},{},[],HTTPError("https://test",403,"private",{},None),
                 {"commit":sha}]

        def cloud(*args, **kwargs):
            if args[:2]==("projects","describe") and "--format=json" in args:
                return kit.json.dumps(dict(projectId=project,projectNumber="12345",labels={"humanis":"staging"}))
            if args[:2]==("builds","get-default-service-account"):
                return "12345@cloudbuild.gserviceaccount.com"
            if args[:3]==("services","api-keys","get-key-string"):
                return "fake-key"
            if args[:3]==("run","services","get-iam-policy"):
                return '{"bindings":[]}'
            return ""

        self.addCleanup(os.chdir,Path.cwd())
        with patch.object(kit,"ROOT",repo), patch.dict(os.environ,self.env), \
             patch.object(kit,"cloud",side_effect=cloud), patch.object(kit,"request",side_effect=calls) as api, \
             patch.object(kit.sys,"argv",["provision.py","apply",project]), \
             patch("builtins.input",side_effect=[project,"AAAAAA-BBBBBB-CCCCCC","org"]), \
             patch.object(kit,"private_input",side_effect=["fake","a@example.org;b@example.org"]):
            kit.main()
        self.assertEqual(api.call_count,len(calls))
        self.assertIn("CROSS_ACCOUNT_READ",api.call_args_list[-3].args[2]["query"])
        self.assertIn("run deploy humanis-staging",self.log.read_text())
