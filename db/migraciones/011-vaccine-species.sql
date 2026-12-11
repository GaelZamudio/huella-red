CREATE FUNCTION public.check_dose_species() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    animal_species public.especie_t;
    vaccine_species public.especie_t;
BEGIN
    SELECT especie INTO animal_species FROM public.animal WHERE id_animal = NEW.id_animal FOR SHARE;
    SELECT especie_destino INTO vaccine_species FROM public.vacuna WHERE id_vacuna = NEW.id_vacuna FOR SHARE;
    IF animal_species <> vaccine_species THEN
        RAISE EXCEPTION 'Vaccine does not match animal species'
            USING ERRCODE = '23514', CONSTRAINT = 'ck_dose_species';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER check_dose_species
BEFORE INSERT OR UPDATE OF id_animal, id_vacuna ON public.vacunacion
FOR EACH ROW EXECUTE FUNCTION public.check_dose_species();

CREATE FUNCTION public.check_species_history() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_TABLE_NAME = 'vacuna' THEN
        IF NOT EXISTS (SELECT FROM public.vacunacion d JOIN public.animal a USING (id_animal)
                       WHERE d.id_vacuna = OLD.id_vacuna AND a.especie <> NEW.especie_destino) THEN
            RETURN NEW;
        END IF;
    ELSE
        IF NOT EXISTS (SELECT FROM public.vacunacion d JOIN public.vacuna v USING (id_vacuna)
                       WHERE d.id_animal = OLD.id_animal AND v.especie_destino <> NEW.especie) THEN
            RETURN NEW;
        END IF;
    END IF;
    RAISE EXCEPTION 'Species change conflicts with vaccination history'
        USING ERRCODE = '23514', CONSTRAINT = 'ck_vaccine_species_history';
END;
$$;

CREATE TRIGGER check_catalog_species BEFORE UPDATE OF especie_destino ON public.vacuna
FOR EACH ROW WHEN (OLD.especie_destino IS DISTINCT FROM NEW.especie_destino)
EXECUTE FUNCTION public.check_species_history();

CREATE TRIGGER check_animal_vaccine_history BEFORE UPDATE OF especie ON public.animal
FOR EACH ROW WHEN (OLD.especie IS DISTINCT FROM NEW.especie)
EXECUTE FUNCTION public.check_species_history();
