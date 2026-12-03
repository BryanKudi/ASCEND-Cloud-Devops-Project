# Preferred deployment

Follow `../RUNBOOK.md` to sign into the intended AWS account and select the
right Terraform workspace, then run from the repository root:

```bash
python3 infra/init.py
```

Before running it, create a Supabase secret API key (`sb_secret_...`) in
Dashboard > Settings > API Keys. The script asks for `SUPABASE_URL` and
`SUPABASE_SECRET_KEY`, stores them in SSM for the EC2 worker, and updates
`backend/.env`. `SECRET_KEY` is a separate random signing secret for this
application's own login tokens.

Other commands:

```bash
python3 infra/init.py env                   # refresh backend/.env from Terraform outputs
python3 infra/init.py destroy               # destroy the selected workspace's resources
python3 infra/init.py destroy --keep-bucket # preserve the S3 bucket and its contents
```
