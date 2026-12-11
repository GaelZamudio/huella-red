-- A departure records when the animal actually left the foster home.
ALTER TABLE public.estancia
    ADD CONSTRAINT ck_estancia_salida_no_futura
    CHECK (fecha_fin <= CURRENT_DATE) NOT VALID;
