const el = document.getElementById("status");
fetch("http://127.0.0.1:8765/bootstrap", {cache:"no-store"})
  .then(r => { if(!r.ok) throw new Error("JERVIS is not running"); return r.json(); })
  .then(data => fetch("http://127.0.0.1:8765/health", {
    headers: {Authorization:"Bearer "+data.token}, cache:"no-store"
  }))
  .then(r => r.json())
  .then(data => { el.textContent = data.connected ? "Connected to JERVIS" : "Extension loaded; waiting for JERVIS"; })
  .catch(() => { el.textContent = "JERVIS bridge is offline. Start JERVIS first."; });
