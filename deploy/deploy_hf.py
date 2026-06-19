"""Deploy the FastAPI one-pager web app to a Hugging Face Space (Docker SDK).

Reads HF_TOKEN, SUPABASE_DB_URL, LLM_MODEL from the environment / .env.
Recreates the Space as a Docker SDK app (so it can run FastAPI/uvicorn),
uploads the code, and sets the Space secrets.

Usage:  python -m deploy.deploy_hf [space_name] [--public] [--no-recreate]
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from huggingface_hub import HfApi
from huggingface_hub.utils import RepositoryNotFoundError

ROOT = Path(__file__).resolve().parent.parent


def main():
    load_dotenv(dotenv_path=ROOT / ".env")
    token = os.environ.get("HF_TOKEN") or os.environ.get("HUGGINGFACE_API_KEY")
    if not token:
        sys.exit("HF_TOKEN not set.")
    db_url = os.environ.get("SUPABASE_DB_URL")
    if not db_url:
        sys.exit("SUPABASE_DB_URL not set.")
    model = os.environ.get("LLM_MODEL", "meta-llama/Llama-3.3-70B-Instruct")

    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    space_name = args[0] if args else "hoa-simplified"
    private = "--public" not in sys.argv
    recreate = "--no-recreate" not in sys.argv

    api = HfApi(token=token)
    user = api.whoami()["name"]
    repo_id = f"{user}/{space_name}"
    print(f"Deploying FastAPI/Docker Space: {repo_id} (private={private})")

    # SDK change (gradio -> docker) is cleanest via recreate.
    if recreate:
        try:
            api.delete_repo(repo_id=repo_id, repo_type="space")
            print("  deleted existing Space")
        except RepositoryNotFoundError:
            pass
    api.create_repo(repo_id=repo_id, repo_type="space", space_sdk="docker",
                    private=private, exist_ok=True)

    uploads = {
        "Dockerfile": ROOT / "Dockerfile",
        "README.md": ROOT / "deploy" / "space_README.md",
        "web/__init__.py": ROOT / "web" / "__init__.py",
        "web/main.py": ROOT / "web" / "main.py",
        "web/templates/index.html": ROOT / "web" / "templates" / "index.html",
        "web/templates/onepager.html": ROOT / "web" / "templates" / "onepager.html",
        "generator/__init__.py": ROOT / "generator" / "__init__.py",
        "generator/query.py": ROOT / "generator" / "query.py",
        "generator/llm.py": ROOT / "generator" / "llm.py",
        "generator/generate.py": ROOT / "generator" / "generate.py",
        "generator/template.html": ROOT / "generator" / "template.html",
    }
    for path_in_repo, local in uploads.items():
        api.upload_file(path_or_fileobj=str(local), path_in_repo=path_in_repo,
                        repo_id=repo_id, repo_type="space")
        print(f"  uploaded {path_in_repo}")

    api.add_space_secret(repo_id=repo_id, key="SUPABASE_DB_URL", value=db_url)
    api.add_space_secret(repo_id=repo_id, key="HF_TOKEN", value=token)
    api.add_space_secret(repo_id=repo_id, key="LLM_MODEL", value=model)
    print("  secrets set: SUPABASE_DB_URL, HF_TOKEN, LLM_MODEL")

    print(f"\nDone. Space page: https://huggingface.co/spaces/{repo_id}")
    print(f"App URL (once built): https://{user.lower()}-{space_name}.hf.space")


if __name__ == "__main__":
    main()
