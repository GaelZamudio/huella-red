CREATE FUNCTION public.record_adoption_return() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    UPDATE public.animal SET estado_actual = 'rescatado'
    WHERE id_animal = NEW.id_animal;
    RETURN NEW;
END;
$$;

CREATE TRIGGER record_adoption_return
AFTER UPDATE OF fecha_devolucion ON public.adopcion
FOR EACH ROW
WHEN (OLD.fecha_devolucion IS NULL AND NEW.fecha_devolucion IS NOT NULL)
EXECUTE FUNCTION public.record_adoption_return();
