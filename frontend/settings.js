/** Settings modal: LLM config + hosting / player join links. */

import {
  getHostingSettings,
  getLlmSettings,
  putHostingSettings,
  putLlmSettings,
} from "./api.js";
import { bindBackdropDismiss } from "./modalDismiss.js";

/** DeepSeek V4 Flash — different catalog ids per provider. */
const DEEPSEEK_V4_FLASH = {
  openrouter: "deepseek/deepseek-v4-flash",
  featherless: "deepseek-ai/DeepSeek-V4-Flash",
};

function normalizeModelId(value) {
  return String(value || "")
    .trim()
    .toLowerCase();
}

function mapDeepSeekV4FlashModel(currentModel, nextProvider) {
  const current = normalizeModelId(currentModel);
  const openrouterId = normalizeModelId(DEEPSEEK_V4_FLASH.openrouter);
  const featherlessId = normalizeModelId(DEEPSEEK_V4_FLASH.featherless);
  if (current !== openrouterId && current !== featherlessId) {
    return null;
  }
  return DEEPSEEK_V4_FLASH[nextProvider] || null;
}

export function initSettings({ showToastFn, onSettingsAppliedFn }) {
  const backdrop = document.getElementById("settings-backdrop");
  const openBtn = document.getElementById("open-settings");
  const closeBtn = document.getElementById("settings-close");
  const providerSelect = document.getElementById("settings-provider");
  const apiKeyInput = document.getElementById("settings-api-key");
  const apiKeyLabel = document.getElementById("settings-api-key-label");
  const keyStatus = document.getElementById("settings-key-status");
  const modelInput = document.getElementById("settings-model");
  const maxTokensInput = document.getElementById("settings-max-input-tokens");
  const warningPercentInput = document.getElementById("settings-input-warning-percent");
  const concurrentLlmInput = document.getElementById("settings-concurrent-llm");
  const llmSaveBtn = document.getElementById("settings-llm-save");
  const seatTtlInput = document.getElementById("settings-seat-ttl-hours");
  const seatTtlHint = document.getElementById("settings-seat-ttl-hint");
  const listenStatus = document.getElementById("settings-listen-status");
  const remoteHint = document.getElementById("settings-remote-hint");
  const hostingSaveBtn = document.getElementById("settings-hosting-save");
  const errorEl = document.getElementById("settings-error");

  let settingsDefaults = null;

  if (!backdrop || !openBtn) return;

  function setError(message) {
    if (errorEl) errorEl.textContent = message || "";
  }

  function syncProviderHints(provider, defaults) {
    const isFeatherless = provider === "featherless";
    if (apiKeyLabel) {
      apiKeyLabel.textContent = isFeatherless ? "Featherless API key" : "OpenRouter API key";
    }
    if (apiKeyInput) {
      apiKeyInput.placeholder = isFeatherless ? "featherless key" : "sk-or-...";
    }
    if (modelInput) {
      const d = defaults || settingsDefaults;
      modelInput.placeholder = isFeatherless
        ? d?.featherless_model || DEEPSEEK_V4_FLASH.featherless
        : d?.openrouter_model || DEEPSEEK_V4_FLASH.openrouter;
    }
  }

  function applyLlmToForm(data) {
    settingsDefaults = data.defaults || settingsDefaults;
    if (providerSelect) providerSelect.value = data.provider || "openrouter";
    if (modelInput) modelInput.value = data.model || "";
    if (maxTokensInput) {
      maxTokensInput.value = String(
        data.max_input_tokens ?? data.defaults?.max_input_tokens ?? 32768,
      );
    }
    if (warningPercentInput) {
      warningPercentInput.value = String(
        data.input_warning_percent ?? data.defaults?.input_warning_percent ?? 90,
      );
    }
    if (concurrentLlmInput) {
      concurrentLlmInput.checked =
        data.concurrent_llm_calls ?? data.defaults?.concurrent_llm_calls ?? true;
    }
    if (keyStatus) {
      keyStatus.textContent = data.key_configured
        ? "API key configured (*****)."
        : "No API key set in this session.";
    }
    syncProviderHints(data.provider || "openrouter", data.defaults);
  }

  function applyHostingToForm(data) {
    if (seatTtlInput) {
      const hours =
        data.seat_ttl_hours ?? data.seat_ttl_hours_default ?? 3;
      seatTtlInput.value = String(hours);
    }
    if (seatTtlHint && data.seat_ttl_hint) {
      seatTtlHint.textContent = data.seat_ttl_hint;
    }
    if (listenStatus) {
      listenStatus.textContent = `Listening on ${data.listen_host}:${data.listen_port} (set via --host / --port or env; restart to change).`;
    }
    if (remoteHint) remoteHint.textContent = data.remote_hint || "";
  }

  function closeSettings() {
    backdrop.classList.add("hidden");
    setError("");
    if (apiKeyInput) apiKeyInput.value = "";
  }

  async function openSettings() {
    setError("");
    try {
      const [llm, hosting] = await Promise.all([getLlmSettings(), getHostingSettings()]);
      applyLlmToForm(llm);
      applyHostingToForm(hosting);
      if (apiKeyInput) apiKeyInput.value = "";
      backdrop.classList.remove("hidden");
    } catch (err) {
      showToastFn(String(err.message || err), true);
    }
  }

  openBtn.addEventListener("click", () => {
    void openSettings();
  });

  closeBtn?.addEventListener("click", closeSettings);
  bindBackdropDismiss(backdrop, closeSettings);

  providerSelect?.addEventListener("change", () => {
    const nextProvider = providerSelect.value;
    const mapped = mapDeepSeekV4FlashModel(modelInput?.value, nextProvider);
    if (mapped && modelInput) {
      modelInput.value = mapped;
    }
    syncProviderHints(nextProvider, settingsDefaults);
  });

  llmSaveBtn?.addEventListener("click", async () => {
    setError("");
    try {
      const payload = {
        provider: providerSelect?.value || "openrouter",
        model: modelInput?.value?.trim() || "",
        max_input_tokens: Number(maxTokensInput?.value || 32768),
        input_warning_percent: Number(warningPercentInput?.value || 90),
        concurrent_llm_calls: concurrentLlmInput ? concurrentLlmInput.checked : true,
      };
      const key = apiKeyInput?.value?.trim();
      if (key) payload.api_key = key;
      const data = await putLlmSettings(payload);
      if (data.ok === false) {
        setError(data.message || "Failed to apply settings.");
        return;
      }
      applyLlmToForm(data);
      if (apiKeyInput) apiKeyInput.value = "";
      showToastFn("LLM settings applied (this session only).");
      if (typeof onSettingsAppliedFn === "function") {
        await onSettingsAppliedFn(data);
      }
    } catch (err) {
      setError(String(err.message || err));
    }
  });

  hostingSaveBtn?.addEventListener("click", async () => {
    setError("");
    try {
      const data = await putHostingSettings({
        seat_ttl_hours: Number(seatTtlInput?.value ?? 3),
      });
      if (data.ok === false) {
        setError(data.message || "Failed to apply hosting settings.");
        return;
      }
      applyHostingToForm(data);
      const ttlNote =
        data.seat_ttl_hours === 0
          ? "Seats never expire (until restart)."
          : `New seats last ${data.seat_ttl_hours} hour${data.seat_ttl_hours === 1 ? "" : "s"}.`;
      showToastFn(`Seat lifetime updated (this session only). ${ttlNote}`);
    } catch (err) {
      setError(String(err.message || err));
    }
  });

  return {};
}
