const said = document.getElementById("said"), on = document.getElementById("on"), off = document.getElementById("off");
const tell = (path, sub) => { const { endpoint, keys } = sub.toJSON(); return fetch(path, { method: "POST", body: new URLSearchParams({ endpoint, ...keys }) }); };
on.onclick = async () => {
  if (!window.pushManager) { said.textContent = "Not available here. On iPhone: Share, Add to Home Screen, then open it from the Home Screen."; return; }
  try {
    const sub = await window.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: on.dataset.key }); // the first thing in the tap: Safari asks for permission here
    const r = await tell("/push/on", sub);
    said.textContent = r.ok ? "Notifications are on for this device." : "Home refused: " + await r.text();
  } catch (e) { said.textContent = `Not turned on: ${e.name}`; }
};
off.onclick = async () => {
  try {
    const sub = await window.pushManager?.getSubscription();
    if (sub) { await tell("/push/off", sub); await sub.unsubscribe(); }
    said.textContent = "Notifications are off for this device.";
  } catch (e) { said.textContent = `Not turned off: ${e.name}`; }
};
