const DEFAULT_VERCEL_MCP = "https://zoho-crm-checkin.vercel.app/api/mcp";
const mcpUrl = window.location.hostname.endsWith("github.io")
  ? DEFAULT_VERCEL_MCP
  : `${window.location.origin}/api/mcp`;
const mcpUrlEl = document.getElementById("mcpUrl");
const statusDot = document.getElementById("statusDot");
const statusText = document.getElementById("statusText");
const regionTag = document.getElementById("regionTag");
const tabOutput = document.getElementById("tabOutput");
const latInput = document.getElementById("latInput");
const lngInput = document.getElementById("lngInput");
const cliLocCmd = document.getElementById("cliLocCmd");

mcpUrlEl.textContent = mcpUrl;

let activeTab = "mcp";
let latestHealth = null;

function mcpJsonText() {
  return JSON.stringify(
    {
      mcpServers: {
        "zoho-checkin": {
          url: mcpUrl,
        },
      },
    },
    null,
    2
  );
}

function renderTab() {
  if (activeTab === "mcp") {
    tabOutput.textContent = mcpJsonText();
  } else {
    tabOutput.textContent = latestHealth
      ? JSON.stringify(latestHealth, null, 2)
      : "Click 'Test Connection' to fetch live status...";
  }
}

function updateCliLoc() {
  const lat = latInput.value.trim() || "12.910987622129621";
  const lng = lngInput.value.trim() || "77.63083750465277";
  cliLocCmd.textContent = `python -m cli_anything.zoho_checkin location set --lat ${lat} --lng ${lng}`;
}

async function checkHealth() {
  statusDot.className = "dot warn";
  statusText.textContent = "Checking Vercel MCP...";
  try {
    const res = await fetch(mcpUrl);
    const data = await res.json();
    latestHealth = data;
    regionTag.textContent = `region: ${data.region || "local"}`;
    if (data.auth && data.auth.ok) {
      statusDot.className = "dot ok";
      statusText.textContent = `Connected (${data.auth.cookie_count} cookies)`;
      if (data.auth.latitude && data.auth.longitude) {
        latInput.value = data.auth.latitude;
        lngInput.value = data.auth.longitude;
        updateCliLoc();
      }
    } else {
      statusDot.className = "dot warn";
      statusText.textContent = "Deployed · Set ZOHO_STORAGE_STATE_B64";
    }
  } catch (err) {
    latestHealth = { error: String(err) };
    statusDot.className = "dot warn";
    statusText.textContent = "Offline / Local Preview";
  }
  renderTab();
}

document.getElementById("copyMcpBtn").addEventListener("click", async (e) => {
  await navigator.clipboard.writeText(mcpUrl);
  const btn = e.currentTarget;
  btn.textContent = "Copied!";
  setTimeout(() => (btn.textContent = "Copy Live MCP URL"), 1400);
});

document.getElementById("testConnBtn").addEventListener("click", () => {
  activeTab = "health";
  document.querySelectorAll(".tab").forEach((t) => {
    t.classList.toggle("active", t.dataset.tab === "health");
  });
  checkHealth();
});

document.getElementById("useMyLocBtn").addEventListener("click", () => {
  if (!navigator.geolocation) return;
  navigator.geolocation.getCurrentPosition((pos) => {
    latInput.value = pos.coords.latitude.toFixed(15);
    lngInput.value = pos.coords.longitude.toFixed(15);
    updateCliLoc();
  });
});

document.getElementById("copyCliLocBtn").addEventListener("click", async (e) => {
  await navigator.clipboard.writeText(cliLocCmd.textContent);
  const btn = e.currentTarget;
  btn.textContent = "Copied!";
  setTimeout(() => (btn.textContent = "Copy CLI Command"), 1400);
});

document.querySelectorAll(".copy-mini").forEach((btn) => {
  btn.addEventListener("click", async () => {
    await navigator.clipboard.writeText(btn.dataset.copy);
    btn.textContent = "Copied";
    setTimeout(() => (btn.textContent = "Copy"), 1200);
  });
});

document.querySelectorAll(".tab").forEach((tab) => {
  tab.addEventListener("click", () => {
    activeTab = tab.dataset.tab;
    document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
    tab.classList.add("active");
    renderTab();
  });
});

latInput.addEventListener("input", updateCliLoc);
lngInput.addEventListener("input", updateCliLoc);

updateCliLoc();
renderTab();
checkHealth();
