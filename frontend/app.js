const API_BASE = (window.ZOESCRAPER_API_URL || "").replace(/\/$/, "");
const api = (path) => `${API_BASE}${path}`;
const $ = (id) => document.getElementById(id);
let found = [];

function setStatus(message, error=false) {
  $("status").textContent = message;
  $("status").style.color = error ? "#ff9b9b" : "var(--accent)";
}
function selected() {
  return [...document.querySelectorAll(".video-check:checked")].map(x => x.value);
}
function updateCount() {
  const n = selected().length;
  $("selectedCount").textContent = `${n} selected`;
  $("zipBtn").disabled = n === 0;
}
function renderVideos() {
  const list = $("videoList");
  list.innerHTML = "";
  found.forEach((url, i) => {
    const name = decodeURIComponent(url.split("/").pop().split("?")[0]) || `video ${i+1}`;
    const row = document.createElement("div");
    row.className = "video";
    const check = document.createElement("input");
    check.type = "checkbox"; check.className = "video-check"; check.value = url; check.checked = true;
    check.addEventListener("change", updateCount);
    const icon = document.createElement("div"); icon.className = "fileicon"; icon.textContent = "▶";
    const meta = document.createElement("div"); meta.style.minWidth = "0"; meta.style.flex = "1";
    const title = document.createElement("div"); title.className = "filename"; title.textContent = name;
    const source = document.createElement("div"); source.className = "fileurl"; source.textContent = url;
    meta.append(title, source); row.append(check, icon, meta); list.append(row);
  });
  updateCount();
}
$("scanBtn").addEventListener("click", async () => {
  const url = $("siteUrl").value.trim();
  if (!url) return setStatus("Paste a public website URL first.", true);
  $("scanBtn").disabled = true; $("scanBtn").textContent = "Scanning…";
  $("results").classList.add("hidden"); setStatus("Scanning accessible pages…");
  try {
    const r = await fetch(api("/api/scan"), {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({url})});
    const data = await r.json();
    if (!r.ok) throw new Error(data.error || "Scan failed.");
    found = data.videos || [];
    $("scanInfo").textContent = `${data.pages_scanned} pages scanned · ${found.length} direct video files found`;
    $("results").classList.remove("hidden");
    renderVideos();
    setStatus(found.length ? "Select the videos you want to bundle." : "No direct video files found on the scanned pages.");
  } catch(e) { setStatus(e.message, true); }
  finally { $("scanBtn").disabled = false; $("scanBtn").innerHTML = 'Scan site <span>↗</span>'; }
});
$("selectAll").addEventListener("click", () => {
  const boxes = [...document.querySelectorAll(".video-check")];
  const allChecked = boxes.length && boxes.every(x => x.checked);
  boxes.forEach(x => x.checked = !allChecked);
  $("selectAll").textContent = allChecked ? "Select all" : "Deselect all";
  updateCount();
});
$("zipBtn").addEventListener("click", async () => {
  const videos = selected();
  $("zipBtn").disabled = true; $("zipBtn").textContent = "Preparing…";
  setStatus("Downloading selected videos and creating your ZIP. Keep this tab open.");
  try {
    const r = await fetch(api("/api/download"), {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({videos})});
    const data = await r.json();
    if (!r.ok) throw new Error(data.error || "Could not start download.");
    let done = false;
    while (!done) {
      await new Promise(resolve => setTimeout(resolve, 1300));
      const s = await fetch(api(`/api/status/${data.job_id}`)).then(x => x.json());
      done = !!s.ready;
      if (done) {
        if (!s.count) throw new Error("No downloadable video files were returned by the website.");
        setStatus(`ZIP ready · ${s.count} videos · ${(s.bytes/1048576).toFixed(1)} MB`);
        window.location.href = api(s.download_url);
      }
    }
  } catch(e) { setStatus(e.message, true); }
  finally { $("zipBtn").disabled = selected().length === 0; $("zipBtn").textContent = "Download ZIP ↓"; }
});
