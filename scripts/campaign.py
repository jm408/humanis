"""One to eight synthetic cases. Inject only the staging model credential."""
import os
import subprocess
import sys
from provision import cloud, project_id, require, PROD_NUMBER, ROOT

if __name__ == "__main__":
    project = project_id(sys.argv[1])
    limit = int(sys.argv[2])
    require(1 <= limit <= 8, "Limite 1 à 8")
    offset = int(sys.argv[3]) if len(sys.argv)>3 else 0
    require(0 <= offset <= 12-limit, "Sélection hors corpus")
    number = cloud("projects","describe",project,"--format=value(projectNumber)")
    require(number.isdigit() and number != PROD_NUMBER and
            cloud("projects","describe",project,"--format=value(labels.humanis)") == "staging", "Isolation")
    env = {k: os.environ[k] for k in ("PATH","HOME","PLAYWRIGHT_BROWSERS_PATH","TMPDIR") if k in os.environ}
    env["HUMANIS_QA_OFFSET"] = str(offset)
    env["HUMANIS_QA_LIMIT"] = str(limit)
    env["GEMINI_API_KEY"] = cloud("secrets","versions","access","latest","--secret=stage-gemini","--project="+project)
    sys.exit(subprocess.run(["node","--import","tsx","scripts/qualify.ts","--live"],cwd=ROOT,env=env).returncode)
