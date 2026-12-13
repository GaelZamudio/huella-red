const stateLinks = Array.from(document.querySelectorAll(".state-legend a"));
const chartCanvas = document.getElementById("state-chart");

if (chartCanvas && window.Chart) {
  new Chart(chartCanvas, {
    type: "doughnut",
    data: {
      labels: stateLinks.map(link => link.querySelector("span").textContent),
      datasets: [{
        data: stateLinks.map(link => Number(link.querySelector("b").textContent)),
        backgroundColor: stateLinks.map(link => getComputedStyle(link).getPropertyValue("--state-color").trim()),
        borderColor: "#143f36",
        borderWidth: 3
      }]
    },
    options: {
      cutout: "78%",
      animation: false,
      plugins: { legend: { display: false } }
    }
  });
}
