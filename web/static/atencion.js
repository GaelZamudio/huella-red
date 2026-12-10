const visit = document.getElementById("visit");
const fields = visit.elements;

function toggle(group, visible) {
  group.hidden = !visible;
  group.disabled = !visible;
}

function updateVisit() {
  for (const group of visit.querySelectorAll("[data-kind]")) {
    toggle(group, group.dataset.kind === fields.tipo.value);
  }
  const species = fields.id_animal.selectedOptions[0]?.dataset.species;
  for (const option of fields.id_vacuna.querySelectorAll("[data-species]")) {
    option.hidden = option.disabled = Boolean(species && option.dataset.species !== species);
    if (option.disabled && option.selected) fields.id_vacuna.value = "";
  }
  const isNew = fields.id_vacuna.value === "nueva";
  toggle(document.getElementById("new-vaccine"), isNew);
  const days = Number(isNew ? fields.intervalo.value : fields.id_vacuna.selectedOptions[0]?.dataset.days);
  const date = new Date(fields.fecha.value + "T00:00:00Z");
  date.setUTCDate(date.getUTCDate() + days);
  document.getElementById("suggestion").textContent =
    days > 0 && !Number.isNaN(date.getTime()) && !fields.proxima.value
      ? "Próxima dosis sugerida: " + date.toLocaleDateString("es-MX", {timeZone: "UTC"})
      : "";
}

visit.addEventListener("input", updateVisit);
updateVisit();
