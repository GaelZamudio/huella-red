CREATE FUNCTION public.check_foster_adoption() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    -- Approval locks the same animal before closing its open stay.
    PERFORM 1 FROM public.animal WHERE id_animal = NEW.id_animal FOR UPDATE;
    IF EXISTS (SELECT FROM public.adopcion
               WHERE id_animal = NEW.id_animal AND fecha_devolucion IS NULL) THEN
        RAISE EXCEPTION 'Animal has an active adoption'
            USING ERRCODE = '23514', CONSTRAINT = 'ck_foster_active_adoption';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER check_foster_adoption
AFTER INSERT OR UPDATE OF id_animal, id_hogar, fecha_fin ON public.estancia
FOR EACH ROW WHEN (NEW.fecha_fin IS NULL)
EXECUTE FUNCTION public.check_foster_adoption();
