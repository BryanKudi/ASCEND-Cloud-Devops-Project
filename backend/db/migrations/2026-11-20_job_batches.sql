-- Group operations from one recipe run without changing worker messages.
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS batch_id UUID;
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS batch_name TEXT;
CREATE INDEX IF NOT EXISTS jobs_user_batch_idx ON jobs(user_id, batch_id);
NOTIFY pgrst, 'reload schema';
