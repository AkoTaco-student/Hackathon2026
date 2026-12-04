// Speech to text, ON-DEVICE ONLY (Chrome / Edge on-device recognition, `processLocally`).
// Browsers that would send the audio to a cloud service get no microphone button at all.
const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
const LOCALE = { en: "en-US", fr: "fr-FR" };

export async function onDeviceStatus(lang) {
  if (!SR || typeof SR.available !== "function") return "unavailable";   // no on-device API: never fall back to the cloud
  try { return await SR.available({ langs: [LOCALE[lang] || "en-US"], processLocally: true }); } catch { return "unavailable"; }
}

export async function listen(lang, { onText, onEnd, onError }) {
  const locale = LOCALE[lang] || "en-US";
  const status = await onDeviceStatus(lang);
  if (status === "unavailable") throw new Error("on-device speech recognition is not available");
  if (status !== "available") {
    const ok = await SR.install({ langs: [locale], processLocally: true });   // the browser downloads its language pack
    if (!ok) throw new Error("could not install the on-device language pack");
  }
  const rec = new SR();
  rec.lang = locale;
  rec.processLocally = true;
  rec.interimResults = true;
  rec.continuous = false;
  rec.onresult = (e) => {
    let text = "";
    for (const r of e.results) text += r[0].transcript;
    onText(text, e.results[e.results.length - 1].isFinal);
  };
  rec.onerror = (e) => onError?.(e.error || "error");
  rec.onend = () => onEnd?.();
  rec.start();
  return rec;
}
