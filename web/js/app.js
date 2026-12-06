const status = document.getElementById("status");
fetch("/api/health")
  .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
  .then((d) => { status.textContent = `Service ${d.status}, engine v${d.engine_version}`; })
  .catch(() => { status.textContent = "Service unavailable"; });
