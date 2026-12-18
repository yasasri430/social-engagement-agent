"""Deploy this app to a Hugging Face Space (Docker SDK).

Prereqs:  `hf auth login` (write token)  and a filled-in .env
Usage:    python deploy_hf.py [space-name]        (default: kaapi-agent)

- Creates the Space (public, Docker) if needed.
- Copies HINDSIGHT_API_KEY / GROQ_API_KEY / ... from .env into the Space's
  *secrets* (encrypted, never printed) and sets ALLOW_SEED=false.
- Uploads only the files the Docker build needs (no .env, venv, node_modules).
"""
from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

from dotenv import dotenv_values
from huggingface_hub import HfApi

ROOT = Path(__file__).resolve().parent
SECRET_KEYS = ["HINDSIGHT_API_KEY", "GROQ_API_KEY"]
VARIABLE_KEYS = ["HINDSIGHT_BASE_URL", "HINDSIGHT_BANK_ID", "GROQ_MODEL", "GROQ_FALLBACK_MODEL"]
IGNORE = shutil.ignore_patterns(".env", ".venv", "node_modules", "dist", "__pycache__",
                                "local_memory.json", "state.json", "*.pyc")

SPACE_HEADER = """---
title: Kaapi Kulture Community Agent
emoji: ☕
colorFrom: yellow
colorTo: purple
sdk: docker
app_port: 7860
pinned: false
short_description: Social media engagement agent that learns with Hindsight
---

"""


def main() -> None:
    name = sys.argv[1] if len(sys.argv) > 1 else "kaapi-agent"
    env = dotenv_values(ROOT / ".env")
    missing = [k for k in SECRET_KEYS if not env.get(k) or env[k].startswith("your-")]
    if missing:
        sys.exit(f"Fill these in .env first: {', '.join(missing)}")

    api = HfApi()
    user = api.whoami()["name"]  # fails clearly if not logged in
    repo_id = f"{user}/{name}"
    api.create_repo(repo_id, repo_type="space", space_sdk="docker", exist_ok=True)
    print(f"Space ready: {repo_id}")

    for k in SECRET_KEYS:
        api.add_space_secret(repo_id, k, env[k])
    for k in VARIABLE_KEYS:
        if env.get(k):
            api.add_space_variable(repo_id, k, env[k])
    api.add_space_variable(repo_id, "ALLOW_SEED", "false")
    print("Secrets and variables set (values not shown).")

    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        shutil.copy(ROOT / "Dockerfile", stage)
        shutil.copy(ROOT / ".dockerignore", stage)
        shutil.copytree(ROOT / "backend", stage / "backend", ignore=IGNORE)
        shutil.copytree(ROOT / "frontend", stage / "frontend", ignore=IGNORE)
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        (stage / "README.md").write_text(SPACE_HEADER + readme, encoding="utf-8")
        api.upload_folder(repo_id=repo_id, repo_type="space", folder_path=stage,
                          commit_message="Deploy Kaapi Kulture agent")

    sub = repo_id.replace("/", "-").replace("_", "-").replace(".", "-").lower()
    print(f"\nUploaded. Build logs: https://huggingface.co/spaces/{repo_id}")
    print(f"Public app link:       https://{sub}.hf.space")


if __name__ == "__main__":
    main()
