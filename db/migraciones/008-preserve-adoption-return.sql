CREATE FUNCTION public.prevent_clearing_adoption_return() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'A recorded adoption return requires a date'
        USING ERRCODE = '23514', CONSTRAINT = 'ck_adopcion_conservar_devolucion';
END;
$$;

CREATE TRIGGER prevent_clearing_adoption_return
BEFORE UPDATE OF fecha_devolucion ON public.adopcion
FOR EACH ROW WHEN (OLD.fecha_devolucion IS NOT NULL AND NEW.fecha_devolucion IS NULL)
EXECUTE FUNCTION public.prevent_clearing_adoption_return();
