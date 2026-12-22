const $ = id => document.getElementById(id);
const el = (tag, text, cls) => Object.assign(document.createElement(tag), {textContent: text || "", className: cls || ""});
async function api(url, options) {
  try { const r = await fetch(url, options); return {ok: r.ok, data: await r.json()}; }
  catch { return {ok: false, data: {error: "Request failed. Try again."}}; }
}
const post = (url, body) => api(url, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body || {})});
function route() {
  const page = location.hash.slice(1) || "home";
  document.querySelectorAll("main > section").forEach(s => s.hidden = s.id !== page);
  if (page === "officer") load();
}
addEventListener("hashchange", route);
api("/api/services").then(r => Object.keys(r.data).forEach(k => $("svc").add(new Option(k.replaceAll("_", " "), k))));

const form = $("f"), out = $("out");
form.onsubmit = async e => {
  e.preventDefault();
  const act = e.submitter?.value || "validate", body = new FormData(form);
  out.textContent = "Checking…";
  const {data} = await api("/api/" + act, {method: "POST", body});
  out.textContent = "";
  if (data.ref) { out.append(el("div", "Submitted. Save your reference number: " + data.ref, "card")); form.reset(); return; }
  if (data.error) out.append(el("p", data.error));
  else if (!data.issues.length) out.append(el("p", "No issues found by these checks."));
  (data.issues || []).forEach(i => {
    const box = el("div", `${i.field}: ${i.message} `, i.severity);
    if (i.suggestion) {
      const b = el("button", "Use: " + i.suggestion);
      b.onclick = () => { form.elements[i.field].value = i.suggestion; b.closest("div").remove(); };
      box.append(b);
    }
    out.append(box);
  });
};
$("t").onsubmit = async e => {
  e.preventDefault();
  const {data} = await api("/api/status/" + encodeURIComponent(e.target.elements.ref.value.trim()));
  $("ts").textContent = data.error || `${data.status}. ${data.remark}`;
};
async function load() {
  const apps = await api("/api/applications");
  $("login").hidden = apps.ok; $("dash").hidden = !apps.ok;
  if (!apps.ok) return;
  $("list").replaceChildren(...apps.data.map(a => {
    const card = el("div", "", "card");
    card.append(el("h3", `${a.ref} · ${a.status}`), el("p", a.service.replaceAll("_", " ")),
      el("p", Object.entries(a.data).map(x => x.join(": ")).join(" | ")), ...a.warnings.map(w => el("div", w, "warning")));
    const note = el("input"); note.placeholder = "Remark to the applicant"; note.value = a.remark; card.append(note);
    ["Approved", "Returned for correction", "Rejected"].forEach(status => {
      const b = el("button", status);
      b.onclick = async () => { await post("/api/applications/" + a.ref, {status, remark: note.value}); load(); };
      card.append(b, " ");
    });
    return card;
  }));
  if (!apps.data.length) $("list").textContent = "No applications yet.";
  const trail = await api("/api/audit");
  $("log").replaceChildren(el("p", "Chain intact: " + trail.data.intact), ...trail.data.entries.map(x => el("div", x[0] + " " + x[1])));
}
$("login").onsubmit = async e => {
  e.preventDefault();
  const r = await post("/api/login", {password: e.target.elements.password.value});
  $("le").textContent = r.data.error || ""; e.target.reset(); load();
};
$("refresh").onclick = load;
$("logout").onclick = async () => { await post("/api/logout"); load(); };
route();
$("skip").onclick = () => $("main").focus();
document.querySelectorAll("[data-size]").forEach(b => b.onclick = () => document.documentElement.style.fontSize = b.dataset.size + "%");
