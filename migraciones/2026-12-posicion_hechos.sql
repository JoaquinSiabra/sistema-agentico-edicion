-- Posición de cada hecho en su fragmento (docs/posicion_hechos.md).
-- Para un almacén creado con el schema.sql anterior:
--     psql -U editor -d almacen -h localhost -f migraciones/2026-12-posicion_hechos.sql
-- Los hechos ya cargados quedan sin posición hasta reextraer y recargar.
BEGIN;
ALTER TABLE hechos_canonicos
    ADD COLUMN IF NOT EXISTS char_inicio INT,
    ADD COLUMN IF NOT EXISTS char_fin INT,
    ADD COLUMN IF NOT EXISTS posicion_dudosa BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE hechos_canonicos DROP CONSTRAINT IF EXISTS hechos_posicion_check;
ALTER TABLE hechos_canonicos ADD CONSTRAINT hechos_posicion_check CHECK (
    (char_inicio IS NULL) = (char_fin IS NULL) AND char_inicio <= char_fin);
COMMIT;
