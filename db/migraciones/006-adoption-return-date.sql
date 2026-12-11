-- A return records an actual handover. Apply the rule to new writes while
-- allowing installations with older records to upgrade without rewriting history.
ALTER TABLE public.adopcion
    ADD CONSTRAINT ck_adopcion_devolucion_no_futura
    CHECK (fecha_devolucion <= CURRENT_DATE) NOT VALID;
