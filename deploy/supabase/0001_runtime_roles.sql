-- Run with psql as the nominated migration owner, only in the new dedicated project.
-- Role passwords must be configured interactively with psql \password, outside this file.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'studypilot_app') THEN
        CREATE ROLE studypilot_app LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'studypilot_worker') THEN
        CREATE ROLE studypilot_worker LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
    END IF;
END $$;
GRANT USAGE ON SCHEMA public, extensions TO studypilot_app, studypilot_worker;
ALTER ROLE studypilot_app SET search_path TO public, extensions;
ALTER ROLE studypilot_worker SET search_path TO public, extensions;
