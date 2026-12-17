const user = requireRole("operator");
const map = createMap();
const layer = L.layerGroup().addTo(map);
const $ = (id) => document.getElementById(id);
let picked = null;
let pickedMarker = null;
let fitted = false;

// crypto.randomUUID only exists on HTTPS/localhost; the fallback also works on the plain-HTTP VM IPs
const newKey = () =>
  crypto.randomUUID?.() ??
  "10000000-1000-4000-8000-100000000000".replace(/[018]/g, (c) =>
    (c ^ (crypto.getRandomValues(new Uint8Array(1))[0] & (15 >> (c / 4)))).toString(16));
// Same key on every retry of this form → the API never creates the incident twice
let formKey = newKey();

$("who").textContent = user.name;
$("logout").onclick = logout;

let searchTimer = null;
$("address").addEventListener("input", () => {
  clearTimeout(searchTimer);
  picked = null;
  $("location").textContent = "No address selected";
  const q = $("address").value.trim();
  if (q.length < 3) return ($("suggestions").innerHTML = "");
  searchTimer = setTimeout(() => search(q), 300);
});

async function search(q) {
  const c = map.getCenter();
  const url = `https://photon.komoot.io/api/?q=${encodeURIComponent(q)}&limit=5&lat=${c.lat}&lon=${c.lng}&bbox=-9.6,36.9,-6.1,42.2`;
  const data = await (await fetch(url)).json();
  $("suggestions").innerHTML = "";
  for (const f of data.features) {
    const p = f.properties;
    const label = [p.name, p.street, p.housenumber, p.city].filter(Boolean).join(", ");
    const li = document.createElement("li");
    li.textContent = label;
    li.onclick = () => {
      const [lon, lat] = f.geometry.coordinates;
      picked = { latitude: lat, longitude: lon };
      $("address").value = label;
      $("location").textContent = label;
      $("suggestions").innerHTML = "";
      if (pickedMarker) pickedMarker.remove();
      pickedMarker = L.marker([lat, lon]).addTo(map);
      map.setView([lat, lon], 15);
    };
    $("suggestions").appendChild(li);
  }
}

const RETRY_MS = 3000;
const RETRY_FOR_MS = 180000;
const isTemporary = (err) => !err.status || err.status >= 500;
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function postIncident(body) {
  const giveUpAt = Date.now() + RETRY_FOR_MS;
  for (;;) {
    try {
      return await api("/incidents", { method: "POST", body });
    } catch (err) {
      if (!isTemporary(err) || Date.now() > giveUpAt) throw err;
      $("message").textContent = "Server temporarily unavailable. Retrying automatically...";
      await sleep(RETRY_MS);
    }
  }
}

$("create").onclick = async () => {
  if (!picked) return ($("message").textContent = "Choose an address from the list first.");
  $("create").disabled = true;
  $("message").textContent = "Creating...";
  try {
    const incident = await postIncident({
      ...picked,
      address: $("address").value,
      victim_name: $("victim").value || null,
      description: $("description").value || null,
      severity: Number($("severity").value),
      idempotency_key: formKey,
    });
    formKey = newKey();
    $("message").textContent = `Incident #${incident.id} created.`;
    for (const id of ["address", "victim", "description"]) $(id).value = "";
    if (pickedMarker) pickedMarker.remove();
    picked = pickedMarker = null;
    $("location").textContent = "No address selected";
    refresh();
  } catch (err) {
    $("message").textContent = "Error: " + err.message + " (you can retry safely)";
  } finally {
    $("create").disabled = false;
  }
};

async function refresh() {
  try {
    const [incidents, units] = await Promise.all([
      api(`/incidents?district_id=${user.district_id}`),
      api(`/units?district_id=${user.district_id}`),
    ]);
    layer.clearLayers();
    const unitOf = {};
    const points = [];
    for (const u of units) {
      if (u.incident_id) unitOf[u.incident_id] = u.code;
      points.push([u.latitude, u.longitude]);
      dot([u.latitude, u.longitude], UNIT_COLOR[u.status], 7).bindTooltip(`${u.code} — ${u.status}`).addTo(layer);
    }
    $("incidents").innerHTML = "";
    for (const i of incidents) {
      points.push([i.latitude, i.longitude]);
      dot([i.latitude, i.longitude], SEVERITY_COLOR[i.severity], 10)
        .bindTooltip(`#${i.id} sev ${i.severity} — ${i.status}`)
        .addTo(layer);
      const li = document.createElement("li");
      li.innerHTML = `#${i.id} <b>sev ${i.severity}</b> — ${i.status}` +
        (unitOf[i.id] ? ` → ${unitOf[i.id]}` : "") +
        `<br><span class="muted">${escapeHtml(i.address || "")}</span>`;
      $("incidents").appendChild(li);
    }
    if (!fitted && points.length) {
      map.fitBounds(points, { padding: [40, 40] });
      fitted = true;
    }
  } catch (err) {
    $("message").textContent = "Error: " + err.message;
  }
}

refresh();
connectLive(user.district_id, refresh);
