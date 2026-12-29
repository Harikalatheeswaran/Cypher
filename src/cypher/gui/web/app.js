/* Cypher window logic.
   Page -> Python: window.pywebview.api.<method>(...) returns a Promise (gui/api.py).
   Python -> page: only window.cypher.dropped([...]) and window.cypher.askBeforeClosing().
   Text from the disk (file names, errors) is always placed with textContent, never parsed as HTML. */
(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const POLL_MS = 120;
  const TAPE_ROWS = 4;
  const HEADLINE_MS = 2400;
  const GLYPHS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/=#%&";
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  const state = {
    api: null,
    found: null, // what inspect() said about the chosen path
    mode: "encrypt",
    phase: "start", // start | ready | running | done
    acceptLarge: false,
    rows: [],
    fraction: 0,
    openAsked: 0,
    strengthAsked: 0, // the newest question to check_password; older answers are ignored
    rating: null,
    minLength: 8,
  };

  // ---- helpers ---------------------------------------------------------------------------------------------

  function el(tag, props = {}, ...children) {
    const node = Object.assign(document.createElement(tag), props);
    node.append(...children);
    return node;
  }

  async function call(name, ...args) {
    try {
      return (await state.api[name](...args)) || { ok: false, message: "Cypher did not answer." };
    } catch (err) {
      console.error(name, err);
      return { ok: false, message: `Something went wrong inside Cypher (${name}).` };
    }
  }

  const count = (n, word) => `${n.toLocaleString("en")} ${word}${n === 1 ? "" : "s"}`;
  const baseName = (path) => path.split(/[\\/]/).pop();
  const withoutEnc = (name) => name.replace(/\.enc$/i, "");
  const randomGlyph = () => GLYPHS[Math.floor(Math.random() * GLYPHS.length)];

  function size(bytes) {
    const units = ["bytes", "KB", "MB", "GB", "TB"];
    let unit = 0;
    while (bytes >= 1024 && unit < units.length - 1) { bytes /= 1024; unit += 1; }
    return `${unit && bytes < 100 ? bytes.toFixed(1) : Math.round(bytes)} ${units[unit]}`;
  }

  function duration(seconds) {
    const s = Math.ceil(seconds);
    if (s < 60) return count(s, "second");
    if (s < 3600) return `${Math.floor(s / 60)} min ${s % 60} s`;
    return `${Math.floor(s / 3600)} h ${Math.floor((s % 3600) / 60)} min`;
  }

  // ---- the headline deciphers itself once, when the window opens --------------------------------------------

  function decipherHeadline() {
    if (calm) return;
    const node = $("headline");
    const text = node.textContent;
    const started = performance.now();
    const step = (now) => {
      const solved = Math.floor(((now - started) / HEADLINE_MS) * text.length);
      if (solved >= text.length) { node.textContent = text; return; }
      const rest = [...text.slice(solved)].map((c) => (c === " " ? " " : randomGlyph())).join("");
      node.replaceChildren(text.slice(0, solved), el("span", { className: "scrambled", textContent: rest }));
      requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  // ---- the tape: file names turning into cipher text, or back -----------------------------------------------

  const tape = { plain: "", cipher: "", cols: 0 };

  function measureTape() {
    const probe = el("span", { textContent: "M".repeat(50) });
    $("tape").replaceChildren(probe);
    const width = probe.getBoundingClientRect().width / 50;
    tape.cols = width ? Math.max(10, Math.floor($("tape").clientWidth / width)) : 60;
  }

  function buildTape() {
    if (!state.found) return;
    measureTape();
    const length = tape.cols * TAPE_ROWS;
    // Letters outside ASCII are wider or narrower in a monospace font and would bend the columns.
    const names = state.found.modes[state.mode].files.map(([name]) => {
      const readable = state.mode === "decrypt" ? withoutEnc(baseName(name)) : baseName(name);
      return readable.replace(/[^\x20-\x7e]/g, "_");
    });
    let line = "";
    for (let i = 0; line.length < length; i += 1) line += `${names[i % names.length] || "empty"}  `;
    tape.plain = line.slice(0, length);
    tape.cipher = Array.from({ length }, randomGlyph).join("");
    drawTape(state.fraction);
  }

  function drawTape(fraction) {
    state.fraction = fraction;
    const length = tape.plain.length;
    const edge = Math.round(fraction * length);
    const moving = state.phase === "running" && !calm;
    // Only the characters at the edge flicker: that is where the work is happening.
    const from = moving ? Math.max(0, edge - 10) : edge;
    const flicker = Array.from({ length: edge - from }, randomGlyph).join("");
    const encrypting = state.mode === "encrypt";
    const cells = encrypting
      ? tape.cipher.slice(0, from) + flicker + tape.plain.slice(edge)
      : tape.plain.slice(0, from) + flicker + tape.cipher.slice(edge);
    const nodes = [];
    for (let row = 0; row < TAPE_ROWS; row += 1) {
      const start = row * tape.cols;
      const end = start + tape.cols;
      const split = Math.min(end, Math.max(start, edge));
      nodes.push(
        el("span", { className: encrypting ? "cipher" : "plain", textContent: cells.slice(start, split) }),
        el("span", { className: encrypting ? "plain" : "cipher", textContent: cells.slice(split, end) }),
        "\n",
      );
    }
    $("tape").replaceChildren(...nodes);
  }

  // ---- choosing something -----------------------------------------------------------------------------------

  function startMessage(text, isError = false) {
    $("start-message").textContent = text;
    $("start-message").classList.toggle("is-error", isError);
  }

  function goToStart() {
    state.phase = "start";
    state.found = null;
    $("work").hidden = true;
    $("start").hidden = false;
    $("path").value = "";
    startMessage("");
  }

  async function open(path) {
    if (!path || state.phase === "running") return;
    selectTab("vault");
    goToStart();
    $("path").value = path;
    startMessage("Looking at what is there...");
    const asked = (state.openAsked += 1);
    const found = await call("inspect", path);
    if (asked !== state.openAsked) return; // something else was opened while this one was being read
    if (!found.ok) { startMessage(found.message, true); return; }
    startMessage("");
    state.found = found;
    state.acceptLarge = false;
    showReady(found.suggested_mode);
  }

  async function choose(method) {
    const picked = await call(method);
    if (picked.ok) open(picked.path);
    else startMessage(picked.message, true);
  }

  // ---- ready: shows what will happen before it happens ------------------------------------------------------

  function notice(text, isError = false) {
    return el("li", { textContent: text, className: isError ? "is-error" : "" });
  }

  function showReady(mode) {
    const { found } = state;
    const plan = found.modes[mode];
    state.mode = mode;
    state.phase = "ready";
    $("start").hidden = true;
    $("work").hidden = false;
    $("setup").hidden = false;
    $("result").hidden = true;
    $("stop").hidden = true;
    $("failures").hidden = true;

    $("source-label").textContent = found.label;
    $("source-name").textContent = found.name;
    $("source-facts").textContent = found.kind === "folder" ? `${count(plan.count, "file")}, ${found.size}` : found.size;
    for (const input of document.querySelectorAll('input[name="mode"]')) input.checked = input.value === mode;
    document.querySelector('input[value="decrypt"]').disabled = found.modes.decrypt.count === 0;
    $("output-name").textContent = baseName(plan.output);
    $("verify-row").hidden = mode !== "encrypt";

    const notices = [];
    if (plan.problem) notices.push(notice(plan.problem, true));
    if (plan.already_encrypted) {
      notices.push(notice(`${count(plan.already_encrypted, "file")} here ${plan.already_encrypted === 1 ? "is" : "are"} already encrypted. Encrypting again means decrypting twice.`));
    }
    if (mode === "decrypt" && plan.left_out) {
      notices.push(notice(`${count(plan.left_out, "file")} here ${plan.left_out === 1 ? "is" : "are"} not encrypted and will be left out of the result.`));
    }
    if (mode === "decrypt" && found.from_notebook) notices.push(notice("Made with the notebook version. Its salt.txt was found."));
    if (found.skipped_links) notices.push(notice(`${count(found.skipped_links, "link")} to other places will be left out.`));
    if (found.unreadable) notices.push(notice(`${count(found.unreadable, "item")} cannot be read. The result will be marked incomplete.`, true));
    $("notices").replaceChildren(...notices);

    $("go").textContent = `${mode === "encrypt" ? "Encrypt" : "Decrypt"} ${found.name}`;
    $("go").disabled = Boolean(plan.problem);

    listFiles(plan);
    state.fraction = 0;
    $("progress").value = 0;
    $("percent").textContent = "0%";
    $("stats-text").textContent = "Not started";
    $("stats-time").textContent = "";
    $("current").textContent = "";
    buildTape();
  }

  function listFiles(plan) {
    state.rows = plan.files.map(([name, fileSize]) => el("li", {},
      el("span", { className: "name", textContent: name, title: name }),
      el("span", { className: "size", textContent: fileSize }),
      el("span", { className: "mark" }),
    ));
    const hidden = plan.count - plan.files.length;
    const more = hidden > 0 ? [el("li", { className: "more", textContent: `and ${count(hidden, "more file")}` })] : [];
    $("files").replaceChildren(...state.rows, ...more);
    $("files").dataset.mode = state.mode;
    $("files").scrollTop = 0;
  }

  // ---- questions before starting ----------------------------------------------------------------------------

  function begin() {
    if (state.mode === "encrypt" && state.found.is_large && !state.acceptLarge) {
      $("large-size").textContent = state.found.size;
      $("large-text").textContent = `${state.found.name} is larger than 500 MB. Encrypting it takes a while and needs another ${state.found.size} of disk space, because your original is kept.`;
      $("dlg-large").showModal();
      return;
    }
    askPassword();
  }

  function askPassword(message = "") {
    const encrypting = state.mode === "encrypt";
    $("password-title").textContent = encrypting ? `Choose a password for ${state.found.name}` : `Password for ${state.found.name}`;
    $("password-go").textContent = encrypting ? "Encrypt" : "Decrypt";
    $("new-password").hidden = !encrypting;
    $("password").value = $("confirm").value = "";
    $("weak-ok").checked = false;
    $("copy").textContent = "Copy";
    reveal(false);
    $("password-message").textContent = message;
    showStrength(null);
    $("dlg-password").showModal();
    $("password").focus();
  }

  function closePassword() {
    $("password").value = $("confirm").value = "";
    $("dlg-password").close();
  }

  function reveal(on) {
    $("password").type = $("confirm").type = on ? "text" : "password";
    $("reveal").textContent = on ? "Hide" : "Show";
    $("reveal").setAttribute("aria-pressed", String(on));
  }

  function showStrength(rating) {
    state.rating = rating;
    const score = rating ? rating.score : 0;
    $("strength").dataset.score = rating ? score : "none";
    [...document.querySelectorAll(".strength-bar i")].forEach((bar, i) => bar.classList.toggle("on", Boolean(rating) && i < Math.max(1, score)));
    if (rating) {
      $("strength-label").replaceChildren(el("b", { textContent: rating.label }), `. Guessed in ${rating.guess_time} at 10,000 tries per second.`);
    } else {
      $("strength-label").textContent = `Use at least ${state.minLength} characters. Several unusual words work well.`;
    }
    $("strength-advice").replaceChildren(...(rating ? rating.advice : []).map((text) => el("li", { textContent: text })));
    $("weak-row").hidden = !(rating && rating.weak && rating.long_enough);
    updatePasswordButton();
  }

  function updatePasswordButton() {
    const password = $("password").value;
    if (state.mode === "decrypt") { $("password-go").disabled = !password; return; }
    const { rating } = state;
    const same = password === $("confirm").value;
    const strongEnough = rating && rating.long_enough && (!rating.weak || $("weak-ok").checked);
    $("password-go").disabled = !(password && same && strongEnough);
    $("password-message").textContent = $("confirm").value && !same ? "The two passwords are different." : "";
  }

  async function passwordTyped() {
    if (state.mode === "decrypt") { $("password-message").textContent = ""; updatePasswordButton(); return; }
    const asked = (state.strengthAsked += 1);
    const password = $("password").value;
    state.rating = null; // the old rating says nothing about the new text
    updatePasswordButton();
    if (!password) { showStrength(null); return; }
    const rating = await call("check_password", password, state.found.name);
    if (asked === state.strengthAsked && rating.ok) showStrength(rating);
  }

  async function makePassword() {
    const made = await call("generate_password");
    if (!made.ok) return;
    $("password").value = $("confirm").value = made.password;
    reveal(true);
    $("copy").textContent = "Copy";
    passwordTyped();
  }

  async function copyPassword() {
    if (!$("password").value) return;
    try {
      await navigator.clipboard.writeText($("password").value);
      $("copy").textContent = "Copied";
    } catch (err) {
      console.warn("Clipboard refused", err);
      reveal(true);
      $("password").select();
      $("copy").textContent = "Press Ctrl+C";
    }
  }

  async function submitPassword(event) {
    event.preventDefault();
    if ($("password-go").disabled) return;
    $("password-go").disabled = true;
    const options = { accept_weak: $("weak-ok").checked, accept_large: state.acceptLarge };
    const started = await call("start", state.found.path, state.mode, $("password").value, options);
    if (!started.ok) {
      updatePasswordButton();
      $("password-message").textContent = started.message;
      return;
    }
    closePassword();
    watchJob();
  }

  // ---- running ---------------------------------------------------------------------------------------------

  async function watchJob() {
    state.phase = "running";
    $("setup").hidden = true;
    $("result").hidden = true;
    $("failures").hidden = true;
    $("stop").hidden = false;
    $("stop").disabled = false;
    $("stop").textContent = "Stop";
    $("theme").focus({ preventScroll: true });
    $("stop").focus({ preventScroll: true });
    let seen = 0;
    let missed = 0;
    for (;;) {
      const status = await call("job_status", seen);
      if (status.ok) {
        missed = 0;
        seen += status.events.length;
        showProgress(status);
        // A quick job can end with more events waiting than fit in one answer.
        if (status.state !== "running" && !status.events.length) { showResult(status); return; }
      } else if ((missed += 1) > 20) {
        showResult({ state: "failed", message: status.message, failures: [], output: "" });
        return;
      }
      await new Promise((resolve) => setTimeout(resolve, POLL_MS));
    }
  }

  function showProgress(status) {
    const fraction = status.bytes_total ? status.bytes_done / status.bytes_total : status.files_done / status.files_total;
    drawTape(Math.min(1, fraction));
    $("progress").value = fraction;
    $("percent").textContent = `${Math.floor(fraction * 100)}%`;
    if (status.phase === "key") {
      $("stats-text").textContent = "Turning your password into a key...";
    } else {
      const speed = status.bytes_per_second ? `, ${size(status.bytes_per_second)} per second` : "";
      $("stats-text").textContent = `${status.files_done.toLocaleString("en")} of ${count(status.files_total, "file")}${speed}`;
    }
    $("stats-time").textContent = status.state === "running" && status.seconds_left > 1 && status.seconds > 2
      ? `About ${duration(status.seconds_left)} left` : "";
    $("current").textContent = status.current;
    if (status.cancelling) { $("stop").disabled = true; $("stop").textContent = "Stopping..."; }

    for (const { index, ok } of status.events) {
      const row = state.rows[index];
      if (!row) continue;
      row.className = ok ? "is-ok" : "is-failed";
      row.querySelector(".mark").textContent = ok ? "Done" : "Failed";
      if (ok) {
        const name = row.querySelector(".name");
        const original = name.title;
        name.textContent = state.mode === "encrypt" ? `${original}.enc` : withoutEnc(original);
      }
    }
    for (const row of document.querySelectorAll(".files .is-now")) row.classList.remove("is-now");
    const now = status.state === "running" && status.phase === "files" ? state.rows[status.files_done] : null;
    if (now) {
      now.classList.add("is-now");
      now.scrollIntoView({ block: "nearest" });
    }
  }

  function showResult(status) {
    if (status.code === "wrong_password") {
      showReady(state.mode);
      askPassword(status.message);
      return;
    }
    state.phase = "done";
    drawTape(state.fraction); // stops the flicker
    $("stop").hidden = true;
    $("result").hidden = false;
    $("current").textContent = "";
    $("stats-time").textContent = status.seconds ? `Took ${duration(Math.max(1, status.seconds))}` : "";

    const encrypting = state.mode === "encrypt";
    const done = encrypting ? "Encrypted" : "Decrypted";
    const failed = status.failures.length;
    let title = done;
    let text = status.message;
    if (status.state === "cancelled") {
      title = "Stopped";
      text = status.output
        ? `${count(status.files_done, "file")} finished before you stopped. The result is not complete, so do not rely on it.`
        : "Nothing was saved.";
    } else if (status.state === "failed") {
      title = "Not finished";
      if (status.output) text += " What was finished so far is in a folder marked incomplete.";
    } else if (failed) {
      title = status.output ? "Finished with problems" : `Not ${done.toLowerCase()}`;
      text = status.output
        ? `${count(failed, "file")} could not be ${done.toLowerCase()}, so this result is not complete. Keep the ${encrypting ? "original" : "encrypted version"}.`
        : "Nothing was saved. The reason is shown with the file.";
    } else if (!text) {
      text = encrypting
        ? `${status.verified ? "Every file was checked and can be decrypted. " : ""}Your original is still where it was. Try decrypting once before you delete it.`
        : "The encrypted version is still where it was.";
    }
    $("result-title").textContent = title;
    $("result-text").textContent = text;
    $("result-path").textContent = status.output ? baseName(status.output) : "";
    $("result").className = `result ${status.complete ? "is-good" : status.state === "cancelled" ? "" : "is-bad"}`;
    $("show").hidden = !status.output;

    $("failures").hidden = !failed;
    $("failures-title").textContent = `${count(failed, "problem")}`;
    $("failures-list").replaceChildren(...status.failures.slice(0, 200).map((item) => el("li", {},
      el("b", { textContent: item.path }), item.reason)));
    (status.output ? $("show") : $("again")).focus({ preventScroll: true });
  }

  // ---- tabs, theme, drag and drop ---------------------------------------------------------------------------

  const TABS = ["vault", "how", "about"];

  function selectTab(name, focus = false) {
    for (const tab of TABS) {
      const button = $(`tab-${tab}`);
      button.setAttribute("aria-selected", String(tab === name));
      button.tabIndex = tab === name ? 0 : -1;
      $(`panel-${tab}`).hidden = tab !== name;
      if (focus && tab === name) button.focus();
    }
    if (name === "vault" && state.found) buildTape();
  }

  function applyTheme(name) {
    document.documentElement.dataset.theme = name;
    $("theme").value = name;
  }

  const anyDialogOpen = () => Boolean(document.querySelector("dialog[open]"));

  function wire() {
    TABS.forEach((name, i) => {
      $(`tab-${name}`).addEventListener("click", () => selectTab(name));
      $(`tab-${name}`).addEventListener("keydown", (event) => {
        const move = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
        if (move) selectTab(TABS[(i + move + TABS.length) % TABS.length], true);
      });
    });
    $("theme").addEventListener("change", () => { applyTheme($("theme").value); call("set_theme", $("theme").value); });
    $("verify").addEventListener("change", () => call("set_verify", $("verify").checked));

    $("choose-file").addEventListener("click", () => choose("choose_file"));
    $("choose-folder").addEventListener("click", () => choose("choose_folder"));
    $("path-form").addEventListener("submit", (event) => { event.preventDefault(); open($("path").value); });
    $("other").addEventListener("click", goToStart);
    $("again").addEventListener("click", goToStart);
    $("show").addEventListener("click", async () => {
      const shown = await call("show_result");
      if (!shown.ok) $("result-text").textContent = shown.message;
    });
    $("mode").addEventListener("change", (event) => showReady(event.target.value));
    $("go").addEventListener("click", begin);
    $("stop").addEventListener("click", () => {
      $("stop").disabled = true;
      $("stop").textContent = "Stopping...";
      call("cancel");
    });

    $("large-no").addEventListener("click", () => $("dlg-large").close());
    $("large-yes").addEventListener("click", () => { state.acceptLarge = true; $("dlg-large").close(); askPassword(); });

    $("password-form").addEventListener("submit", submitPassword);
    $("password-cancel").addEventListener("click", closePassword);
    $("dlg-password").addEventListener("cancel", () => { $("password").value = $("confirm").value = ""; });
    $("password").addEventListener("input", passwordTyped);
    $("confirm").addEventListener("input", updatePasswordButton);
    $("weak-ok").addEventListener("change", updatePasswordButton);
    $("reveal").addEventListener("click", () => reveal($("password").type === "password"));
    $("generate").addEventListener("click", makePassword);
    $("copy").addEventListener("click", copyPassword);

    $("close-no").addEventListener("click", () => $("dlg-close").close());
    $("close-yes").addEventListener("click", () => { $("close-yes").disabled = true; call("stop_and_close"); });

    // Without preventDefault, dropping a file would make the window navigate to it.
    let depth = 0;
    const dragging = (on) => document.body.classList.toggle("is-dragging", on && state.phase !== "running" && !anyDialogOpen());
    window.addEventListener("dragenter", (event) => { event.preventDefault(); depth += 1; dragging(true); });
    window.addEventListener("dragover", (event) => event.preventDefault());
    window.addEventListener("dragleave", () => { depth -= 1; if (depth <= 0) { depth = 0; dragging(false); } });
    window.addEventListener("drop", (event) => { event.preventDefault(); depth = 0; dragging(false); });

    let resizing = 0;
    window.addEventListener("resize", () => {
      clearTimeout(resizing);
      resizing = setTimeout(() => { if (!$("work").hidden) buildTape(); }, 100);
    });
  }

  window.cypher = {
    dropped(paths) {
      if (state.phase === "running" || anyDialogOpen()) return;
      if (paths.length === 1) { open(paths[0]); return; }
      goToStart();
      startMessage(paths.length
        ? "Drop one file or folder at a time. To encrypt several files together, put them in a folder."
        : "Cypher could not read that. Use the buttons, or paste the path.", true);
    },
    askBeforeClosing() {
      if (!$("dlg-close").open) $("dlg-close").showModal();
    },
  };

  let ready = false;
  async function init() {
    if (ready) return;
    ready = true;
    state.api = window.pywebview.api;
    const boot = await call("bootstrap");
    applyTheme(boot.theme || "dark");
    if (boot.ok) {
      state.minLength = boot.min_length;
      $("version").textContent = boot.version;
      $("verify").checked = boot.verify;
    }
    decipherHeadline();
    if (boot.first_path) open(boot.first_path);
  }

  wire();
  if (window.pywebview && window.pywebview.api && window.pywebview.api.bootstrap) init();
  else window.addEventListener("pywebviewready", init);
  setTimeout(() => { if (!document.documentElement.dataset.theme) applyTheme("dark"); }, 1500);
})();
