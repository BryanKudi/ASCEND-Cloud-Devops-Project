#Establish a connection to database. Import in files that need to interact with the database
#For example, in a file under backend folder, import with "from db.client import database"
import os
from dotenv import load_dotenv
from supabase import create_client
import pathlib

load_dotenv()

# Prefer Supabase's current server-only key names. Keep the legacy aliases as
# a migration path for existing local .env files and already-booted workers.
supabase_url = os.getenv("SUPABASE_URL") or os.getenv("DB_URL")
supabase_secret_key = os.getenv("SUPABASE_SECRET_KEY") or os.getenv("DB_SERVICE_KEY")

if not supabase_url or not supabase_secret_key:
    raise RuntimeError(
        "Set SUPABASE_URL and SUPABASE_SECRET_KEY in backend/.env."
    )

database = create_client(supabase_url, supabase_secret_key)
