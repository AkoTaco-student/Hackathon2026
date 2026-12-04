// UI strings. English is the default; French is the fallback for any missing English key and vice versa.
export const STRINGS = {
  en: {
    subtitle: "Scam check", e2e: "Encrypted",
    intro_title: "Received something suspicious?",
    intro_text: "Send us a screenshot, a photo of a letter or QR code, a link or the text. We tell you how risky it looks and what to do. We never tell you something is \"safe\": if we cannot judge, a TCS expert checks it.",
    text_label: "Message text", text_placeholder: "Paste the message, or describe the call or letter…",
    link_label: "Link", link_placeholder: "Suspicious link (optional)", channel_label: "Where did you get it?",
    add_image: "Photo or screenshot", remove: "Remove", check: "Check it",
    consent_title: "Let a TCS expert see my image.",
    consent_text: "It is encrypted so only TCS experts can open it, and deleted after {days} days. Without this, your image is deleted right after the check.",
    privacy_title: "How your data is protected",
    privacy_1: "Your browser removes photo metadata (location, device) and makes two copies: a sharp one for the check (lossless for screenshots and QR codes), which is never stored, and, only if you agree, a smaller one for TCS experts.",
    privacy_2: "Your browser encrypts the check request so only the TCS analysis service can open it. The service has to read it to check it: it is opened in memory only, the image is never written to disk, and names, addresses and card numbers are masked before any AI sees it. What we keep is the masked text and the warning signs found (links, IBANs, phone numbers).",
    privacy_3: "If you agree, a second, separate copy of the image is encrypted end to end for TCS experts: the server stores it but cannot open it. It is deleted automatically.",
    privacy_4: "Answers from TCS are encrypted for this browser only. No account, no phone number, no e-mail needed.",
    key_hub: "Analysis key", key_desk: "TCS expert key", key_session: "This browser", close: "Close",
    risk_level: "Risk level", why: "Why", what_to_do: "What to do",
    fb_wrong: "This analysis seems wrong", fb_paid: "I already paid", fb_codes: "I gave my codes or card details",
    ask_placeholder: "Ask a question about this…", send: "Send",
    ch_sms: "SMS", ch_whatsapp: "WhatsApp / Messenger", ch_email: "E-mail", ch_letter: "Letter / invoice", ch_phone: "Phone call",
    ch_website: "Website / ad", ch_qr: "QR code (sticker, poster)", ch_marketplace: "Marketplace (Ricardo, Tutti…)", ch_other: "Other",
    step_encrypt: "Encrypting on your device", step_upload: "Sending securely", step_privacy: "Masking personal data",
    step_reading_image: "Reading the image and QR codes", step_checking: "Checking against known scams", step_ai: "Apertus AI analysis",
    step_assess: "Preparing your answer",
    you: "You", assistant: "TCS assistant", expert: "TCS expert", system: "TCS",
    ai_badge: "Apertus AI", template_badge: "Standard answer",
    sure: "How sure we are: {pct}%", expert_reviewed: "Checked by a TCS expert", updated_learning: "Updated: new information from other members",
    campaign_badge: "Part of a known campaign", no_needle: "An expert is checking",
    image_info: "{codec} {mode} · {kb} KB · {w}×{h} · metadata removed",
    evidence_copy: "expert copy {mode} {kb} KB",
    lossless: "lossless", lossy: "lossy", "near-lossless": "near-lossless", reason_qr: "QR code found", reason_text: "text/screenshot", reason_photo: "photo",
    consent_on: "Encrypted copy for TCS experts, deleted after {days} days", consent_off: "Image deleted after the check",
    nothing: "Please add a message, a link or an image.", too_big: "This image is too large.",
    send_failed: "Could not send: {msg}", reconnecting: "Reconnecting…",
    dispute_received: "Thank you. A TCS expert will review this assessment and reply here.",
    campaign_alert_title: "Scam campaign confirmed",
    campaign_alert_text: "TCS experts confirmed that the message you reported ({title}) is part of a scam campaign ({count} reports). Other members are now warned automatically — thank you.",
    campaign_match: "This matches a scam campaign already confirmed by TCS ({count} reports).",
    official_site: "Official website", official_phone: "Official phone", report_form: "Report it", qr_bill: "Swiss QR-bill: pays {amount} {currency} to {creditor} ({iban})",
    qr_link: "QR code opens: {payload}", contacts: "Contacts", general_reporting: "Report it",
    privacy_done: "Masked before analysis: {items}",
  },
  fr: {
    subtitle: "Vérification d'arnaque", e2e: "Chiffré",
    intro_title: "Vous avez reçu quelque chose de suspect ?",
    intro_text: "Envoyez-nous une capture d'écran, la photo d'une lettre ou d'un code QR, un lien ou le texte. Nous vous disons si cela semble risqué et quoi faire. Nous ne disons jamais que quelque chose est « sûr » : si nous ne pouvons pas juger, un expert TCS vérifie.",
    text_label: "Texte du message", text_placeholder: "Collez le message, ou décrivez l'appel ou la lettre…",
    link_label: "Lien", link_placeholder: "Lien suspect (facultatif)", channel_label: "Où l'avez-vous reçu ?",
    add_image: "Photo ou capture", remove: "Retirer", check: "Vérifier",
    consent_title: "Un expert TCS peut voir mon image.",
    consent_text: "Elle est chiffrée pour que seuls les experts TCS puissent l'ouvrir, et supprimée après {days} jours. Sinon, votre image est supprimée juste après la vérification.",
    privacy_title: "Comment vos données sont protégées",
    privacy_1: "Votre navigateur supprime les métadonnées de la photo (lieu, appareil) et fait deux copies : une copie nette pour la vérification (sans perte pour les captures et les codes QR), jamais stockée, et, seulement si vous acceptez, une copie plus légère pour les experts TCS.",
    privacy_2: "Votre navigateur chiffre la demande pour que seul le service d'analyse TCS puisse l'ouvrir. Le service doit la lire pour la vérifier : elle est ouverte en mémoire uniquement, l'image n'est jamais écrite sur disque, et les noms, adresses et numéros de carte sont masqués avant toute IA. Nous gardons le texte masqué et les signes d'alerte trouvés (liens, IBAN, numéros).",
    privacy_3: "Si vous acceptez, une deuxième copie séparée de l'image est chiffrée de bout en bout pour les experts TCS : le serveur la stocke mais ne peut pas l'ouvrir. Elle est supprimée automatiquement.",
    privacy_4: "Les réponses de TCS sont chiffrées pour ce navigateur uniquement. Pas de compte, pas de numéro, pas d'e-mail.",
    key_hub: "Clé d'analyse", key_desk: "Clé des experts TCS", key_session: "Ce navigateur", close: "Fermer",
    risk_level: "Niveau de risque", why: "Pourquoi", what_to_do: "Que faire",
    fb_wrong: "Cette analyse semble fausse", fb_paid: "J'ai déjà payé", fb_codes: "J'ai donné mes codes ou ma carte",
    ask_placeholder: "Posez une question à ce sujet…", send: "Envoyer",
    ch_sms: "SMS", ch_whatsapp: "WhatsApp / Messenger", ch_email: "E-mail", ch_letter: "Lettre / facture", ch_phone: "Appel téléphonique",
    ch_website: "Site web / annonce", ch_qr: "Code QR (autocollant, affiche)", ch_marketplace: "Petites annonces (Ricardo, Tutti…)", ch_other: "Autre",
    step_encrypt: "Chiffrement sur votre appareil", step_upload: "Envoi sécurisé", step_privacy: "Masquage des données personnelles",
    step_reading_image: "Lecture de l'image et des codes QR", step_checking: "Comparaison avec les arnaques connues", step_ai: "Analyse par l'IA Apertus",
    step_assess: "Préparation de votre réponse",
    you: "Vous", assistant: "Assistant TCS", expert: "Expert TCS", system: "TCS",
    ai_badge: "IA Apertus", template_badge: "Réponse standard",
    sure: "Notre degré de certitude : {pct} %", expert_reviewed: "Vérifié par un expert TCS", updated_learning: "Mis à jour : nouvelles informations d'autres membres",
    campaign_badge: "Fait partie d'une campagne connue", no_needle: "Un expert vérifie",
    image_info: "{codec} {mode} · {kb} Ko · {w}×{h} · métadonnées supprimées",
    evidence_copy: "copie pour l'expert {mode} {kb} Ko",
    lossless: "sans perte", lossy: "avec perte", "near-lossless": "quasi sans perte", reason_qr: "code QR détecté", reason_text: "texte/capture", reason_photo: "photo",
    consent_on: "Copie chiffrée pour les experts TCS, supprimée après {days} jours", consent_off: "Image supprimée après la vérification",
    nothing: "Ajoutez un message, un lien ou une image.", too_big: "Cette image est trop grande.",
    send_failed: "Envoi impossible : {msg}", reconnecting: "Reconnexion…",
    dispute_received: "Merci. Un expert TCS va revoir cette analyse et vous répondra ici.",
    campaign_alert_title: "Campagne d'arnaque confirmée",
    campaign_alert_text: "Les experts TCS ont confirmé que le message que vous avez signalé ({title}) fait partie d'une campagne d'arnaque ({count} signalements). Les autres membres sont désormais avertis automatiquement — merci.",
    campaign_match: "Ceci correspond à une campagne d'arnaque déjà confirmée par TCS ({count} signalements).",
    official_site: "Site officiel", official_phone: "Téléphone officiel", report_form: "Signaler", qr_bill: "QR-facture : paie {amount} {currency} à {creditor} ({iban})",
    qr_link: "Le code QR ouvre : {payload}", contacts: "Contacts", general_reporting: "Signaler",
    privacy_done: "Masqué avant l'analyse : {items}",
  },
};

let current = "en";
export function setLang(lang) { current = STRINGS[lang] ? lang : "en"; document.documentElement.lang = current; }
export function lang() { return current; }
export function t(key, params = {}) {
  const fallback = current === "en" ? "fr" : "en";
  let s = STRINGS[current][key] ?? STRINGS[fallback][key] ?? key;
  for (const [k, v] of Object.entries(params)) s = s.replaceAll(`{${k}}`, String(v));
  return s;
}
export function apply(root = document, params = {}) {
  root.querySelectorAll("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n, params); });
  root.querySelectorAll("[data-i18n-placeholder]").forEach((el) => { el.placeholder = t(el.dataset.i18nPlaceholder, params); });
}
// Pick a bilingual {en, fr} object from the server.
export function pick(obj) {
  if (!obj || typeof obj !== "object") return obj ?? "";
  return obj[current] || obj.en || obj.fr || Object.values(obj)[0] || "";
}
