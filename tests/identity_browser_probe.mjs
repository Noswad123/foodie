// Read a disposable local login page through Chromium's loopback-only CDP port.
const [port, origin, mode] = process.argv.slice(2);
const pages = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
const page = pages.find((entry) => entry.type === "page");
if (!page) throw new Error("No disposable browser page");
const socket = new WebSocket(page.webSocketDebuggerUrl);
await new Promise((resolve, reject) => {
  socket.addEventListener("open", resolve, { once: true });
  socket.addEventListener("error", reject, { once: true });
});
let sequence = 0;
const pending = new Map();
socket.addEventListener("message", ({ data }) => {
  const message = JSON.parse(data);
  const promise = pending.get(message.id);
  if (!promise) return;
  pending.delete(message.id);
  if (message.error) promise.reject(new Error(message.error.message));
  else promise.resolve(message.result);
});
function send(method, params = {}) {
  return new Promise((resolve, reject) => {
    const id = ++sequence;
    pending.set(id, { resolve, reject });
    socket.send(JSON.stringify({ id, method, params }));
  });
}
await send("Page.enable");
await send("Runtime.enable");
await send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 900, deviceScaleFactor: 1, mobile: false });
await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value: mode }] });
await send("Page.navigate", { url: `${origin}/login` });
let result;
const expectedBackground = mode === "dark" ? "rgb(11, 29, 39)" : "rgb(255, 248, 234)";
for (let attempt = 0; attempt < 100; attempt++) {
  await new Promise((resolve) => setTimeout(resolve, 200));
  const value = await send("Runtime.evaluate", {
    returnByValue: true,
    expression: `(() => {
      const app = document.querySelector('.v-application');
      const logo = document.querySelector('.app-wordmark img');
      return {
        title: document.title,
        appClass: app?.className || '',
        background: app ? getComputedStyle(app).backgroundColor : '',
        logo: logo?.getAttribute('src') || '',
        logoLoaded: Boolean(logo?.complete && logo.naturalWidth > 0),
        logoWidth: logo?.getBoundingClientRect().width || 0,
        logoSurface: logo?.closest('.v-toolbar') ? getComputedStyle(logo.closest('.v-toolbar')).backgroundColor : '',
        sourceLink: Boolean(document.querySelector('a[href="/foodie-source.tar.gz"]')),
        headings: [...document.querySelectorAll('h1,h2')].map((element) => element.textContent.trim())
      };
    })()`,
  });
  result = value.result.value;
  // SPA markup and images can arrive before the async stylesheet. Wait for the
  // asserted theme as well; otherwise a healthy page can be sampled transparent.
  if (result.logoLoaded && result.sourceLink && result.title.includes("Foodie")
    && result.background === expectedBackground && result.logoSurface === "rgb(20, 44, 56)") break;
}
const authenticated = await send("Runtime.evaluate", {
  awaitPromise: true,
  returnByValue: true,
  expression: `(async () => {
    const response = await fetch('/api/auth/token', {
      method: 'POST', credentials: 'include',
      body: new URLSearchParams({username: 'changeme@example.com', password: 'MyPassword'})
    });
    return response.status;
  })()`,
});
result.fixtureLoginStatus = authenticated.result.value;
await send("Page.navigate", { url: `${origin}/g/home` });
for (let attempt = 0; attempt < 100; attempt++) {
  await new Promise((resolve) => setTimeout(resolve, 200));
  const header = await send("Runtime.evaluate", {
    returnByValue: true,
    expression: `(() => {
      const image = document.querySelector('.v-app-bar .app-wordmark img');
      return {loaded: Boolean(image?.complete && image.naturalWidth), src: image?.getAttribute('src') || ''};
    })()`,
  });
  result.desktopHeader = header.result.value;
  if (result.desktopHeader.loaded) break;
}
await send("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
for (let attempt = 0; attempt < 50; attempt++) {
  await new Promise((resolve) => setTimeout(resolve, 200));
  const header = await send("Runtime.evaluate", {
    returnByValue: true,
    expression: `(() => {
      const image = document.querySelector('.v-app-bar img[alt="Foodie"]');
      return {loaded: Boolean(image?.complete && image.naturalWidth), src: image?.getAttribute('src') || ''};
    })()`,
  });
  result.mobileHeader = header.result.value;
  if (result.mobileHeader.loaded && result.mobileHeader.src.includes('foodie-icon.svg')) break;
}
socket.close();
console.log(JSON.stringify(result));
