// shuukatsu frontend entry point.
//
// Wires the status page (live state, test SMTP, trigger now) and the
// settings page (prefill, save, attachments) to the backend API.

const statusState = document.getElementById("status-state");
const settingsForm = document.getElementById("settings-form");

if (statusState) {
  initStatusPage();
}
if (settingsForm) {
  initSettingsPage();
}

// --- shared helpers --------------------------------------------------------

function formatDate(value) {
  if (!value) {
    return "—";
  }
  const date = new Date(value);
  const pad = (n) => String(n).padStart(2, "0");
  const day = pad(date.getDate());
  const month = pad(date.getMonth() + 1);
  const hours = pad(date.getHours());
  const minutes = pad(date.getMinutes());
  return `${day}-${month}-${date.getFullYear()} ${hours}:${minutes}`;
}

async function fetchJson(url, options) {
  const response = await fetch(url, options);
  let body = null;
  try {
    body = await response.json();
  } catch {
    // Non-JSON responses (e.g. a redirect to /login) leave body null.
  }
  return { ok: response.ok, status: response.status, body };
}

// --- status page -----------------------------------------------------------

async function initStatusPage() {
  const { ok, body } = await fetchJson("/api/status");
  if (!ok || !body) {
    document.getElementById("status-state").textContent = "unavailable";
    return;
  }
  document.getElementById("status-state").textContent = body.state;
  document.getElementById("status-next-checkin").textContent =
    formatDate(body.next_checkin);
  document.getElementById("status-deadline").textContent =
    formatDate(body.deadline);
  document.getElementById("status-last-event").textContent =
    body.last_event ?? "—";

  document.getElementById("test-smtp").addEventListener("click", async () => {
    showActionsResult("Sending test email…", false);
    const { ok, body } = await fetchJson("/api/test-smtp", {
      method: "POST",
    });
    if (ok) {
      showActionsResult("Test email sent to your check-in address.", false);
    } else {
      showActionsResult(
        `SMTP test failed: ${body?.detail ?? "unknown error"}`,
        true,
      );
    }
  });

  document.getElementById("trigger-now").addEventListener("click", async () => {
    if (!confirm("Send the package email to all recipients right now?")) {
      return;
    }
    showActionsResult("Sending package…", false);
    const { ok, body } = await fetchJson("/api/trigger", { method: "POST" });
    if (ok) {
      showActionsResult(
        "Package sent. The schedule is now triggered; re-arm it with the link in the package email.",
        false,
      );
      initStatusPage();
    } else {
      showActionsResult(
        `Trigger failed: ${body?.detail ?? "unknown error"}`,
        true,
      );
    }
  });
}

function showActionsResult(message, isError) {
  const result = document.getElementById("actions-result");
  if (!result) {
    return;
  }
  result.textContent = message;
  result.classList.toggle("alert--error", isError);
  result.hidden = false;
}

// --- settings page ---------------------------------------------------------

async function initSettingsPage() {
  const { ok, body } = await fetchJson("/api/settings");
  if (ok && body) {
    fillForm(body);
  }
  document.getElementById("save-settings").addEventListener("click", () => {
    saveSettings();
  });
  document
    .getElementById("package-attachments")
    .addEventListener("change", uploadAttachments);
  listAttachments();
}

function fillForm(settings) {
  const set = (id, value) => {
    const input = document.getElementById(id);
    if (input) {
      input.value = value ?? "";
    }
  };
  set("base-url", settings.base_url);
  set("smtp-host", settings.smtp?.host);
  set("smtp-port", settings.smtp?.port ?? "");
  set("smtp-username", settings.smtp?.username);
  set("smtp-password", settings.smtp?.password);
  set("smtp-from", settings.smtp?.from_address);
  set("checkin-recipient", settings.check_in?.recipient);
  set("check-interval", settings.check_in?.interval_days ?? "");
  set("deadline-window", settings.check_in?.deadline_window_days ?? "");
  set("pause-days", settings.check_in?.pause_days ?? "");
  set("package-recipients", (settings.package?.recipients ?? []).join(", "));
  set("package-subject", settings.package?.subject);
  set("package-body", settings.package?.body);
}

function settingsFromForm() {
  const value = (name) =>
    document.querySelector(`[name="${name}"]`)?.value.trim() ?? "";
  return {
    base_url: value("base_url"),
    smtp: {
      host: value("smtp_host"),
      port: Number(value("smtp_port")) || 587,
      username: value("smtp_username"),
      password: value("smtp_password"),
      from_address: value("smtp_from") || value("smtp_username"),
    },
    check_in: {
      recipient: value("checkin_recipient"),
      interval_days: Number(value("check_interval_days")) || 30,
      deadline_window_days:
        Number(value("deadline_window_days")) || 60,
      pause_days: Number(value("pause_days")) || 30,
    },
    package: {
      recipients: value("package_recipients")
        .split(",")
        .map((part) => part.trim())
        .filter(Boolean),
      subject: value("package_subject"),
      body: value("package_body"),
    },
  };
}

function saveErrorMessage(body, status) {
  // Two error shapes: our "missing fields" object and FastAPI's
  // pydantic validation array (e.g. a port out of range).
  const detail = body?.detail;
  if (detail?.missing) {
    return `Missing: ${detail.missing.join(", ")}`;
  }
  if (Array.isArray(detail) && detail.length > 0) {
    return detail
      .map((error) => {
        const field = (error.loc ?? []).slice(1).join(".");
        return field ? `${field}: ${error.msg}` : error.msg;
      })
      .join("; ");
  }
  return `Save failed (status ${status}).`;
}

async function saveSettings() {
  const button = document.getElementById("save-settings");
  if (button.disabled) {
    return; // a save is already running
  }
  const originalLabel = button.textContent;
  button.disabled = true;
  button.textContent = "Saving…";

  const result = document.getElementById("settings-result");
  result.hidden = true;
  const { ok, body, status } = await fetchJson("/api/settings", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(settingsFromForm()),
  });
  button.disabled = false;
  if (ok) {
    button.textContent = "Saved ✓";
    setTimeout(() => {
      button.textContent = originalLabel;
    }, 2000);
    result.textContent = "Settings saved.";
    result.classList.remove("alert--error");
  } else {
    button.textContent = originalLabel;
    result.textContent = saveErrorMessage(body, status);
    result.classList.add("alert--error");
  }
  result.hidden = false;
}

async function uploadAttachments(event) {
  const files = event.target.files;
  if (!files || files.length === 0) {
    return;
  }
  const form = new FormData();
  for (const file of files) {
    form.append("files", file);
  }
  const { ok, body } = await fetchJson("/api/attachments", {
    method: "POST",
    body: form,
  });
  event.target.value = "";
  if (!ok) {
    showSettingsResult(
      `Upload failed: ${body?.detail ?? "unknown error"}`,
      true,
    );
  }
  listAttachments();
}

async function listAttachments() {
  const { ok, body } = await fetchJson("/api/attachments");
  const list = document.getElementById("attachment-list");
  if (!list) {
    return;
  }
  list.textContent = "";
  if (!ok || !Array.isArray(body)) {
    return;
  }
  for (const attachment of body) {
    const item = document.createElement("li");
    item.className = "attachment-item";

    const label = document.createElement("span");
    label.textContent = `${attachment.name} (${formatBytes(attachment.size)})`;

    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "button button--ghost";
    remove.textContent = "Remove";
    remove.addEventListener("click", () => removeAttachment(attachment.name));

    item.append(label, remove);
    list.append(item);
  }
}

async function removeAttachment(name) {
  await fetchJson(`/api/attachments/${encodeURIComponent(name)}`, {
    method: "DELETE",
  });
  listAttachments();
}

function formatBytes(bytes) {
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  return `${(bytes / 1024).toFixed(1)} KB`;
}

function showSettingsResult(message, isError) {
  const result = document.getElementById("settings-result");
  if (!result) {
    return;
  }
  result.textContent = message;
  result.classList.toggle("alert--error", isError);
  result.hidden = false;
}
