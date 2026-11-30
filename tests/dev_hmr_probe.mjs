// Observe an edit to a disposable source copy; never edit or reload from CDP.
import { writeFile } from "node:fs/promises";
import assert from "node:assert/strict";

const [port, origin, readyFile] = process.argv.slice(2);
const pages = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
const page = pages.find((entry) => entry.type === "page");
assert.ok(page, "No disposable browser page");
const socket = new WebSocket(page.webSocketDebuggerUrl);
const pending = new Map();
let sequence = 0;
const timeout = setTimeout(() => {
  console.error("HMR probe timed out waiting for the copied source edit");
  process.exit(1);
}, 110_000);
try {
  await new Promise((resolve, reject) => {
    socket.addEventListener("open", resolve, { once: true });
    socket.addEventListener("error", reject, { once: true });
  });
  socket.addEventListener("message", ({ data }) => {
    const message = JSON.parse(data);
    const request = pending.get(message.id);
    if (!request) return;
    pending.delete(message.id);
    if (message.error) request.reject(new Error(message.error.message));
    else request.resolve(message.result);
  });
  function send(method, params = {}) {
    return new Promise((resolve, reject) => {
      const id = ++sequence;
      pending.set(id, { resolve, reject });
      socket.send(JSON.stringify({ id, method, params }));
    });
  }
  async function waitForMarker(expected) {
    const deadline = Date.now() + 45_000;
    while (Date.now() < deadline) {
      const result = await send("Runtime.evaluate", {
        returnByValue: true,
        expression: `({marker: document.querySelector('[data-foodie-hmr]')?.getAttribute('data-foodie-hmr'),
          text: document.querySelector('[data-foodie-hmr]')?.textContent,
          timeOrigin: performance.timeOrigin, path: location.pathname})`,
      });
      const value = result.result.value;
      if (value?.marker === expected && value.text === expected) return { ...value, pageId: page.id };
      await new Promise((resolve) => setTimeout(resolve, 100));
    }
    throw new Error(`Copied login marker did not become ${expected} within 45 seconds`);
  }
  await send("Page.enable");
  await send("Runtime.enable");
  // This is the only navigation. The host changes the copied file after readyFile.
  await send("Page.navigate", { url: `${origin}/login` });
  const initial = await waitForMarker("v1");
  assert.equal(initial.path, "/login");
  await writeFile(readyFile, JSON.stringify(initial), { flag: "wx", mode: 0o600 });
  const updated = await waitForMarker("v2");
  assert.equal(updated.path, initial.path);
  assert.equal(updated.timeOrigin, initial.timeOrigin, "Page reloaded instead of hot-updating");
  console.log(JSON.stringify(updated));
} finally {
  clearTimeout(timeout);
  socket.close();
}
