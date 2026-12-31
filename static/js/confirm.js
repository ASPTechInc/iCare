// SPDX-FileCopyrightText: 2026-2027 ASPTechnologies Incorporation
// SPDX-License-Identifier: MIT

// Asks before sending a form that has a data-confirm message, such as a delete button.
document.addEventListener("submit", (event) => {
  const message = event.target.dataset.confirm;
  if (message && !window.confirm(message)) event.preventDefault();
});
