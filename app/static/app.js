const colors = ["#2563eb", "#e11d48", "#059669", "#d97706", "#7c3aed", "#0891b2", "#db2777", "#65a30d"];
const metricLabels = {
  temperature: "Temperatura",
  humidity: "Wilgotność",
  battery: "Bateria",
};

const state = {
  sensors: [],
  selected: new Set(),
  series: [],
};

const $ = (id) => document.getElementById(id);

function localInputValue(date) {
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
  return local.toISOString().slice(0, 16);
}

function setRange(milliseconds) {
  const now = new Date();
  $("to").value = localInputValue(now);
  $("from").value = localInputValue(new Date(now.getTime() - milliseconds));
  document.querySelectorAll(".quick-ranges button").forEach((button) => button.classList.remove("active"));
}

function isoFromInput(id, fallback) {
  const value = $(id).value;
  return value ? new Date(value).toISOString() : fallback;
}

function formatValue(value, metric) {
  if (value === null || value === undefined) return "—";
  const suffix = metric === "temperature" ? " °C" : " %";
  return `${Number(value).toFixed(metric === "temperature" ? 1 : 0)}${suffix}`;
}

function formatDate(value) {
  return new Intl.DateTimeFormat("pl-PL", { dateStyle: "short", timeStyle: "short" }).format(new Date(value));
}

function renderSensors() {
  const container = $("sensors");
  if (!state.sensors.length) {
    container.innerHTML = '<p class="muted" style="padding: 8px; font-size: .82rem">Brak wykrytych czujników.</p>';
    return;
  }
  container.innerHTML = state.sensors.map((sensor) => `
    <label class="sensor-option">
      <input type="checkbox" value="${escapeHtml(sensor.id)}" ${state.selected.has(sensor.id) ? "checked" : ""} />
      <span class="sensor-name" title="${escapeHtml(sensor.name)}">${escapeHtml(sensor.name)}</span>
    </label>
  `).join("");
  container.querySelectorAll("input").forEach((input) => {
    input.addEventListener("change", () => {
      if (input.checked) state.selected.add(input.value);
      else state.selected.delete(input.value);
      loadReadings();
    });
  });
}

function renderSensorCards() {
  $("sensor-cards").innerHTML = state.sensors.length ? state.sensors.map((sensor) => `
    <article class="sensor-card">
      <h3 title="${escapeHtml(sensor.name)}">${escapeHtml(sensor.name)}</h3>
      <div class="sensor-values">
        <span>Temperatura</span><strong>${formatValue(sensor.last_temperature, "temperature")}</strong>
        <span>Wilgotność</span><strong>${formatValue(sensor.last_humidity, "humidity")}</strong>
        <span>Bateria</span><strong>${formatValue(sensor.last_battery, "battery")}</strong>
      </div>
      ${sensor.last_seen ? `<p class="muted" style="font-size:.72rem; margin-top:8px">${formatDate(sensor.last_seen)}</p>` : ""}
    </article>
  `).join("") : '<p class="muted">Brak zarejestrowanych czujników.</p>';
}

function escapeHtml(value) {
  return String(value).replace(/[&<>'"]/g, (character) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#039;", '"': "&quot;" }[character]));
}

async function loadSensors() {
  const response = await fetch("/api/sensors");
  if (!response.ok) throw new Error("Nie udało się pobrać czujników");
  const sensors = await response.json();
  state.sensors = sensors;
  const available = new Set(sensors.map((sensor) => sensor.id));
  state.selected = new Set([...state.selected].filter((id) => available.has(id)));
  if (!state.selected.size) sensors.forEach((sensor) => state.selected.add(sensor.id));
  renderSensors();
  renderSensorCards();
}

async function loadHealth() {
  const response = await fetch("/api/health");
  const health = await response.json();
  const status = $("mqtt-status");
  status.textContent = health.mqtt_connected ? "MQTT połączone" : "MQTT rozłączone";
  status.className = `status ${health.mqtt_connected ? "status-ok" : "status-down"}`;
}

async function loadReadings() {
  const metric = $("metric").value;
  const now = new Date().toISOString();
  const from = isoFromInput("from", new Date(Date.now() - 86400000).toISOString());
  const to = isoFromInput("to", now);
  const params = new URLSearchParams({ metric, from, to });
  if (state.selected.size) params.set("sensor_ids", [...state.selected].join(","));

  const response = await fetch(`/api/readings?${params}`);
  if (!response.ok) throw new Error("Nie udało się pobrać pomiarów");
  const data = await response.json();
  state.series = data.series;
  $("chart-title").textContent = metricLabels[metric];
  $("chart-range").textContent = `${formatDate(data.from)} – ${formatDate(data.to)}`;
  renderChart(metric);
}

function renderLegend() {
  $("legend").innerHTML = state.series.filter((series) => series.points.length).map((series, index) => `
    <span class="legend-item"><i class="legend-dot" style="background:${colors[index % colors.length]}"></i>${escapeHtml(series.name)}</span>
  `).join("");
}

function renderChart(metric) {
  const canvas = $("chart");
  const wrap = canvas.parentElement;
  const visible = state.series.filter((series) => series.points.length);
  $("empty-state").style.display = visible.length ? "none" : "flex";
  canvas.style.display = visible.length ? "block" : "none";
  renderLegend();
  if (!visible.length) return;

  const ratio = window.devicePixelRatio || 1;
  const width = wrap.clientWidth;
  const height = wrap.clientHeight;
  canvas.width = width * ratio;
  canvas.height = height * ratio;
  const context = canvas.getContext("2d");
  context.scale(ratio, ratio);
  context.clearRect(0, 0, width, height);

  const padding = { left: 57, right: 18, top: 18, bottom: 34 };
  const chartWidth = width - padding.left - padding.right;
  const chartHeight = height - padding.top - padding.bottom;
  const points = visible.flatMap((series) => series.points);
  const timestamps = points.map((point) => new Date(point.timestamp).getTime());
  const values = points.map((point) => Number(point.value));
  const minTime = Math.min(...timestamps);
  const maxTime = Math.max(...timestamps, minTime + 1);
  let minValue = Math.min(...values);
  let maxValue = Math.max(...values);
  const spread = maxValue - minValue || Math.max(Math.abs(maxValue) * 0.1, 1);
  minValue -= spread * 0.08;
  maxValue += spread * 0.08;

  context.font = "12px system-ui, sans-serif";
  context.lineWidth = 1;
  context.strokeStyle = "#e8edf3";
  context.fillStyle = "#718096";
  context.textAlign = "right";
  for (let index = 0; index <= 5; index += 1) {
    const y = padding.top + (chartHeight * index) / 5;
    const value = maxValue - ((maxValue - minValue) * index) / 5;
    context.beginPath();
    context.moveTo(padding.left, y);
    context.lineTo(width - padding.right, y);
    context.stroke();
    context.fillText(formatValue(value, metric), padding.left - 9, y + 4);
  }

  context.textAlign = "center";
  for (let index = 0; index <= 4; index += 1) {
    const timestamp = minTime + ((maxTime - minTime) * index) / 4;
    const x = padding.left + (chartWidth * index) / 4;
    context.fillText(formatDate(timestamp), x, height - 8);
  }

  const xPosition = (timestamp) => padding.left + ((timestamp - minTime) / (maxTime - minTime)) * chartWidth;
  const yPosition = (value) => padding.top + ((maxValue - value) / (maxValue - minValue)) * chartHeight;
  visible.forEach((series, seriesIndex) => {
    context.beginPath();
    series.points.forEach((point, index) => {
      const x = xPosition(new Date(point.timestamp).getTime());
      const y = yPosition(Number(point.value));
      if (index === 0) context.moveTo(x, y);
      else context.lineTo(x, y);
    });
    context.strokeStyle = colors[seriesIndex % colors.length];
    context.lineWidth = 2;
    context.stroke();
  });

  canvas._chartData = { visible, metric, padding, minTime, maxTime, chartWidth, xPosition };
}

function showTooltip(event) {
  const data = $("chart")._chartData;
  if (!data) return;
  const rect = $("chart").getBoundingClientRect();
  const x = event.clientX - rect.left;
  const timestamp = data.minTime + ((x - data.padding.left) / data.chartWidth) * (data.maxTime - data.minTime);
  if (x < data.padding.left || x > rect.width - data.padding.right) {
    $("tooltip").hidden = true;
    return;
  }
  const values = data.visible.map((series, index) => {
    const point = series.points.reduce((closest, current) => Math.abs(new Date(current.timestamp).getTime() - timestamp) < Math.abs(new Date(closest.timestamp).getTime() - timestamp) ? current : closest);
    return `<div><span style="color:${colors[index % colors.length]}">●</span> ${escapeHtml(series.name)}: <strong>${formatValue(point.value, data.metric)}</strong></div>`;
  });
  const tooltip = $("tooltip");
  tooltip.innerHTML = `<div style="margin-bottom:4px;color:#cbd5e1">${formatDate(timestamp)}</div>${values.join("")}`;
  tooltip.hidden = false;
  tooltip.style.left = `${Math.min(Math.max(x + 12, 8), rect.width - tooltip.offsetWidth - 8)}px`;
  tooltip.style.top = "10px";
}

async function refresh() {
  try {
    await Promise.all([loadSensors(), loadHealth()]);
    await loadReadings();
  } catch (error) {
    console.error(error);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  setRange(86400000);
  $("apply").addEventListener("click", loadReadings);
  $("refresh-button").addEventListener("click", refresh);
  $("metric").addEventListener("change", loadReadings);
  $("chart").addEventListener("mousemove", showTooltip);
  $("chart").addEventListener("mouseleave", () => { $("tooltip").hidden = true; });
  $("toggle-sensors").addEventListener("click", () => {
    const allSelected = state.selected.size === state.sensors.length;
    state.selected = allSelected ? new Set() : new Set(state.sensors.map((sensor) => sensor.id));
    renderSensors();
    loadReadings();
  });
  document.querySelectorAll(".quick-ranges button").forEach((button) => {
    button.addEventListener("click", () => {
      const milliseconds = button.dataset.hours ? Number(button.dataset.hours) * 3600000 : Number(button.dataset.days) * 86400000;
      setRange(milliseconds);
      button.classList.add("active");
      loadReadings();
    });
  });
  window.addEventListener("resize", () => renderChart($("metric").value));
  refresh();
  setInterval(async () => {
    try {
      await Promise.all([loadHealth(), loadSensors()]);
      await loadReadings();
    } catch (error) {
      console.error(error);
    }
  }, 30000);
});
