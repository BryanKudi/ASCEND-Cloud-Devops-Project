CREATE TYPE job_status AS ENUM ('pending', 'processing', 'retrying', 'done', 'failed');

CREATE TABLE IF NOT EXISTS jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    status job_status DEFAULT 'pending',
    input_key TEXT,
    output_key TEXT,
    job_type TEXT,
    created_at TIMESTAMP DEFAULT NOW(),
    retry_count INT DEFAULT 0,
    attempt_count INT NOT NULL DEFAULT 0,
    retry_at TIMESTAMPTZ,
    error_message TEXT,
    progress INT DEFAULT 0,
    user_id UUID
);

CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username TEXT UNIQUE NOT NULL,
    hashed_password TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT NOW()
);