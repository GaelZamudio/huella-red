"""Translate database failures at the web boundary."""
import logging

import psycopg


class FormError(ValueError):
    """A validation message suitable for display in a form."""


CONSTRAINTS = {
    "ck_foster_active_adoption": "Este animal tiene una adopción vigente. Para asignarle un hogar, registra primero su devolución.",
    "ck_dose_species": "Selecciona una vacuna para la especie de este animal.",
    "ck_vaccine_species_history": "La especie elegida es incompatible con las dosis ya registradas.",
    "ck_medical_detail_type": "Selecciona una atención del mismo tipo que el detalle que quieres registrar.",
    "ck_visit_reclassification": "Esta atención ya tiene detalles registrados. El tipo elegido es incompatible con esos datos.",
    "ck_foster_occupancy": "La capacidad del hogar no alcanza para las estancias abiertas. Revisa el cupo disponible.",
    "ck_foster_active": "El hogar está inactivo. Elige un hogar activo para la estancia.",
    "ck_foster_species": "Este hogar no acepta la especie del animal. Elige otro hogar.",
    "ck_next_dose_schedule": "La próxima dosis debe ser hoy o después. Si el refuerzo calculado ya venció, elige una nueva fecha.",
    "uq_vacunacion_dosis": "Este animal ya tiene registrada esa dosis de la vacuna. Revisa su historial.",
    "uq_vacuna_nombre_especie": "Esa vacuna ya existe para esta especie. Selecciónala del catálogo.",
    "ck_atencion_fecha_no_futura": "La fecha de la atención debe ser hoy o anterior.",
    "ux_estancia_abierta": "El animal ya tiene una estancia abierta. Registra su salida antes de asignarle otro hogar.",
    "ux_adopcion_vigente": "El animal ya tiene una adopción vigente.",
    "ck_d_telefono_formato": "Escribe un teléfono de 10 dígitos.",
    "ck_vacunacion_dosis": "El número de dosis debe ser mayor que cero.",
    "ck_tratamiento_duracion": "La duración del tratamiento debe ser mayor que cero.",
    "ck_persona_correo_formato": "Escribe una dirección de correo válida.",
    "ck_persona_correo_minusculas": "Escribe el correo en minúsculas.",
    "ck_veterinario_cedula_formato": "La cédula profesional debe tener 7 u 8 dígitos.",
    "ck_hogar_cp_formato": "Escribe un código postal de 5 dígitos.",
    "ck_rescate_fecha_hora": "El rescate debe tener una fecha y hora anteriores o iguales al momento actual.",
    "ck_animal_fecha_nacimiento": "La fecha de nacimiento debe ser hoy o anterior.",
    "ck_estancia_fechas": "La salida del hogar debe ocurrir el día del ingreso o después.",
    "ck_estancia_salida_no_futura": "La fecha de salida del hogar debe ser hoy o anterior.",
    "ck_estancia_motivo_salida": "Indica la fecha de salida junto con el motivo.",
    "ck_adopcion_motivo_devolucion": "Indica la fecha de devolución junto con el motivo.",
    "ck_adopcion_devolucion_no_futura": "La fecha de devolución debe ser hoy o anterior.",
    "ck_adopcion_conservar_devolucion": "La devolución ya está registrada. Puedes corregir su fecha o motivo, pero la fecha es obligatoria.",
    "ck_seguimiento_fecha": "El seguimiento debe ocurrir el día de la adopción o después.",
    "ck_vacuna_intervalo": "El intervalo de refuerzo debe ser de al menos un día.",
}


def msg(error):
    if isinstance(error, FormError):
        return str(error)
    if isinstance(error, (ValueError, KeyError)):
        return "Revisa los campos obligatorios y el formato de los datos."
    constraint = getattr(getattr(error, "diag", None), "constraint_name", None)
    if constraint in CONSTRAINTS:
        return CONSTRAINTS[constraint]
    state = getattr(error, "sqlstate", "") or ""
    messages = {
        "23505": "Ya existe un registro con esos datos.",
        "23503": "Revisa los registros relacionados. El vínculo debe existir y los registros en uso deben conservarse.",
        "23502": "Completa los campos obligatorios.",
        "23514": "Revisa los valores y las fechas del formulario.",
        "42501": "Tu rol no tiene permiso para realizar esta operación.",
    }
    if state in messages:
        return messages[state]
    if state.startswith("22"):
        return "Revisa el formato y la longitud de los datos."
    logging.getLogger(__name__).warning("Database operation failed (%s, SQLSTATE %s)", type(error).__name__, state)
    if isinstance(error, psycopg.OperationalError):
        return "No se pudo conectar con la base de datos. Intenta nuevamente."
    return "No se pudo completar la operación. Intenta nuevamente."
