/* Same-origin AshenAI API on Wispbyte keeps the Discord session cookie first-party. */
window.ASHENAI_CONFIG = Object.freeze({
  apiBase: window.location.origin
});
