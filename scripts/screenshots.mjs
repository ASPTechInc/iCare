// SPDX-FileCopyrightText: 2026-2027 ASPTechnologies Incorporation
// SPDX-License-Identifier: MIT

// Takes the screenshots of the README and the store listing: npm run screenshots
//
// It runs the website with a made-up hospital (scripts/example_hospital.py), so the real database is not
// used. The old pictures are replaced only if every new one was taken. Needs Node.js 22, Chrome or Chromium,
// pdftoppm (from Poppler) and the packages in requirement.txt.
//
// Set CHROME to the path of the browser if it is not found.
import { execFileSync, spawn } from "node:child_process";
import { copyFileSync, mkdirSync, mkdtempSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";

const PROJECT = fileURLToPath(new URL("..", import.meta.url));
const SHOTS = join(PROJECT, "assets/screenshots");
const STORE = join(PROJECT, "fastlane/metadata/android/en-GB/images/phoneScreenshots");
const DESKTOP = { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false };
const PHONE = { width: 360, height: 808, deviceScaleFactor: 3, mobile: true };

// Each picture: who is logged in, the address and the heading to scroll to, if any
const PAGES = {
  home: [null, "/"],
  "about-us": [null, "/aboutus"],
  "contact-us": [null, "/contactus"],
  "doctor-signup": [null, "/doctorsignup"],
  "admin-dashboard": ["admin", "/admin-dashboard"],
  "admin-doctors": ["admin", "/admin-view-doctor"],
  "admin-patients": ["admin", "/admin-view-patient"],
  "admin-approvals": ["admin", "/admin-approve-doctor"],
  "admin-appointments": ["admin", "/admin-view-appointment"],
  "admin-discharge": ["admin", "/discharge-patient/2"],
  "admin-reschedule": ["admin", "/update-appointment/1"],
  currency: ["admin", "/settings", "Currency"],
  exchange: ["admin", "/settings", "Exchange records with other systems"],
  backup: ["admin", "/settings", "Backup"],
  updates: ["admin", "/settings", "Updates"],
  "doctor-dashboard": ["doctor", "/doctor-dashboard"],
  "doctor-patients": ["doctor", "/doctor-view-patient"],
  "doctor-appointments": ["doctor", "/doctor-view-appointment"],
  "doctor-discharged": ["doctor", "/doctor-view-discharge-patient"],
  "patient-dashboard": ["patient", "/patient-dashboard"],
  "patient-booking": ["patient", "/patient-book-appointment"],
  "patient-doctors": ["patient", "/patient-view-doctor"],
  "patient-appointments": ["patient", "/patient-view-appointment"],
  "patient-discharge": ["patient", "/patient-discharge"],
  "my-account": ["patient", "/my-account"],
  "change-password": ["patient", "/my-account/password"],
  settings: ["patient", "/settings"],
  "whats-new": ["patient", "/whats-new"],
  "privacy-policy": ["patient", "/privacy-policy"],
  "free-software": ["patient", "/free-software"],
};
// The README shows only these in the dark theme
const DARK = [
  "home",
  "admin-dashboard",
  "admin-patients",
  "doctor-dashboard",
  "patient-dashboard",
  "patient-discharge",
  "settings",
  "whats-new",
];
// The store shows these at the size of a phone, in this order
const PHONE_PAGES = [
  ["home", "light"],
  ["patient-dashboard", "light"],
  ["patient-booking", "light"],
  ["doctor-dashboard", "dark"],
  ["settings", "light"],
];

const cleanUp = [];
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

function findBrowser() {
  if (process.env.CHROME) return process.env.CHROME;
  for (const name of ["google-chrome", "chromium", "chromium-browser"]) {
    try {
      return execFileSync("which", [name], { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim();
    } catch {
      // try the next one
    }
  }
  throw new Error("Chrome or Chromium was not found. Set CHROME to its path.");
}

/** Starts the example hospital and returns what it prints: the port, sessions and invoice. */
function startWebsite(folder) {
  const child = spawn("sh", ["scripts/python.sh", "scripts/example_hospital.py", folder], {
    cwd: PROJECT,
    stdio: ["pipe", "pipe", "inherit"],
  });
  cleanUp.push(() => child.stdin.end());
  return new Promise((resolve, reject) => {
    createInterface({ input: child.stdout }).once("line", line => resolve(JSON.parse(line)));
    child.on("exit", () => reject(new Error("The website did not start.")));
  });
}

/** Opens a browser without a window and returns a function that sends it commands. */
async function startBrowser() {
  const path = findBrowser();
  // The snap version of Chromium can only write to its folder
  const parent = path.startsWith("/snap/") ? join(homedir(), "snap/chromium/common") : tmpdir();
  const profile = mkdtempSync(join(parent, "icare-screenshots-"));
  const child = spawn(
    path,
    ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${profile}`, "--no-first-run", "about:blank"],
    { stdio: ["ignore", "ignore", "pipe"], env: { ...process.env, LANG: "en_GB.UTF-8", LANGUAGE: "en_GB" } },
  );
  const exited = new Promise(resolve => child.on("exit", resolve));
  const port = await new Promise((resolve, reject) => {
    let log = "";
    child.stderr.on("data", data => {
      log += data;
      const match = log.match(/DevTools listening on ws:\/\/[^:]+:(\d+)/);
      if (match) resolve(match[1]);
    });
    child.on("exit", () => reject(new Error(`The browser stopped: ${log}`)));
  });
  const targets = await (await fetch(`http://127.0.0.1:${port}/json`)).json();
  const socket = new WebSocket(targets.find(target => target.type === "page").webSocketDebuggerUrl);
  await new Promise(resolve => (socket.onopen = resolve));

  const waiting = new Map();
  let last = 0;
  socket.onmessage = ({ data }) => {
    const { id, result, error } = JSON.parse(data);
    if (!id) return;
    const { resolve, reject } = waiting.get(id);
    waiting.delete(id);
    if (error) reject(new Error(error.message));
    else resolve(result);
  };
  const send = (method, params = {}) =>
    new Promise((resolve, reject) => {
      waiting.set(++last, { resolve, reject });
      socket.send(JSON.stringify({ id: last, method, params }));
    });
  cleanUp.push(async () => {
    // Ask it to close, so that its helper processes stop writing to the profile too
    await Promise.race([send("Browser.close").catch(() => child.kill()), sleep(3000)]);
    await Promise.race([exited, sleep(3000)]);
    rmSync(profile, { recursive: true, force: true, maxRetries: 10, retryDelay: 250 });
  });
  return send;
}

async function takePictures(folder) {
  const [website, send] = await Promise.all([startWebsite(folder), startBrowser()]);
  const address = `http://127.0.0.1:${website.port}`;
  await send("Emulation.setScrollbarsHidden", { hidden: true });

  const run = async expression => {
    const answer = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
    if (answer.exceptionDetails) throw new Error(answer.exceptionDetails.exception?.description);
    return answer.result.value;
  };

  async function picture(name, theme, screen, target) {
    const [user, path, heading] = PAGES[name];
    await send("Emulation.setDeviceMetricsOverride", screen);
    await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value: theme }] });
    await send("Network.clearBrowserCookies");
    if (user) {
      await send("Network.setCookie", { name: website.cookie, value: website.sessions[user], url: address });
    }
    await send("Page.navigate", { url: address + path });
    for (let i = 0; ; i++) {
      if (await run(`location.href !== "about:blank" && document.readyState === "complete"`).catch(() => false)) break;
      if (i > 100) throw new Error(`${path} did not load.`);
      await sleep(50);
    }
    // A wrong address or session would otherwise give a picture of another page
    const shown = await run("location.pathname");
    if (shown !== path) throw new Error(`${path} led to ${shown}.`);
    await run("document.fonts.ready.then(() => true)");
    if (heading) {
      const found = await run(`(() => {
        const places = [...document.querySelectorAll("h1, h2, h3, h4, h5, h6, .card-header, .panel-heading")];
        const place = places.find(element => element.textContent.trim() === ${JSON.stringify(heading)});
        place?.scrollIntoView({ block: "start", behavior: "instant" });
        scrollBy({ top: -70, behavior: "instant" });
        return Boolean(place);
      })()`);
      if (!found) throw new Error(`"${heading}" is not on ${path}.`);
    }
    await sleep(300);
    const { data } = await send("Page.captureScreenshot", { format: "png" });
    mkdirSync(dirname(target), { recursive: true });
    writeFileSync(target, Buffer.from(data, "base64"));
    console.log(target.slice(folder.length + 1));
  }

  const shots = join(folder, "shots");
  for (const name of Object.keys(PAGES)) {
    await picture(name, "light", DESKTOP, join(shots, `light-theme/${name}-screen-light.png`));
  }
  for (const name of DARK) await picture(name, "dark", DESKTOP, join(shots, `dark-theme/${name}-screen-dark.png`));
  for (const [i, [name, theme]] of PHONE_PAGES.entries()) {
    await picture(name, theme, PHONE, join(folder, `store/${i + 1}.png`));
  }
  copyFileSync(website.invoice, join(shots, "light-theme/invoice-screen-light.png"));
}

/** Copies every file in one folder over those in another. */
function replace(from, to) {
  for (const entry of readdirSync(from, { withFileTypes: true, recursive: true })) {
    if (!entry.isFile()) continue;
    const source = join(entry.parentPath, entry.name);
    const target = join(to, source.slice(from.length + 1));
    mkdirSync(dirname(target), { recursive: true });
    copyFileSync(source, target);
  }
}

const folder = mkdtempSync(join(tmpdir(), "icare-hospital-"));
cleanUp.push(() => rmSync(folder, { recursive: true, force: true, maxRetries: 10, retryDelay: 250 }));
try {
  await takePictures(folder);
  replace(join(folder, "shots"), SHOTS);
  replace(join(folder, "store"), STORE);
  console.log("Done. Check the pictures in assets/screenshots and fastlane.");
} catch (error) {
  console.error(`No picture was changed. ${error.message}`);
  process.exitCode = 1;
} finally {
  // The folder goes last, after the programs that use it
  for (const step of cleanUp.reverse()) await step();
}
process.exit();
