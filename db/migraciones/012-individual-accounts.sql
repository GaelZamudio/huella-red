CREATE TABLE public.cuenta (
    usuario varchar(64) PRIMARY KEY CHECK (usuario ~ '^[a-z0-9][a-z0-9_.-]*$'),
    clave_hash text NOT NULL,
    rol text NOT NULL CHECK (rol IN ('app', 'consulta', 'admin')),
    activa boolean NOT NULL DEFAULT true
);
REVOKE ALL ON public.cuenta FROM PUBLIC;
