/**
 * Profile settings page controller: language, birthdate, notification preferences,
 * and account deletion confirmation flow.
 *
 * The server is authoritative. Every mutation shows pending feedback, a confirmed result, or an
 * error. Only validation/authorization rejections (which happen before any write) restore the
 * previous value; transport errors, 5xx and malformed responses may hide a committed change, so
 * they are reconciled with a read, or reported as unknown and the affected controls stay disabled.
 *
 * Classic script (loaded with `defer` after `/static/app.js`).
 */
(() => {
  'use strict';

  /** HTTP statuses that the endpoints guarantee are returned before any mutation. */
  const DEFINITE_REJECTIONS = new Set([401, 403, 404, 422]);

  /**
   * Read a localized string from `data-i18n-*` attributes on `.settings-page`.
   *
   * @param {Element} page - The `.settings-page` root element.
   * @param {string} key - Attribute suffix after `data-i18n-`.
   * @param {string} fallback - Fallback text if attribute is missing.
   * @returns {string} Localized string or fallback.
   */
  function getI18n(page, key, fallback) {
    return page.getAttribute(`data-i18n-${key}`) || fallback;
  }

  /**
   * Read a JSON body, resolving to `null` when it is missing or malformed.
   *
   * @param {Response} resp - Fetch response object.
   * @returns {Promise<any>} Parsed body or null.
   */
  async function readJson(resp) {
    try {
      return await resp.json();
    } catch (_err) {
      return null;
    }
  }

  /**
   * Pick a safe message for a rejected request: the server's localized validation detail for
   * 422 responses, otherwise the localized fallback (never raw server text).
   *
   * @param {Response} resp - Failed response.
   * @param {string} fallback - Localized fallback message.
   * @returns {Promise<string>} Message to display.
   */
  async function readErrorDetail(resp, fallback) {
    if (resp.status === 422) {
      const body = await readJson(resp);
      if (body && typeof body.detail === 'string' && body.detail.trim()) {
        return body.detail;
      }
    }
    return fallback;
  }

  /**
   * Send an authenticated JSON request with a CSRF token header.
   *
   * @param {string} url - Target API endpoint.
   * @param {string} method - HTTP method.
   * @param {Record<string, unknown>} body - JSON-serializable request payload.
   * @returns {Promise<Response>} Fetch response promise.
   */
  async function settingsFetch(url, method, body) {
    const token = typeof window.prepareCsrf === 'function' ? await window.prepareCsrf() : '';
    const headers = { 'Content-Type': 'application/json' };
    if (token) {
      headers['X-CSRF-Token'] = token;
    }
    return fetch(url, {
      method,
      credentials: 'same-origin',
      headers,
      body: JSON.stringify(body),
    });
  }

  /**
   * Send a request, resolving to `null` on a transport failure.
   *
   * @param {string} url - Target API endpoint.
   * @param {string} method - HTTP method.
   * @param {Record<string, unknown>} body - Request payload.
   * @returns {Promise<Response | null>} Response, or null if the request was lost.
   */
  async function trySend(url, method, body) {
    try {
      return await settingsFetch(url, method, body);
    } catch (_err) {
      return null;
    }
  }

  /**
   * Fetch authoritative JSON with a GET request; resolves to `null` if unavailable.
   *
   * @param {string} url - Endpoint to read.
   * @returns {Promise<any>} Parsed body or null.
   */
  async function readState(url) {
    try {
      const resp = await fetch(url, { credentials: 'same-origin' });
      return resp.ok ? await readJson(resp) : null;
    } catch (_err) {
      return null;
    }
  }

  /**
   * Whether a failed response is guaranteed to have happened before any change.
   *
   * @param {Response | null} resp - Response, or null on transport failure.
   * @returns {boolean} True for a definite pre-mutation rejection.
   */
  function isDefiniteRejection(resp) {
    return resp !== null && DEFINITE_REJECTIONS.has(resp.status);
  }

  /**
   * @typedef {{label: string, action: () => void}} FeedbackAction
   *
   * @typedef {object} SettingsUi
   * @property {(key: string, fallback: string) => string} text
   * @property {(id: string) => HTMLElement | null} byId
   * @property {(id: string, message: string, kind: 'success' | 'error' | '',
   *   action?: FeedbackAction | null) => void} setFeedback
   * @property {(id: string, on: boolean, label?: string) => void} setPending
   * @property {(id: string, same: boolean) => void} reportChecked
   * @property {() => FeedbackAction} reloadAction
   */

  /**
   * Create the message and localization helpers shared by all sections.
   *
   * @param {Element} page - The `.settings-page` root element.
   * @returns {SettingsUi} Helpers bound to the page.
   */
  function createUi(page) {
    const text = (key, fallback) => getI18n(page, key, fallback);
    const byId = (id) => document.getElementById(id);

    /**
     * Show a result message in a live feedback region, optionally with a retry button.
     *
     * @param {string} id - Feedback element id.
     * @param {string} message - Message text.
     * @param {'success' | 'error' | ''} kind - Visual/semantic kind.
     * @param {FeedbackAction | null} [action] - Optional action button.
     * @returns {void}
     */
    function setFeedback(id, message, kind, action = null) {
      const el = byId(id);
      if (!el) {
        return;
      }
      el.textContent = message;
      el.classList.toggle('is-error', kind === 'error');
      el.classList.toggle('is-success', kind === 'success');
      page.querySelectorAll(`[data-retry-for="${id}"]`).forEach((node) => node.remove());
      if (action) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'retry-btn';
        btn.dataset.retryFor = id;
        btn.textContent = action.label;
        btn.addEventListener('click', action.action);
        el.after(btn);
      }
    }

    /**
     * Show or hide the "saving" note for a feedback region (kept separate from the result).
     *
     * @param {string} id - Feedback element id the note belongs to.
     * @param {boolean} on - Whether work is pending.
     * @param {string} [label] - Pending message text.
     * @returns {void}
     */
    function setPending(id, on, label = text('saving', 'Saving…')) {
      const feedback = byId(id);
      if (!feedback) {
        return;
      }
      let note = byId(`${id}-pending`);
      if (!note) {
        note = document.createElement('p');
        note.id = `${id}-pending`;
        note.className = 'pending-note';
        note.setAttribute('role', 'status');
        feedback.after(note);
      }
      note.hidden = !on;
      note.textContent = on ? label : '';
      feedback.closest('section')?.setAttribute('aria-busy', on ? 'true' : 'false');
    }

    /**
     * Report what a re-check found: the requested value is stored, or it was not saved.
     *
     * @param {string} id - Feedback element id.
     * @param {boolean} same - Whether the stored value equals the requested one.
     * @returns {void}
     */
    function reportChecked(id, same) {
      setFeedback(
        id,
        same
          ? text('confirmed-after-error', 'The new value was checked and is in effect.')
          : text('not-saved-after-error', 'Not saved. The value is unchanged.'),
        same ? 'success' : 'error'
      );
    }

    const reloadAction = () => ({
      label: text('reload', 'Reload page'),
      action: () => window.location.reload(),
    });

    return { text, byId, setFeedback, setPending, reportChecked, reloadAction };
  }

  // ---- Shared change sequence ----------------------------------------------------------------

  /**
   * Runs a task under a section's concurrency rule.
   *
   * @typedef {(task: () => (Promise<void> | void)) => Promise<void>} Lock
   *
   * One user change of a setting.
   *
   * @typedef {object} ChangeSpec
   * @property {string} feedbackId - Feedback region of the change.
   * @property {Lock} lock - Used by both the submission and every retry.
   * @property {() => void} [begin] - Disable controls before sending (not called on retry).
   * @property {() => Promise<Response | null>} send - Send the change; null if it was lost.
   * @property {(resp: Response) => (boolean | Promise<boolean>)} accept - Handle a 2xx response;
   *   false means it carries no usable data and the value must be re-checked.
   * @property {(resp: Response) => Promise<void>} reject - Handle a definite rejection.
   * @property {() => Promise<any>} read - Stored state, or null if it cannot be confirmed.
   * @property {() => void} lockUnknown - Lock what must stay disabled while unconfirmed.
   * @property {(data: any, isRetry: boolean) => void} resolve - Apply and report the read state.
   */

  /**
   * Build the common sequence: send, classify the outcome, re-check by reading, offer retry.
   * A retry only reads; it never sends the change again.
   *
   * @param {SettingsUi} ui - Page helpers.
   * @param {ChangeSpec} spec - Section-specific parts of the change.
   * @returns {() => Promise<void>} Submit the change once.
   */
  function createChange(ui, spec) {
    const id = spec.feedbackId;

    async function pending(task) {
      ui.setPending(id, true);
      try {
        await task();
      } finally {
        ui.setPending(id, false);
      }
    }

    async function recheck(isRetry) {
      const data = await spec.read();
      if (!data) {
        spec.lockUnknown();
        ui.setFeedback(
          id,
          ui.text('unknown-state', 'Could not confirm the current value.'),
          'error',
          {
            label: ui.text('retry', 'Retry'),
            action: () => spec.lock(() => pending(() => recheck(true))),
          }
        );
        return;
      }
      spec.resolve(data, isRetry);
    }

    return () =>
      spec.lock(() => {
        spec.begin?.();
        ui.setFeedback(id, '', '');
        return pending(async () => {
          const resp = await spec.send();
          if (resp && resp.ok) {
            if (await spec.accept(resp)) {
              return;
            }
          } else if (isDefiniteRejection(resp)) {
            await spec.reject(resp);
            return;
          }
          await recheck(false);
        });
      });
  }

  /**
   * Create a lock that runs one task at a time and ignores calls made while it is busy.
   *
   * @returns {Lock} The lock.
   */
  function singleFlight() {
    let busy = false;
    return async (task) => {
      if (busy) {
        return;
      }
      busy = true;
      try {
        await task();
      } finally {
        busy = false;
      }
    };
  }

  // ---- Link between global notifications and wishlist overrides ------------------------------

  /**
   * @typedef {object} NotificationLink
   * @property {(category: string) => Lock} lockFor
   * @property {(category: string) => Element[]} categoryControls
   * @property {(controls: Element[]) => void} markUnknown
   * @property {(input: HTMLInputElement) => void} syncGlobalText
   * @property {(input: HTMLInputElement, enabled: boolean) => void} setGlobalValue
   * @property {(category: string, globalEnabled: boolean) => void} deriveInheritedBadges
   * @property {(summary: object, category: string) => void} applyWishlistSummary
   * @property {(data: object, category: string) => void} applyCategoryFromPreferences
   */

  /**
   * Create the state shared by global toggles and wishlist overrides of one category.
   *
   * @param {Element} page - The `.settings-page` root element.
   * @param {SettingsUi} ui - Page helpers.
   * @returns {NotificationLink} Shared locking and value application.
   */
  function createNotificationLink(page, ui) {
    const { text, byId } = ui;
    /** @type {Map<string, number>} */
    const busy = new Map();
    /** @type {Map<string, Promise<unknown>>} */
    const queues = new Map();

    /**
     * Controls that carry a category's effective value (global toggle and list overrides).
     *
     * @param {string} category - Notification category.
     * @returns {Element[]} Matching controls.
     */
    function categoryControls(category) {
      return Array.from(
        page.querySelectorAll(
          `[data-global-category="${category}"], ` +
            `[data-wishlist-override][data-category="${category}"]`
        )
      );
    }

    function refreshDisabled(category) {
      const locked = (busy.get(category) || 0) > 0;
      for (const el of categoryControls(category)) {
        el.disabled = locked || el.dataset.unknown === '1';
        if (el.matches('[data-global-category]')) {
          if (locked) el.setAttribute('aria-busy', 'true'); else el.removeAttribute('aria-busy');
        }
      }
    }

    function changeBusy(category, delta) {
      busy.set(category, Math.max(0, (busy.get(category) || 0) + delta));
      refreshDisabled(category);
    }

    /**
     * Serialize mutations per category so an older response cannot overwrite a newer value.
     *
     * @param {string} category - Notification category.
     * @param {() => Promise<void>} task - Work to run after earlier tasks finish.
     * @returns {Promise<void>}
     */
    function exclusive(category, task) {
      const previous = queues.get(category) || Promise.resolve();
      const next = previous.then(task, task);
      queues.set(
        category,
        next.catch(() => undefined)
      );
      return next;
    }

    /**
     * Queue per category; the category's controls are disabled while a task runs.
     *
     * @param {string} category - Notification category.
     * @returns {Lock} The category lock.
     */
    function lockFor(category) {
      return (task) =>
        exclusive(category, async () => {
          changeBusy(category, 1);
          try {
            await task();
          } finally {
            changeBusy(category, -1);
          }
        });
    }

    function stateLabel(enabled) {
      return enabled ? text('state-enabled', 'Enabled') : text('state-disabled', 'Disabled');
    }

    function syncGlobalText(input) {
      const category = input.getAttribute('data-global-category');
      const label = byId(`state-${category}`);
      if (label) {
        label.textContent = stateLabel(input.checked);
      }
    }

    function setGlobalValue(input, enabled) {
      input.checked = enabled;
      input.dataset.confirmed = String(enabled);
      syncGlobalText(input);
    }

    function setOverrideValue(select, override) {
      const value = override === null || override === undefined ? 'inherit' : String(override);
      select.value = value;
      select.dataset.confirmed = value;
    }

    function setBadge(wishlistId, category, enabled) {
      const badge = page.querySelector(`[data-effective-for="${wishlistId}-${category}"] strong`);
      if (badge) {
        badge.textContent = stateLabel(Boolean(enabled));
      }
    }

    /** Apply a wishlist summary (overrides + effective) for one category. */
    function applyWishlistSummary(summary, category) {
      const select = page.querySelector(
        `[data-wishlist-override][data-wishlist-id="${summary.id}"][data-category="${category}"]`
      );
      if (select && summary.overrides) {
        setOverrideValue(select, summary.overrides[category]);
      }
      if (summary.effective && summary.effective[category]) {
        setBadge(summary.id, category, summary.effective[category].enabled);
      }
    }

    /** Apply a full preferences response for one category; clears its unknown flags. */
    function applyCategoryFromPreferences(data, category) {
      const input = page.querySelector(`input[data-global-category="${category}"]`);
      const value = data.global_notifications && data.global_notifications[category];
      if (input && typeof value === 'boolean') {
        setGlobalValue(input, value);
      }
      for (const summary of data.wishlists || []) {
        applyWishlistSummary(summary, category);
      }
      for (const el of categoryControls(category)) {
        delete el.dataset.unknown;
      }
    }

    /** Derive inherited badges from confirmed global and override values. */
    function deriveInheritedBadges(category, globalEnabled) {
      for (const select of page.querySelectorAll(
        `[data-wishlist-override][data-category="${category}"]`
      )) {
        if (select.dataset.confirmed === 'inherit') {
          setBadge(select.getAttribute('data-wishlist-id'), category, globalEnabled);
        }
      }
    }

    function markUnknown(controls) {
      for (const el of controls) {
        el.dataset.unknown = '1';
      }
    }

    return {
      lockFor,
      categoryControls,
      markUnknown,
      syncGlobalText,
      setGlobalValue,
      deriveInheritedBadges,
      applyWishlistSummary,
      applyCategoryFromPreferences,
    };
  }

  // ---- Global notifications (including birthday reminders) -----------------------------------

  /**
   * Wire the global notification toggles.
   *
   * @param {Element} page - The `.settings-page` root element.
   * @param {SettingsUi} ui - Page helpers.
   * @param {NotificationLink} link - State shared with wishlist overrides.
   * @returns {void}
   */
  function initGlobalNotifications(page, ui, link) {
    const { text, setFeedback, reportChecked } = ui;

    /**
     * Run one global preference change.
     *
     * @param {HTMLInputElement} input - Toggle that changed.
     * @returns {Promise<void>}
     */
    function updateGlobalNotification(input) {
      const category = input.getAttribute('data-global-category') || '';
      const feedbackId =
        input.getAttribute('data-feedback-target') || 'global-notifications-feedback';
      // Captured now: an earlier queued change may rewrite the control before this one runs.
      const desired = input.checked;
      link.syncGlobalText(input);
      const storedValue = (data) =>
        data && data.global_notifications && data.global_notifications[category];

      return createChange(ui, {
        feedbackId,
        lock: link.lockFor(category),
        send: () =>
          trySend('/api/profile/notifications/global', 'PUT', {
            settings: { [category]: desired },
          }),
        accept: async (resp) => {
          const saved = storedValue(await readJson(resp));
          if (typeof saved !== 'boolean') {
            return false;
          }
          link.setGlobalValue(input, saved);
          link.deriveInheritedBadges(category, saved);
          setFeedback(feedbackId, text('saved', 'Saved'), 'success');
          return true;
        },
        reject: async (resp) => {
          link.setGlobalValue(input, input.dataset.confirmed === 'true');
          const detail = await readErrorDetail(resp, text('rejected', 'Not saved.'));
          setFeedback(feedbackId, detail, 'error');
        },
        read: async () => {
          const data = await readState('/api/profile/preferences');
          return typeof storedValue(data) === 'boolean' ? data : null;
        },
        lockUnknown: () => link.markUnknown(link.categoryControls(category)),
        resolve: (data) => {
          link.applyCategoryFromPreferences(data, category);
          reportChecked(feedbackId, storedValue(data) === desired);
        },
      })();
    }

    for (const input of page.querySelectorAll('input[data-global-category]')) {
      input.dataset.confirmed = String(input.checked);
      link.syncGlobalText(input);
    }
    page.addEventListener('change', (evt) => {
      const target = evt.target;
      if (target instanceof HTMLInputElement && target.hasAttribute('data-global-category')) {
        updateGlobalNotification(target);
      }
    });
  }

  // ---- Wishlist overrides --------------------------------------------------------------------

  /**
   * Wire the per-wishlist override selects.
   *
   * @param {Element} page - The `.settings-page` root element.
   * @param {SettingsUi} ui - Page helpers.
   * @param {NotificationLink} link - State shared with global toggles.
   * @returns {void}
   */
  function initWishlistOverrides(page, ui, link) {
    const { text, setFeedback, reportChecked } = ui;
    const feedbackId = 'wishlist-notifications-feedback';

    /**
     * Run one per-wishlist override change.
     *
     * @param {HTMLSelectElement} select - Override select that changed.
     * @returns {Promise<void>}
     */
    function updateWishlistOverride(select) {
      const wishlistId = select.getAttribute('data-wishlist-id') || '';
      const category = select.getAttribute('data-category') || '';
      // Captured now: an earlier queued change may rewrite the control before this one runs.
      const desired = select.value;
      const url = `/api/profile/notifications/wishlists/${wishlistId}`;
      const value = desired === 'inherit' ? null : desired === 'true';
      const hasOverride = (summary) =>
        Boolean(summary && summary.overrides && summary.overrides[category] !== undefined);
      const apply = (summary) =>
        link.applyWishlistSummary({ ...summary, id: wishlistId }, category);

      return createChange(ui, {
        feedbackId,
        lock: link.lockFor(category),
        send: () => trySend(url, 'PUT', { overrides: { [category]: value } }),
        accept: async (resp) => {
          const summary = await readJson(resp);
          if (!hasOverride(summary)) {
            return false;
          }
          apply(summary);
          setFeedback(feedbackId, text('saved', 'Saved'), 'success');
          return true;
        },
        reject: async (resp) => {
          select.value = select.dataset.confirmed || 'inherit';
          const detail = await readErrorDetail(resp, text('rejected', 'Not saved.'));
          setFeedback(feedbackId, detail, 'error');
        },
        read: async () => {
          const summary = await readState(url);
          return hasOverride(summary) ? summary : null;
        },
        lockUnknown: () => link.markUnknown([select]),
        resolve: (summary) => {
          apply(summary);
          delete select.dataset.unknown;
          reportChecked(feedbackId, select.dataset.confirmed === desired);
        },
      })();
    }

    for (const select of page.querySelectorAll('select[data-wishlist-override]')) {
      select.dataset.confirmed = select.value;
    }
    page.addEventListener('change', (evt) => {
      const target = evt.target;
      if (target instanceof HTMLSelectElement && target.hasAttribute('data-wishlist-override')) {
        updateWishlistOverride(target);
      }
    });
  }

  // ---- Birthdate -----------------------------------------------------------------------------

  /**
   * Wire the birthdate form and its clear button.
   *
   * @param {SettingsUi} ui - Page helpers.
   * @returns {void}
   */
  function initBirthdate(ui) {
    const { text, byId, setFeedback, reportChecked } = ui;
    const dayInput = /** @type {HTMLInputElement | null} */ (byId('birth-day'));
    const monthInput = /** @type {HTMLInputElement | null} */ (byId('birth-month'));
    const yearInput = /** @type {HTMLInputElement | null} */ (byId('birth-year'));
    const saveBirthBtn = /** @type {HTMLButtonElement | null} */ (
      document.querySelector('#birthdate-form button[type="submit"]')
    );
    const clearBirthBtn = /** @type {HTMLButtonElement | null} */ (byId('birthdate-clear-btn'));
    const lock = singleFlight();

    function setBirthdateDisabled(disabled) {
      for (const btn of [saveBirthBtn, clearBirthBtn]) {
        if (btn) {
          btn.disabled = disabled;
        }
      }
    }

    function formatBirthdate(date) {
      if (!date || !date.day || !date.month) {
        return text('birthdate-empty', 'Not set');
      }
      const base = `${String(date.day).padStart(2, '0')}.${String(date.month).padStart(2, '0')}`;
      return date.year ? `${base}.${date.year}` : base;
    }

    /** Show the confirmed birthdate; fill the form only when `fillForm` is set. */
    function applyBirthdate(date, fillForm) {
      const current = byId('birthdate-current');
      if (current) {
        current.textContent = formatBirthdate(date);
      }
      const source = byId('birthdate-source-label');
      if (source && date.source) {
        source.textContent =
          date.source === 'explicit'
            ? text('birthdate-source-explicit', '')
            : text('birthdate-source-auto', '');
      }
      if (fillForm && dayInput && monthInput && yearInput) {
        dayInput.value = date.day ? String(date.day) : '';
        monthInput.value = date.month ? String(date.month) : '';
        yearInput.value = date.year ? String(date.year) : '';
      }
    }

    function sameBirthdate(stored, desired) {
      if (desired.clear) {
        return !stored.day && !stored.month && !stored.year;
      }
      return (
        stored.day === desired.day &&
        stored.month === desired.month &&
        (stored.year || null) === (desired.year || null)
      );
    }

    /**
     * Send a birthdate save or clear request and report a confirmed result.
     *
     * @param {Record<string, unknown>} desired - Request payload (`{clear: true}` or date).
     * @returns {Promise<void>}
     */
    function sendBirthdate(desired) {
      return createChange(ui, {
        feedbackId: 'birthdate-feedback',
        lock,
        begin: () => setBirthdateDisabled(true),
        send: () => trySend('/api/profile/birthdate', 'PATCH', desired),
        accept: async (resp) => {
          const date = await readJson(resp);
          if (!date || typeof date !== 'object' || !('day' in date)) {
            return false;
          }
          applyBirthdate(date, Boolean(desired.clear));
          setFeedback('birthdate-feedback', text('saved', 'Saved'), 'success');
          setBirthdateDisabled(false);
          return true;
        },
        reject: async (resp) => {
          // Show the localized fallback at once, then upgrade to the server's detail.
          const fallback = text('invalid-birthdate', 'Invalid birthdate');
          setFeedback('birthdate-feedback', fallback, 'error');
          setBirthdateDisabled(false);
          setFeedback('birthdate-feedback', await readErrorDetail(resp, fallback), 'error');
        },
        read: async () => {
          const data = await readState('/api/profile/preferences');
          return data && data.birthdate ? data.birthdate : null;
        },
        lockUnknown: () => setBirthdateDisabled(true),
        resolve: (stored) => {
          const same = sameBirthdate(stored, desired);
          applyBirthdate(stored, same);
          setBirthdateDisabled(false);
          reportChecked('birthdate-feedback', same);
        },
      })();
    }

    function submitBirthdate(evt) {
      evt.preventDefault();
      if (!dayInput || !monthInput || !yearInput) {
        return;
      }
      const yearRaw = yearInput.value.trim();
      sendBirthdate({
        day: parseInt(dayInput.value, 10),
        month: parseInt(monthInput.value, 10),
        year: yearRaw ? parseInt(yearRaw, 10) : null,
      });
    }

    const birthdateForm = byId('birthdate-form');
    if (birthdateForm) {
      birthdateForm.addEventListener('submit', submitBirthdate);
    }
    if (clearBirthBtn) {
      clearBirthBtn.addEventListener('click', () => {
        sendBirthdate({ clear: true });
      });
    }
  }

  // ---- Locale --------------------------------------------------------------------------------

  /**
   * Wire the language buttons.
   *
   * @param {Element} page - The `.settings-page` root element.
   * @param {SettingsUi} ui - Page helpers.
   * @returns {void}
   */
  function initLocale(page, ui) {
    const { text, setFeedback, reportChecked, reloadAction } = ui;
    const localeButtons = Array.from(page.querySelectorAll('.locale-option'));
    const pageLocale = document.documentElement.lang;
    const lock = singleFlight();

    function setLocaleDisabled(disabled) {
      for (const btn of localeButtons) {
        btn.disabled = disabled;
      }
    }

    function showPressedLocale(locale) {
      for (const btn of localeButtons) {
        const active = btn.getAttribute('data-locale') === locale;
        btn.setAttribute('aria-pressed', active ? 'true' : 'false');
        btn.classList.toggle('is-active', active);
      }
    }

    /**
     * Report the stored locale. A retry reloads when it differs from the page; the first
     * re-check only offers a reload.
     *
     * @param {string} stored - Locale read from the server.
     * @param {string} target - Requested locale.
     * @param {boolean} isRetry - Whether the person asked for this re-check.
     * @returns {void}
     */
    function resolveLocale(stored, target, isRetry) {
      if (isRetry && stored !== pageLocale) {
        window.location.reload();
        return;
      }
      setLocaleDisabled(false);
      showPressedLocale(stored);
      if (stored !== pageLocale) {
        setFeedback(
          'locale-feedback',
          text('locale-reload-needed', 'Reload the page to apply the language.'),
          'success',
          reloadAction()
        );
      } else if (stored === target) {
        const message = text('refreshed', 'The current value was checked.');
        setFeedback('locale-feedback', message, 'success');
      } else {
        reportChecked('locale-feedback', false);
      }
    }

    function changeLocale(target) {
      return createChange(ui, {
        feedbackId: 'locale-feedback',
        lock,
        begin: () => setLocaleDisabled(true),
        send: () =>
          trySend(
            page.querySelector('[data-locale-endpoint]')?.getAttribute('data-locale-endpoint') ||
              '/api/profile/locale',
            'PATCH',
            { locale: target }
          ),
        // Any success applies the language by reloading; the body is not needed.
        accept: () => {
          window.location.reload();
          return true;
        },
        reject: async (resp) => {
          setLocaleDisabled(false);
          const detail = await readErrorDetail(resp, text('locale-error', 'Not saved.'));
          setFeedback('locale-feedback', detail, 'error');
        },
        read: async () => {
          const data = await readState('/api/profile/preferences');
          return data && data.locale ? data.locale : null;
        },
        lockUnknown: () => setLocaleDisabled(true),
        resolve: (stored, isRetry) => resolveLocale(stored, target, isRetry),
      })();
    }

    for (const btn of localeButtons) {
      btn.addEventListener('click', () => {
        const target = btn.getAttribute('data-locale');
        if (target) {
          changeLocale(target);
        }
      });
    }
  }

  // ---- Account deletion ----------------------------------------------------------------------

  /**
   * Wire the account deletion flow. It never retries or re-checks automatically.
   *
   * @param {SettingsUi} ui - Page helpers.
   * @returns {void}
   */
  function initDeletion(ui) {
    const { text, byId, setFeedback, setPending, reloadAction } = ui;

    const startDeleteBtn = /** @type {HTMLButtonElement | null} */ (
      byId('delete-account-start-btn')
    );
    const confirmDeleteBtn = /** @type {HTMLButtonElement | null} */ (
      byId('delete-account-confirm-btn')
    );
    const cancelDeleteBtn = /** @type {HTMLButtonElement | null} */ (
      byId('delete-account-cancel-btn')
    );
    const deletePanel = byId('delete-account-confirm-panel');
    let deletionBusy = false;

    async function openDeletionPreview() {
      if (deletionBusy || !startDeleteBtn || !deletePanel) {
        return;
      }
      deletionBusy = true;
      startDeleteBtn.disabled = true;
      setFeedback('delete-account-feedback', '', '');
      setPending('delete-account-feedback', true);
      try {
        const data = await readState('/api/profile/deletion-preview');
        if (!data) {
          startDeleteBtn.disabled = false;
          setFeedback(
            'delete-account-feedback',
            text('delete-preview-failed', 'Could not load the deletion summary.'),
            'error'
          );
          return;
        }
        const counts = [
          ['impact-personal', data.personal_lists_count],
          ['impact-transferred', data.collaborative_transferred_count],
          ['impact-collab-deleted', data.collaborative_deleted_count],
          ['impact-reservations', data.reservations_count],
        ];
        for (const [id, count] of counts) {
          const el = byId(id);
          if (el) {
            el.textContent = String(count || 0);
          }
        }
        deletePanel.hidden = false;
        if (cancelDeleteBtn) {
          cancelDeleteBtn.focus();
        }
      } finally {
        setPending('delete-account-feedback', false);
        deletionBusy = false;
      }
    }

    function cancelDeletionPreview() {
      if (deletionBusy) {
        return;
      }
      if (deletePanel) {
        deletePanel.hidden = true;
      }
      if (startDeleteBtn) {
        startDeleteBtn.disabled = false;
        startDeleteBtn.focus();
      }
      setFeedback('delete-account-feedback', '', '');
    }

    async function confirmAccountDeletion() {
      if (deletionBusy || !confirmDeleteBtn || !cancelDeleteBtn) {
        return;
      }
      deletionBusy = true;
      confirmDeleteBtn.disabled = true;
      cancelDeleteBtn.disabled = true;
      setFeedback('delete-account-feedback', '', '');
      setPending('delete-account-feedback', true, text('deleting', 'Deleting…'));
      try {
        // Never retried automatically: the person must explicitly confirm again.
        const resp = await trySend('/api/profile/delete', 'POST', { confirm: true });
        if (resp && resp.ok) {
          const entry = byId('delete-account-entry');
          if (deletePanel) {
            deletePanel.hidden = true;
          }
          if (entry) {
            entry.hidden = true;
          }
          setFeedback(
            'delete-account-feedback',
            text('delete-completed', 'Account deleted'),
            'success'
          );
        } else if (isDefiniteRejection(resp)) {
          confirmDeleteBtn.disabled = false;
          cancelDeleteBtn.disabled = false;
          const detail = await readErrorDetail(
            resp,
            text('delete-failed', 'Account deletion failed')
          );
          setFeedback('delete-account-feedback', detail, 'error');
        } else {
          setFeedback(
            'delete-account-feedback',
            text('delete-unknown', 'The result of deletion is unknown. Reload the page.'),
            'error',
            reloadAction()
          );
        }
      } finally {
        setPending('delete-account-feedback', false);
        deletionBusy = false;
      }
    }

    if (startDeleteBtn) {
      startDeleteBtn.addEventListener('click', openDeletionPreview);
    }
    if (confirmDeleteBtn) {
      confirmDeleteBtn.addEventListener('click', confirmAccountDeletion);
    }
    if (cancelDeleteBtn) {
      cancelDeleteBtn.addEventListener('click', cancelDeletionPreview);
    }
  }

  /**
   * Create the settings controller bound to one page root.
   *
   * @param {Element} page - The `.settings-page` root element.
   * @returns {void}
   */
  function initController(page) {
    const ui = createUi(page);
    const link = createNotificationLink(page, ui);
    initGlobalNotifications(page, ui, link);
    initWishlistOverrides(page, ui, link);
    initBirthdate(ui);
    initLocale(page, ui);
    initDeletion(ui);
  }

  /**
   * Attach DOM event listeners for the settings page.
   *
   * @returns {void}
   */
  function initSettingsPage() {
    const page = document.querySelector('.settings-page');
    if (page) {
      initController(page);
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initSettingsPage);
  } else {
    initSettingsPage();
  }
})();
