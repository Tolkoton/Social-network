-- Облік міграцій: кожен застосований файл — один рядок; відкату немає.
CREATE TABLE schema_migration (
    version int PRIMARY KEY,
    name text NOT NULL,
    sha256 text NOT NULL,
    applied_at timestamptz NOT NULL
);
