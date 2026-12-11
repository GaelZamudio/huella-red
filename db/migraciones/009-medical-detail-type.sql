-- Lock the visit while attaching a detail so a concurrent edit cannot reclassify it.
CREATE FUNCTION public.check_medical_detail_type() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    visit_type text;
BEGIN
    SELECT tipo INTO visit_type FROM public.atencion_medica
    WHERE id_animal = NEW.id_animal AND num_atencion = NEW.num_atencion
    FOR SHARE;
    IF visit_type <> TG_TABLE_NAME THEN
        RAISE EXCEPTION 'Clinical detail does not match visit type'
            USING ERRCODE = '23514', CONSTRAINT = 'ck_medical_detail_type';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER check_vaccine_visit_type BEFORE INSERT OR UPDATE OF id_animal, num_atencion
ON public.vacunacion FOR EACH ROW EXECUTE FUNCTION public.check_medical_detail_type();
CREATE TRIGGER check_surgery_visit_type BEFORE INSERT OR UPDATE OF id_animal, num_atencion
ON public.cirugia FOR EACH ROW EXECUTE FUNCTION public.check_medical_detail_type();
CREATE TRIGGER check_treatment_visit_type BEFORE INSERT OR UPDATE OF id_animal, num_atencion
ON public.tratamiento FOR EACH ROW EXECUTE FUNCTION public.check_medical_detail_type();

CREATE FUNCTION public.check_visit_reclassification() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM public.vacunacion WHERE id_animal=OLD.id_animal AND num_atencion=OLD.num_atencion AND NEW.tipo <> 'vacunacion'
        UNION ALL
        SELECT 1 FROM public.cirugia WHERE id_animal=OLD.id_animal AND num_atencion=OLD.num_atencion AND NEW.tipo <> 'cirugia'
        UNION ALL
        SELECT 1 FROM public.tratamiento WHERE id_animal=OLD.id_animal AND num_atencion=OLD.num_atencion AND NEW.tipo <> 'tratamiento'
    ) THEN
        RAISE EXCEPTION 'Visit type conflicts with recorded clinical details'
            USING ERRCODE = '23514', CONSTRAINT = 'ck_visit_reclassification';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER check_visit_reclassification BEFORE UPDATE OF tipo ON public.atencion_medica
FOR EACH ROW WHEN (OLD.tipo IS DISTINCT FROM NEW.tipo)
EXECUTE FUNCTION public.check_visit_reclassification();
