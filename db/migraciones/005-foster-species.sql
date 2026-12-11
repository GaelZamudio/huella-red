CREATE FUNCTION public.check_foster_species() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF OLD.fecha_fin IS NULL AND OLD.id_hogar = NEW.id_hogar AND OLD.id_animal = NEW.id_animal THEN
            RETURN NEW;
        END IF;
    END IF;

    -- bool_or is NULL for an unrestricted home, false only for a nonmatching list.
    IF (SELECT bool_or(h.especie = a.especie)
        FROM public.hogar_especie h CROSS JOIN public.animal a
        WHERE h.id_hogar = NEW.id_hogar AND a.id_animal = NEW.id_animal) IS FALSE THEN
        RAISE EXCEPTION 'Species is not accepted by this foster home'
            USING ERRCODE = '23514', CONSTRAINT = 'ck_foster_species';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER check_foster_species
BEFORE INSERT OR UPDATE OF fecha_fin, id_hogar, id_animal ON public.estancia
FOR EACH ROW WHEN (NEW.fecha_fin IS NULL)
EXECUTE FUNCTION public.check_foster_species();
