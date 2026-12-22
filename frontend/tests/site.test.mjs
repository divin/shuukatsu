import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";

const publicDir = new URL("../public/", import.meta.url);

test("Zola generates the shuukatsu pages, Kohaku styles, and scripts", async () => {
  const [statusHtml, settingsHtml, css, kohakuCss, themeScript] = await Promise.all([
    readFile(new URL("status/index.html", publicDir), "utf8"),
    readFile(new URL("settings/index.html", publicDir), "utf8"),
    readFile(new URL("main.css", publicDir), "utf8"),
    readFile(new URL("kohaku/kohaku.css", publicDir), "utf8"),
    readFile(new URL("scripts/theme-switch.js", publicDir), "utf8"),
  ]);

  // The entry script talks to the backend API.
  const mainScript = await readFile(new URL("scripts/main.mjs", publicDir), "utf8");
  assert.match(mainScript, /\/api\/status/);
  assert.match(mainScript, /\/api\/settings/);
  assert.match(mainScript, /\/api\/test-smtp/);
  assert.match(mainScript, /\/api\/trigger/);
  assert.match(mainScript, /\/api\/attachments/);
  assert.match(mainScript, /recipient_id=/);
  assert.match(mainScript, /newRecipientId\(\)/);
  // randomUUID is secure-context only; a plain-HTTP fallback must exist.
  assert.match(mainScript, /Math\.random/);
  // The save button gives immediate feedback where the user is looking.
  assert.match(mainScript, /Saving…/);
  assert.match(mainScript, /Saved ✓/);

  // Status page: skeleton, canonical theme switcher, and the test buttons.
  assert.match(statusHtml, /<html lang="en" data-theme="dusk">/);
  assert.match(statusHtml, /<title>shuukatsu — Status<\/title>/);
  assert.match(statusHtml, /class="skip-link"/);
  assert.match(statusHtml, /href="\/main\.css"/);
  assert.match(statusHtml, /href="\/kohaku\/kohaku\.css"/);
  assert.match(statusHtml, /class="theme-field"/);
  assert.match(statusHtml, /select class="theme-switch" data-set-theme/);
  assert.match(statusHtml, /id="status-state"/);
  assert.match(statusHtml, /id="test-smtp"/);
  assert.match(statusHtml, /id="trigger-now"/);
  assert.match(statusHtml, /class="button button--ghost button--danger"/);
  // Exactly one head and one pre-paint theme-restore snippet.
  assert.equal((statusHtml.match(/<head>/g) ?? []).length, 1);
  assert.equal((statusHtml.match(/kohaku-theme"/g) ?? []).length, 1);

  // Settings page: the full configuration form.
  assert.match(settingsHtml, /<title>shuukatsu — Settings<\/title>/);
  assert.match(settingsHtml, /id="settings-form"/);
  assert.match(settingsHtml, /id="base-url"/);
  assert.match(settingsHtml, /id="smtp-host"/);
  assert.match(settingsHtml, /id="checkin-recipient"/);
  assert.match(settingsHtml, /id="recipient-cards"/);
  assert.match(settingsHtml, /id="add-recipient"/);
  assert.match(settingsHtml, /id="smtp-from"/);
  assert.match(settingsHtml, /id="save-settings"/);

  // Theme CSS carries the tokens and canonical components; main.css is
  // app-only rules on top.
  assert.match(kohakuCss, /html\[data-theme=paper\]/);
  assert.match(kohakuCss, /html\[data-theme=dusk\]/);
  assert.match(kohakuCss, /html\[data-theme=coal\]/);
  assert.match(kohakuCss, /\.button--primary/);
  assert.match(kohakuCss, /\.button--danger/);
  assert.match(css, /\.status-grid/);

  // Theme switcher ships as-is from kohaku.
  assert.match(themeScript, /kohaku-theme/);
});
