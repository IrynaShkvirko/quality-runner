// DEMO-12: the order list with a Rename button. Only managers see the button.
let token = "";
let me = null;

async function api(method, path, body) {
  const res = await fetch(path, {
    method,
    headers: { "Authorization": "Bearer " + token, "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  return { status: res.status, data: await res.json() };
}

function canRename(order) {
  return me.role === "manager" && order.source !== "crm" && order.status !== "cancelled";
}

async function load() {
  const { data } = await api("GET", "/api/orders");
  const rows = document.getElementById("rows");
  rows.innerHTML = "";
  for (const o of data) {
    const tr = document.createElement("tr");
    tr.innerHTML = `<td>${o.id}</td><td>${o.name}</td><td>${o.status}</td><td>${o.source}</td><td></td>`;
    if (canRename(o)) {
      const b = document.createElement("button");
      b.textContent = "Rename";
      b.onclick = () => rename(o);
      tr.lastChild.appendChild(b);
    }
    rows.appendChild(tr);
  }
}

async function rename(order) {
  const name = prompt("New name (up to 25 characters)", order.name);
  if (name === null) return;
  const { status, data } = await api("PATCH", "/api/orders/" + order.id, { name });
  document.getElementById("message").textContent = status === 200 ? "Saved" : data.error;
  load();
}

document.getElementById("signin").onclick = async () => {
  token = document.getElementById("token").value.trim();
  const { status, data } = await api("GET", "/api/me");
  if (status !== 200) { document.getElementById("who").textContent = data.error; return; }
  me = data;
  document.getElementById("who").textContent = `${me.email} (${me.role})`;
  load();
};
