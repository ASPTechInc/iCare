// SPDX-FileCopyrightText: 2026-2027 ASPTechnologies Incorporation
// SPDX-License-Identifier: MIT

// Light, dark or the device's own theme. The choice stays in this browser and is never sent to the
// server. Loaded in <head> without "defer", so that pages do not flash white before turning dark.
(() => {
  const KEY = "icare-theme";
  const device = window.matchMedia("(prefers-color-scheme: dark)");

  const saved = () => {
    try {
      const choice = localStorage.getItem(KEY);
      return choice === "light" || choice === "dark" ? choice : "system";
    } catch {
      return "system"; // storage is blocked in this browser
    }
  };
  const show = (choice) => {
    const dark = choice === "dark" || (choice === "system" && device.matches);
    document.documentElement.dataset.bsTheme = dark ? "dark" : "light";
  };

  show(saved());
  device.addEventListener("change", () => show(saved()));

  document.addEventListener("DOMContentLoaded", () => {
    for (const input of document.querySelectorAll('input[name="theme"]')) {
      input.checked = input.value === saved();
      input.addEventListener("change", () => {
        try {
          localStorage.setItem(KEY, input.value);
        } catch {
          // the theme still changes, for this page only
        }
        show(input.value);
      });
    }
  });
})();
