from unittest import TestCase
from unittest.mock import patch, Mock
import os
import subprocess
from scripts import provision as kit

PROJECT = "humanis-stg-example"
REF = "abcdefghijklmnopqrst"


class Staging(TestCase):
    def test_refuse_production_before_gcloud(self):
        for command in ["deploy", "rollback"]:
            for project, ref in [("humanis-511115",REF),("other-project",REF),(kit.PROD_NUMBER, REF)]:
                result = subprocess.run(["bash","scripts/staging.sh",command,"humanis-staging-test"],
                    env=dict(os.environ, STAGE_PROJECT=project, STAGE_SUPABASE_REF=ref))
                self.assertEqual(result.returncode,2)
        with self.assertRaises(ValueError):
            kit.reference(kit.PROD_REF)
        with patch.object(kit,"cloud") as g:
            with self.assertRaises(ValueError):
                kit.configure_cloud("humanis-511115",False)
            g.assert_not_called()

    def test_no_secret_in_arguments(self):
        with patch.object(kit.subprocess,"run",return_value=Mock(returncode=0,stdout="")) as run:
            kit.cloud("secrets","versions","add","stage-testers","--data-file=-",data="fixture-secret")
            self.assertNotIn("fixture-secret",str(run.call_args.args))
            self.assertEqual(run.call_args.kwargs["input"],"fixture-secret")

    def test_no_mutation_on_binding_mismatch(self):
        with patch.object(kit,"private_input",return_value="test"),patch("builtins.input",return_value="org"), \
             patch.object(kit,"cloud",return_value=REF),patch.object(kit,"request",return_value=[]) as api:
            with self.assertRaises(ValueError):
                kit.database(PROJECT,"https://stage",Mock())
            self.assertEqual(api.call_count,1)
            self.assertEqual(len(api.call_args.args),2)

    def test_fresh_database(self):
        project=dict(name=PROJECT,organization_slug="org",id=REF,region="eu-west-2",status="ACTIVE_HEALTHY")
        api = Mock(side_effect=[[],project,project,[],{},{"disable_signup":True},[],[],[{"ok":True}],
          [{"type":"publishable","api_key":"sb_publishable_fake"},{"type":"secret","api_key":"sb_secret_fake"}],
          {"users":[]},{},{},[]])
        store=Mock()
        with patch.object(kit,"private_input",side_effect=["test","a@example.org;b@example.org"]), \
             patch("builtins.input",return_value="org"),patch.object(kit,"cloud",return_value=""),patch.object(kit,"request",api):
            self.assertEqual(kit.database(PROJECT,"https://stage",store),REF)
        self.assertEqual(store.call_args_list[0].args[2],False)
        self.assertTrue(api.call_args_list[4].args[2]["disable_signup"])
        self.assertIn("humanis_photos",api.call_args_list[6].args[2]["query"])
        self.assertIn("humanis_albums",api.call_args_list[7].args[2]["query"])
        self.assertNotIn(kit.PROD_REF,str(api.call_args_list))

    def test_cloud_isolation(self):
        def fake(*args,**kwargs):
            if args[:2]==("projects","describe"):
                return '{"projectId":"humanis-stg-example","projectNumber":"12345","labels":{"humanis":"staging"}}'
            if args[:2]==("builds","get-default-service-account"):
                return "12345@cloudbuild.gserviceaccount.com"
            if args[:3]==("services","api-keys","get-key-string"):
                return "fixture-secret"
            return ""
        with patch.object(kit,"cloud",side_effect=fake) as g:
            _,_,_,url=kit.configure_cloud(PROJECT,True)
            self.assertEqual(url,"https://humanis-staging-12345.europe-west1.run.app")
            calls=str([c.args for c in g.call_args_list])
            self.assertNotIn("fixture-secret",calls)
            self.assertIn("--api-target=service=generativelanguage.googleapis.com",calls)
            self.assertIn("--max-concurrent-dispatches=1",calls)
            self.assertNotIn("allUsers",calls)
