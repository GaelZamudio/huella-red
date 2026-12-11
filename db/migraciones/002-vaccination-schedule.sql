-- Validate a schedule when it is assigned. Existing appointments naturally age.
CREATE FUNCTION public.validate_next_dose() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF NEW.fecha_proxima_dosis IS NOT DISTINCT FROM OLD.fecha_proxima_dosis THEN
            RETURN NEW;
        END IF;
    END IF;
    IF NEW.fecha_proxima_dosis < (CURRENT_TIMESTAMP AT TIME ZONE 'America/Mexico_City')::date THEN
        RAISE EXCEPTION 'Next dose date is in the past'
            USING ERRCODE = '23514', CONSTRAINT = 'ck_next_dose_schedule';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER validate_next_dose_schedule
BEFORE INSERT OR UPDATE OF fecha_proxima_dosis ON public.vacunacion
FOR EACH ROW EXECUTE FUNCTION public.validate_next_dose();
