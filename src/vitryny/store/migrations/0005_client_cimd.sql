-- CIMD (картка 17): програма — адреса свого документа. Одна адреса — одна програма k-…; fetched_at — коли
-- документ прочитано востаннє (старший за добу auth читає знову). Для dcr обидва поля порожні.
ALTER TABLE client ADD COLUMN fetched_at timestamptz;
CREATE UNIQUE INDEX client_cimd_url ON client (cimd_url) WHERE cimd_url IS NOT NULL;
