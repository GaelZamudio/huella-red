-- A stay occupies a place until its departure is recorded.
CREATE FUNCTION public.check_foster_capacity() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF (SELECT count(*) FROM public.estancia
        WHERE id_hogar = NEW.id_hogar AND fecha_fin IS NULL) > NEW.capacidad_max THEN
        RAISE EXCEPTION 'Foster capacity exceeded'
            USING ERRCODE = '23514', CONSTRAINT = 'ck_foster_occupancy';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER check_foster_capacity
BEFORE UPDATE OF capacidad_max ON public.hogar_temporal
FOR EACH ROW EXECUTE FUNCTION public.check_foster_capacity();

CREATE FUNCTION public.reserve_foster_place() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF OLD.fecha_fin IS NULL AND OLD.id_hogar = NEW.id_hogar THEN
            RETURN NEW;
        END IF;
    END IF;
    -- Serialize admissions and capacity changes on the same home row. This
    -- fires check_foster_capacity after the newly opened stay is visible.
    UPDATE public.hogar_temporal SET capacidad_max = capacidad_max
    WHERE id_hogar = NEW.id_hogar AND activo;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Inactive foster home'
            USING ERRCODE = '23514', CONSTRAINT = 'ck_foster_active';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER reserve_foster_place
AFTER INSERT OR UPDATE OF fecha_fin, id_hogar ON public.estancia
FOR EACH ROW WHEN (NEW.fecha_fin IS NULL)
EXECUTE FUNCTION public.reserve_foster_place();
