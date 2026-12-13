-- Run with psql -f against a freshly seeded, disposable test database.
-- Use a temporary copy of the assignment table to simulate a user's deletion.
\set ON_ERROR_STOP on
CREATE TEMP TABLE rescate_rescatista (LIKE public.rescate_rescatista INCLUDING ALL);
INSERT INTO rescate_rescatista SELECT * FROM public.rescate_rescatista;
DO $$
BEGIN
    DELETE FROM rescate_rescatista WHERE id_rescate = 1 AND id_persona = 1;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Expected the initial demo assignment';
    END IF;
END $$;

\ir ../semilla.sql
DO $$
BEGIN
    IF EXISTS (SELECT FROM rescate_rescatista WHERE id_rescate = 1 AND id_persona = 1) THEN
        RAISE EXCEPTION 'Running the seed again restored a deleted assignment';
    END IF;
END $$;
