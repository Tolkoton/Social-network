-- Журнал подій: рядки лише дописують (log/append.py); UPDATE, DELETE і TRUNCATE відкидає trigger.
CREATE TABLE event (
    seq bigint PRIMARY KEY,
    at timestamptz NOT NULL,
    type text NOT NULL,
    showcase text,
    refs text[] NOT NULL,
    codes text[] NOT NULL,
    nums jsonb NOT NULL,
    prev text NOT NULL,
    hash text NOT NULL
);

CREATE FUNCTION event_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'event: rows are append-only';
END;
$$;

CREATE TRIGGER event_no_change BEFORE UPDATE OR DELETE ON event
    FOR EACH ROW EXECUTE FUNCTION event_append_only();

CREATE TRIGGER event_no_truncate BEFORE TRUNCATE ON event
    FOR EACH STATEMENT EXECUTE FUNCTION event_append_only();
