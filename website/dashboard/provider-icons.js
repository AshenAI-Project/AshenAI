/* Shared LobeHub Mono provider/model icon registry for the AshenAI dashboard.
 * Keep the package version pinned and verify new IDs against the Mono catalog before adding them.
 */
(() => {
  "use strict";
  const PACKAGE_VERSION = "1.107.0";
  const CATALOG_URL = "https://lobehub.com/icons?type=mono";
  const BASE_URL = "https://unpkg.com/@lobehub/icons-static-svg@" + PACKAGE_VERSION + "/icons/";
  // Deepgram is intentionally absent: the current LobeHub Mono catalog has no Deepgram mark.
  const PROVIDER_ICONS = Object.freeze({
    openai:"openai", anthropic:"anthropic", gemini:"aistudio", google:"google",
    groq:"groq", deepseek:"deepseek", mistral:"mistral", openrouter:"openrouter",
    together:"together", cerebras:"cerebras", cohere:"cohere", cloudflare:"workersai",
    xai:"xai", fireworks:"fireworks", deepinfra:"deepinfra", sambanova:"sambanova",
    nvidia:"nvidia", huggingface:"huggingface", elevenlabs:"elevenlabs",
    workersai:"workersai", meta:"meta", qwen:"qwen", chutes:"chutes", zai:"zai"
  });
  const PROVIDER_ICON_OVERRIDES = Object.freeze({
    bifrost:"https://mintcdn.com/bifrost/qFMmk8bNSnvgFYDI/media/bifrost-logo.png?fit=max&auto=format&n=qFMmk8bNSnvgFYDI&q=85&s=6af701a560aee4103444fa017b226cf0"
  });
  const MODEL_ICONS = Object.freeze({
    openai:"openai", gpt:"openai", claude:"claude", anthropic:"anthropic",
    gemini:"gemini", google:"google", deepseek:"deepseek", qwen:"qwen",
    grok:"grok", xai:"xai", mistral:"mistral", llama:"meta", meta:"meta"
  });
  const normalize = value => String(value || "").toLowerCase().replace(/[^a-z0-9]/g, "");
  function iconUrl(provider) {
    const key = normalize(provider);
    const override = PROVIDER_ICON_OVERRIDES[key];
    if (override) return override;
    const slug = PROVIDER_ICONS[key];
    return slug ? BASE_URL + slug + ".svg" : null;
  }
  function modelIconUrl(modelId, provider) {
    const model = normalize(modelId), source = normalize(provider);
    let family = MODEL_ICONS[source] || null;
    if (!family) {
      const candidates = Object.keys(MODEL_ICONS).sort((a, b) => b.length - a.length);
      const match = candidates.find(candidate => model.includes(candidate));
      if (match) family = MODEL_ICONS[match];
    }
    return family ? BASE_URL + family + ".svg" : iconUrl(source);
  }
  function createImage(provider, size) {
    const src = iconUrl(provider);
    if (!src) return null;
    const image = document.createElement("img");
    image.className = "provider-icon";
    image.src = src;
    image.alt = "";
    image.width = Number(size) || 24;
    image.height = Number(size) || 24;
    image.loading = "lazy";
    image.decoding = "async";
    image.referrerPolicy = "no-referrer";
    image.setAttribute("aria-hidden", "true");
    image.addEventListener("error", () => { image.hidden = true; }, { once: true });
    return image;
  }
  function refresh(select) {
    if (!select) return;
    const targetId = select.getAttribute("data-provider-icons");
    const target = targetId ? document.getElementById(targetId) : null;
    if (!target) return;
    target.replaceChildren();
    const option = select.options[select.selectedIndex];
    const provider = select.value;
    const label = option ? option.textContent.trim() : provider;
    if (!provider) {
      const hint = document.createElement("span");
      hint.textContent = "Choose a provider to preview its LobeHub Mono icon.";
      target.append(hint);
      return;
    }
    const image = createImage(provider, 28);
    if (image) target.append(image);
    const name = document.createElement("span");
    name.textContent = label || provider;
    target.append(name);
    if (!image) {
      const fallback = document.createElement("span");
      fallback.className = "provider-icon-fallback";
      fallback.textContent = "No LobeHub Mono icon yet";
      target.append(fallback);
    }
  }
  function initialize() {
    document.querySelectorAll("select[data-provider-icons]").forEach(select => {
      if (select.dataset.providerIconsBound === "1") return;
      select.dataset.providerIconsBound = "1";
      select.addEventListener("change", () => refresh(select));
      refresh(select);
    });
  }
  window.AshenProviderIcons = Object.freeze({
    packageVersion: PACKAGE_VERSION, catalogUrl: CATALOG_URL,
    providerIcons: PROVIDER_ICONS, providerIconOverrides: PROVIDER_ICON_OVERRIDES, iconUrl, modelIconUrl, createImage, refresh
  });
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initialize, { once: true });
  } else {
    initialize();
  }
})();
