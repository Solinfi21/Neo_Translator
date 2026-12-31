const DEFAULT_LANG_META = {
  hi: { short: "HI", name: "हिन्दी", hindi_name: "हिन्दी", has_asr: true, has_tts: true },
  en: { short: "EN", name: "English", hindi_name: "अंग्रेज़ी", has_asr: true, has_tts: true },
};

const VOICE_PREVIEW_SAMPLES = {
  hi: "नमस्ते, मैं आपकी मदद के लिए तैयार हूँ।",
  en: "Hello, I am ready to help you.",
  es: "Hola, estoy listo para ayudarle.",
  mr: "नमस्कार, मी तुम्हाला मदत करण्यास तयार आहे.",
  gu: "નમસ્તે, હું તમારી મદદ કરવા માટે તૈયાર છું.",
  kn: "ನಮಸ್ಕಾರ, ನಾನು ನಿಮಗೆ ಸಹಾಯ ಮಾಡಲು ಸಿದ್ಧನಿದ್ದೇನೆ.",
};

let installedLanguages = {};
let catalogLanguages = [];

const statusLed = document.getElementById("statusLed");
const chatFeed = document.getElementById("chatFeed");
const emptyState = document.getElementById("emptyState");
const listeningBanner = document.getElementById("listeningBanner");
const listeningLabel = document.getElementById("listeningLabel");
const audioPlayer = document.getElementById("audioPlayer");
const autoPlayBtn = document.getElementById("autoPlayBtn");
const speedSelect = document.getElementById("speedSelect");
const settingsBtn = document.getElementById("settingsBtn");
const settingsOverlay = document.getElementById("settingsOverlay");
const closeSettingsBtn = document.getElementById("closeSettingsBtn");
const voiceSettingsList = document.getElementById("voiceSettingsList");
const addLanguageList = document.getElementById("addLanguageList");
const confirmModal = document.getElementById("confirmModal");
const confirmMessage = document.getElementById("confirmMessage");
const confirmCancelBtn = document.getElementById("confirmCancelBtn");
const confirmOkBtn = document.getElementById("confirmOkBtn");

const langASelect = document.getElementById("langASelect");
const langBSelect = document.getElementById("langBSelect");
const swapLangsBtn = document.getElementById("swapLangsBtn");

const pttA = document.getElementById("pttA");
const pttATitle = document.getElementById("pttATitle");
const pttASub = document.getElementById("pttASub");
const listenBtn = document.getElementById("listenBtn");
const listenIcon = document.getElementById("listenIcon");
const listenTitle = document.getElementById("listenTitle");
const listenSub = document.getElementById("listenSub");

const textForm = document.getElementById("textForm");
const textInput = document.getElementById("textInput");
const textDirection = document.getElementById("textDirection");

const ocrDirection = document.getElementById("ocrDirection");
const cameraProfileSelect = document.getElementById("cameraProfileSelect");
const cameraVideo = document.getElementById("cameraVideo");
const ocrPreviewImg = document.getElementById("ocrPreviewImg");
const ocrPlaceholder = document.getElementById("ocrPlaceholder");
const ocrScanFrame = document.getElementById("ocrScanFrame");
const ocrCanvas = document.getElementById("ocrCanvas");
const toggleCameraBtn = document.getElementById("toggleCameraBtn");
const captureOcrBtn = document.getElementById("captureOcrBtn");
const ocrFileInput = document.getElementById("ocrFileInput");
const ocrStatusLine = document.getElementById("ocrStatusLine");
const ocrResultCard = document.getElementById("ocrResultCard");
const ocrResultMeta = document.getElementById("ocrResultMeta");
const ocrResultSrc = document.getElementById("ocrResultSrc");
const ocrResultTgt = document.getElementById("ocrResultTgt");
const ocrPlayBtn = document.getElementById("ocrPlayBtn");
const saveHistoryToggle = document.getElementById("saveHistoryToggle");
const clearOcrHistoryBtn = document.getElementById("clearOcrHistoryBtn");
const ocrHistoryList = document.getElementById("ocrHistoryList");

let cameraStream = null;
let lastOcrAudioB64 = "";
let saveOcrHistory = localStorage.getItem("translator_save_ocr_history") !== "0";

const authOverlay = document.getElementById("authOverlay");
const authSubtitle = document.getElementById("authSubtitle");
const authTabLogin = document.getElementById("authTabLogin");
const authTabRegister = document.getElementById("authTabRegister");
const authMessage = document.getElementById("authMessage");
const loginForm = document.getElementById("loginForm");
const loginUsername = document.getElementById("loginUsername");
const loginPassword = document.getElementById("loginPassword");
const loginSubmitBtn = document.getElementById("loginSubmitBtn");
const goToRegisterBtn = document.getElementById("goToRegisterBtn");
const registerForm = document.getElementById("registerForm");
const regFullName = document.getElementById("regFullName");
const regUsername = document.getElementById("regUsername");
const regEmail = document.getElementById("regEmail");
const regMobile = document.getElementById("regMobile");
const regAltMobile1 = document.getElementById("regAltMobile1");
const regAltMobile2 = document.getElementById("regAltMobile2");
const regPassword = document.getElementById("regPassword");
const regConfirmPassword = document.getElementById("regConfirmPassword");
const registerSubmitBtn = document.getElementById("registerSubmitBtn");
const goToLoginBtn = document.getElementById("goToLoginBtn");
const hardwareControls = document.getElementById("hardwareControls");
const setupWizardOverlay = document.getElementById("setupWizardOverlay");
const wizardStepBadge = document.getElementById("wizardStepBadge");
const wizardTitle = document.getElementById("wizardTitle");
const wizardDesc = document.getElementById("wizardDesc");
const wizardMessage = document.getElementById("wizardMessage");
const wizardLangList = document.getElementById("wizardLangList");
const wizardContinueBtn = document.getElementById("wizardContinueBtn");
const wizardLogoutBtn = document.getElementById("wizardLogoutBtn");
const accountUserName = document.getElementById("accountUserName");
const accountUserHandle = document.getElementById("accountUserHandle");
const logoutBtn = document.getElementById("logoutBtn");

let currentUser = null;
let wizardSelectedCode = null;
let wizardActiveStep = "base";

let langA = localStorage.getItem("translator_lang_a") || "hi";
let langB = localStorage.getItem("translator_lang_b") || "en";

let voiceProfiles = {};
try {
  voiceProfiles = JSON.parse(localStorage.getItem("translator_voice_profiles") || "{}") || {};
} catch {
  voiceProfiles = {};
}

let isPttRecording = false;
let isListenActive = false;
let listenWs = null;
let isBusy = false;
let busyPackCode = null;
let autoPlayEnabled = true;
let voiceSpeed = parseFloat(localStorage.getItem("translator_voice_speed") || "1") || 1.0;
let phraseCacheByLang = {};
let activeCategory = "All";

function getVoiceProfile(code) {
  return voiceProfiles[code] || "female_1";
}

function getLangMeta(code) {
  return (
    installedLanguages[code] ||
    catalogLanguages.find((c) => c.code === code) ||
    DEFAULT_LANG_META[code] || {
      code,
      name: code.toUpperCase(),
      native_name: code.toUpperCase(),
      hindi_name: code.toUpperCase(),
      has_asr: true,
      has_tts: true,
    }
  );
}

function getLangLabel(code) {
  const m = getLangMeta(code);
  if (m.hindi_name && m.native_name && m.hindi_name !== m.native_name && code !== "hi" && code !== "en") {
    return `${m.hindi_name} (${m.native_name})`;
  }
  return m.native_name || m.name || code.toUpperCase();
}

function formatSpeakLabel(code) {
  if (code === "hi") return "हिन्दी बोलें";
  if (code === "en") return "Speak English";
  if (code === "es") return "Hablar Español";
  return `${getLangMeta(code).hindi_name || getLangLabel(code)} बोलें`;
}

function ensureValidSelectedPair() {
  const codes = Object.keys(installedLanguages);
  if (codes.length === 0) return;
  if (!installedLanguages[langA]) {
    langA = installedLanguages.hi ? "hi" : codes[0];
  }
  if (!installedLanguages[langB] || langB === langA) {
    langB = codes.find((c) => c !== langA) || langA;
  }
}

function rebuildLanguageDropdowns() {
  ensureValidSelectedPair();
  const entries = Object.values(installedLanguages);
  for (const selectEl of [langASelect, langBSelect]) {
    selectEl.innerHTML = "";
    for (const item of entries) {
      const opt = document.createElement("option");
      opt.value = item.code || Object.keys(installedLanguages).find((k) => installedLanguages[k] === item);
      opt.textContent = getLangLabel(opt.value);
      selectEl.appendChild(opt);
    }
  }
  syncLanguageUI();
}

function syncListenConfigIfActive() {
  if (isListenActive && listenWs && listenWs.readyState === WebSocket.OPEN) {
    listenWs.send(
      JSON.stringify({
        action: "update",
        lang_a: langA,
        lang_b: langB,
        speed: voiceSpeed,
        voice_profiles: voiceProfiles,
      })
    );
  }
}

function syncLanguageUI() {
  ensureValidSelectedPair();
  langASelect.value = langA;
  langBSelect.value = langB;
  localStorage.setItem("translator_lang_a", langA);
  localStorage.setItem("translator_lang_b", langB);

  const metaA = getLangMeta(langA);
  const metaB = getLangMeta(langB);
  const nameA = metaA.hindi_name || metaA.native_name || metaA.name;
  const nameB = metaB.hindi_name || metaB.native_name || metaB.name;

  pttATitle.textContent = formatSpeakLabel(langA);
  pttASub.textContent = metaA.has_asr === false ? "केवल टेक्स्ट इनपुट" : `Hold → ${nameB}`;

  listenSub.textContent = `Auto (${nameA} ⇄ ${nameB})`;

  textDirection.options[0].textContent = `${langA.toUpperCase()} → ${langB.toUpperCase()}`;
  textDirection.options[1].textContent = `${langB.toUpperCase()} → ${langA.toUpperCase()}`;
  if (ocrDirection) {
    ocrDirection.options[0].textContent = `${langA.toUpperCase()} → ${langB.toUpperCase()}`;
    ocrDirection.options[1].textContent = `${langB.toUpperCase()} → ${langA.toUpperCase()}`;
  }

  syncListenConfigIfActive();

  if (!settingsOverlay.classList.contains("hidden")) {
    renderVoiceSettings();
  }
  if (langA && installedLanguages[langA]) {
    loadPhrasebookForPrimary();
  }
}

langASelect.addEventListener("change", () => {
  const nextA = langASelect.value;
  if (nextA === langB) {
    langB = langA;
  }
  langA = nextA;
  syncLanguageUI();
});

langBSelect.addEventListener("change", () => {
  const nextB = langBSelect.value;
  if (nextB === langA) {
    langA = langB;
  }
  langB = nextB;
  syncLanguageUI();
});

swapLangsBtn.addEventListener("click", () => {
  const tmp = langA;
  langA = langB;
  langB = tmp;
  syncLanguageUI();
});

if (speedSelect) {
  speedSelect.value = String(voiceSpeed);
  if (!speedSelect.value) {
    voiceSpeed = 1.0;
    speedSelect.value = "1";
  }
  speedSelect.addEventListener("change", async () => {
    voiceSpeed = parseFloat(speedSelect.value) || 1.0;
    localStorage.setItem("translator_voice_speed", String(voiceSpeed));
    syncListenConfigIfActive();
    try {
      await fetch("/api/set_speed", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ speed: voiceSpeed }),
      });
    } catch (err) {
      console.warn("Failed to sync speed:", err);
    }
  });
}

autoPlayBtn.addEventListener("click", () => {
  autoPlayEnabled = !autoPlayEnabled;
  autoPlayBtn.textContent = autoPlayEnabled ? "🔊" : "🔇";
  autoPlayBtn.classList.toggle("muted", !autoPlayEnabled);
});

function formatApiError(detail, fallback) {
  if (!detail) return fallback;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const msgs = detail.map((item) => item?.msg || JSON.stringify(item)).filter(Boolean);
    return msgs.length ? msgs.join("; ") : fallback;
  }
  if (typeof detail === "object") {
    return detail.msg || detail.message || JSON.stringify(detail);
  }
  return String(detail);
}

function setLed(state) {
  statusLed.classList.remove("recording", "busy");
  if (state === "recording") statusLed.classList.add("recording");
  if (state === "busy") statusLed.classList.add("busy");
}

function playBase64Wav(b64, onComplete = null) {
  if (!b64) {
    if (onComplete) onComplete();
    return;
  }
  const finish = () => {
    audioPlayer.onended = null;
    audioPlayer.onerror = null;
    if (onComplete) onComplete();
  };
  audioPlayer.onended = finish;
  audioPlayer.onerror = finish;
  audioPlayer.src = `data:audio/wav;base64,${b64}`;
  audioPlayer.play().catch((err) => {
    console.warn("Audio playback blocked:", err);
    finish();
  });
}

function appendBubble(result, onAudioDone = null) {
  if (emptyState) emptyState.style.display = "none";

  const bubble = document.createElement("div");
  const accentClass = ["hi", "en", "es"].includes(result.src_lang) ? result.src_lang : "en";
  bubble.className = `bubble ${accentClass}`;

  const srcDiv = document.createElement("div");
  srcDiv.className = "bubble-source";
  srcDiv.textContent = result.source_text;

  const tgtDiv = document.createElement("div");
  tgtDiv.className = "bubble-target";
  tgtDiv.textContent = result.translated_text;

  const footer = document.createElement("div");
  footer.className = "bubble-footer";

  if (result.audio_wav_b64) {
    const playBtn = document.createElement("button");
    playBtn.className = "play-btn";
    playBtn.type = "button";
    playBtn.textContent = "🔊 सुनें";
    playBtn.addEventListener("click", () => playBase64Wav(result.audio_wav_b64));
    footer.appendChild(playBtn);
  } else {
    const textBadge = document.createElement("span");
    textBadge.style.fontSize = "11px";
    textBadge.style.color = "#94a3b8";
    textBadge.textContent = "टेक्स्ट केवल";
    footer.appendChild(textBadge);
  }

  bubble.appendChild(srcDiv);
  bubble.appendChild(tgtDiv);
  bubble.appendChild(footer);

  chatFeed.appendChild(bubble);
  chatFeed.scrollTop = chatFeed.scrollHeight;

  if (autoPlayEnabled && result.audio_wav_b64) {
    playBase64Wav(result.audio_wav_b64, onAudioDone);
  } else if (onAudioDone) {
    onAudioDone();
  }
}

/* Settings: Per-Language Voice Selection (2 Male + 2 Female) & Add Packs */
async function syncVoiceToBackend(lang, profileId) {
  try {
    await fetch("/api/set_voice", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ lang, voice_profile: profileId }),
    });
  } catch (err) {
    console.warn("Failed to sync voice profile:", err);
  }
}

function syncAllSavedVoicesToBackend() {
  for (const [code, prof] of Object.entries(voiceProfiles)) {
    if (installedLanguages[code]) {
      syncVoiceToBackend(code, prof);
    }
  }
}

async function speakTextDirectly(text, lang, btnEl = null) {
  if (!text || isBusy) return;
  const meta = getLangMeta(lang);
  if (meta.has_tts === false) {
    alert(`${meta.hindi_name || meta.name} के लिए ऑफलाइन वॉइस आउटपुट उपलब्ध नहीं है।`);
    return;
  }
  if (btnEl) btnEl.disabled = true;
  setLed("busy");
  try {
    const res = await fetch("/api/speak", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text,
        lang,
        speed: voiceSpeed,
        voice_profile: getVoiceProfile(lang),
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      alert(formatApiError(data.detail, "Audio failed"));
      return;
    }
    playBase64Wav(data.audio_wav_b64);
  } catch (err) {
    console.warn("Speak error:", err);
  } finally {
    if (btnEl) btnEl.disabled = false;
    setLed(isListenActive ? "recording" : "ready");
  }
}

function renderVoiceSettings() {
  voiceSettingsList.innerHTML = "";
  const pairCodes = langA === langB ? [langA] : [langA, langB];

  pairCodes.forEach((code) => {
    const meta = getLangMeta(code);
    const row = document.createElement("div");
    row.className = "voice-row";

    const label = document.createElement("div");
    label.className = "voice-lang-label";
    label.textContent = meta.hindi_name || meta.native_name || code;
    row.appendChild(label);

    const controls = document.createElement("div");
    controls.className = "voice-controls";

    if (meta.has_tts === false) {
      const note = document.createElement("span");
      note.style.fontSize = "11px";
      note.style.color = "#94a3b8";
      note.textContent = "वॉइस उपलब्ध नहीं";
      controls.appendChild(note);
    } else {
      const sel = document.createElement("select");
      const options = meta.voice_options || [
        { id: "female_1", label: "Female 1" },
        { id: "female_2", label: "Female 2" },
        { id: "male_1", label: "Male 1" },
        { id: "male_2", label: "Male 2" },
      ];
      options.forEach((opt) => {
        const o = document.createElement("option");
        o.value = opt.id;
        o.textContent = opt.label;
        sel.appendChild(o);
      });
      sel.value = getVoiceProfile(code);
      sel.addEventListener("change", async () => {
        voiceProfiles[code] = sel.value;
        localStorage.setItem("translator_voice_profiles", JSON.stringify(voiceProfiles));
        syncListenConfigIfActive();
        await syncVoiceToBackend(code, sel.value);
      });

      const testBtn = document.createElement("button");
      testBtn.type = "button";
      testBtn.className = "voice-preview-btn";
      testBtn.textContent = "▶ टेस्ट";
      testBtn.addEventListener("click", () => {
        const sample =
          VOICE_PREVIEW_SAMPLES[code] ||
          (phraseCacheByLang[code] && phraseCacheByLang[code][0]?.text) ||
          "Hello, this is a voice test.";
        speakTextDirectly(sample, code, testBtn);
      });

      controls.appendChild(sel);
      controls.appendChild(testBtn);
    }

    row.appendChild(controls);
    voiceSettingsList.appendChild(row);
  });
}

function showConfirmDialog(message, okLabel = "हाँ", isDanger = false) {
  return new Promise((resolve) => {
    confirmMessage.textContent = message;
    confirmOkBtn.textContent = okLabel;
    confirmOkBtn.classList.toggle("danger", isDanger);
    confirmModal.classList.remove("hidden");

    const cleanup = (accepted) => {
      confirmModal.classList.add("hidden");
      confirmOkBtn.removeEventListener("click", onOk);
      confirmCancelBtn.removeEventListener("click", onCancel);
      resolve(accepted);
    };
    const onOk = () => cleanup(true);
    const onCancel = () => cleanup(false);

    confirmOkBtn.addEventListener("click", onOk);
    confirmCancelBtn.addEventListener("click", onCancel);
  });
}

function renderAddLanguages() {
  addLanguageList.innerHTML = "";
  const optional = catalogLanguages.filter((item) => !item.core);

  optional.forEach((item) => {
    const row = document.createElement("div");
    const isBusyThis = busyPackCode === item.code;
    row.className = `lang-pack-item ${isBusyThis ? "busy" : ""}`;

    const info = document.createElement("div");
    info.className = "lang-pack-info";

    const title = document.createElement("div");
    title.className = "lang-pack-title";
    title.textContent =
      item.hindi_name === item.native_name
        ? item.hindi_name
        : `${item.hindi_name} (${item.native_name})`;

    const sub = document.createElement("div");
    sub.className = "lang-pack-sub";
    if (!item.has_asr) {
      sub.textContent = `केवल टेक्स्ट इनपुट + वॉइस आउटपुट • ~${item.size_mb} MB`;
    } else if (!item.has_tts) {
      sub.textContent = "बोलकर इनपुट + टेक्स्ट (बिना वॉइस आउटपुट) • 0 MB";
    } else {
      sub.textContent = `बोलना + अनुवाद + आवाज़ • ~${item.size_mb} MB`;
    }

    info.appendChild(title);
    info.appendChild(sub);

    const actions = document.createElement("div");
    actions.className = "lang-pack-actions";

    if (isBusyThis) {
      const busyBadge = document.createElement("span");
      busyBadge.className = "pack-badge install";
      busyBadge.textContent = item.installed ? "हटा रहे हैं..." : "इंस्टॉल हो रहा है...";
      actions.appendChild(busyBadge);
    } else if (item.installed) {
      const okBadge = document.createElement("span");
      okBadge.className = "pack-badge installed";
      okBadge.textContent = "Installed ✓";
      actions.appendChild(okBadge);

      const rmBtn = document.createElement("button");
      rmBtn.type = "button";
      rmBtn.className = "pack-uninstall-btn";
      rmBtn.textContent = "हटाएँ";
      rmBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        handleUninstallLanguage(item);
      });
      actions.appendChild(rmBtn);
    } else {
      const addBadge = document.createElement("span");
      addBadge.className = "pack-badge install";
      addBadge.textContent = item.size_mb > 0 ? `Install (${item.size_mb} MB)` : "Add (0 MB)";
      actions.appendChild(addBadge);
    }

    row.addEventListener("click", () => {
      if (busyPackCode) return;
      if (!item.installed) {
        handleInstallLanguage(item);
      }
    });

    row.appendChild(info);
    row.appendChild(actions);
    addLanguageList.appendChild(row);
  });
}

async function handleInstallLanguage(item) {
  const sizeNote = item.size_mb > 0 ? ` (~${item.size_mb} MB)` : " (0 MB - टेक्स्ट अनुवाद)";
  const ok = await showConfirmDialog(
    `क्या आप ${item.hindi_name} ऑफलाइन पैक इंस्टॉल करना चाहते हैं${sizeNote}?`,
    "हाँ, इंस्टॉल करें",
    false
  );
  if (!ok) return;

  busyPackCode = item.code;
  renderAddLanguages();
  try {
    const res = await fetch("/api/languages/install", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ code: item.code }),
    });
    const data = await res.json();
    if (!res.ok) {
      alert(formatApiError(data.detail, "इंस्टॉलेशन असफल रहा"));
      return;
    }
    installedLanguages = data.installed || installedLanguages;
    catalogLanguages = data.catalog || catalogLanguages;
    langB = item.code;
    rebuildLanguageDropdowns();
    renderVoiceSettings();
  } catch (err) {
    alert("नेटवर्क या सर्वर त्रुटि: " + err.message);
  } finally {
    busyPackCode = null;
    renderAddLanguages();
  }
}

async function handleUninstallLanguage(item) {
  const ok = await showConfirmDialog(
    `क्या आप ${item.hindi_name} ऑफलाइन पैक अनइंस्टॉल करना चाहते हैं?`,
    "हाँ, हटाएँ",
    true
  );
  if (!ok) return;

  busyPackCode = item.code;
  renderAddLanguages();
  try {
    const res = await fetch("/api/languages/uninstall", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ code: item.code }),
    });
    const data = await res.json();
    if (!res.ok) {
      alert(formatApiError(data.detail, "अनइंस्टॉल असफल रहा"));
      return;
    }
    installedLanguages = data.installed || installedLanguages;
    catalogLanguages = data.catalog || catalogLanguages;
    rebuildLanguageDropdowns();
    renderVoiceSettings();
  } catch (err) {
    alert("अनइंस्टॉल त्रुटि: " + err.message);
  } finally {
    busyPackCode = null;
    renderAddLanguages();
  }
}

settingsBtn.addEventListener("click", async () => {
  settingsOverlay.classList.remove("hidden");
  await fetchStatus();
  renderVoiceSettings();
  renderAddLanguages();
});

closeSettingsBtn.addEventListener("click", () => {
  settingsOverlay.classList.add("hidden");
});

async function fetchStatus() {
  try {
    const res = await fetch("/api/status");
    const data = await res.json();
    const prevKeys = Object.keys(installedLanguages).join(",");
    if (data.languages) {
      installedLanguages = data.languages;
    }
    if (Array.isArray(data.catalog)) {
      catalogLanguages = data.catalog;
    }
    const nextKeys = Object.keys(installedLanguages).join(",");
    if (nextKeys !== prevKeys || langASelect.options.length === 0) {
      rebuildLanguageDropdowns();
    }
    if (!settingsOverlay.classList.contains("hidden") && !busyPackCode) {
      renderVoiceSettings();
      renderAddLanguages();
    }
    if (!data.ready && !isBusy && !isPttRecording && !isListenActive) {
      setLed("busy");
    } else if (data.ready && !isBusy && !isPttRecording && !isListenActive) {
      setLed("ready");
    }
  } catch (err) {
    setLed("busy");
  }
}

/* Continuous Auto Listen Mode (Option A: Lang A <-> Lang B) */
function setListenUI(active, bannerText = "") {
  isListenActive = active;
  listenBtn.classList.toggle("active", active);
  listenIcon.textContent = active ? "⏹️" : "🎧";
  listenTitle.textContent = active ? "Listen ON" : "Listen";
  pttA.disabled = active;
  if (active) {
    listeningLabel.textContent = bannerText || "Listen चालू है... बोलिए";
    listeningBanner.classList.remove("hidden");
  } else if (!isPttRecording) {
    listeningBanner.classList.add("hidden");
    setLed("ready");
  }
}

function stopListenMode() {
  if (listenWs) {
    try {
      if (listenWs.readyState === WebSocket.OPEN) {
        listenWs.send(JSON.stringify({ action: "stop" }));
      }
      listenWs.close();
    } catch (err) {
      console.warn("Error closing listen WS:", err);
    }
    listenWs = null;
  }
  setListenUI(false);
}

function startListenMode() {
  if (isListenActive || isPttRecording || isBusy) return;
  const metaA = getLangMeta(langA);
  const metaB = getLangMeta(langB);
  if (metaA.has_asr === false && metaB.has_asr === false) {
    alert("चुनी गई दोनों भाषाओं में बोलकर इनपुट (ASR) उपलब्ध नहीं है।");
    return;
  }

  const nameA = metaA.hindi_name || metaA.native_name || langA;
  const nameB = metaB.hindi_name || metaB.native_name || langB;
  const wsProto = location.protocol === "https:" ? "wss:" : "ws:";
  listenWs = new WebSocket(`${wsProto}//${location.host}/ws/listen`);

  setListenUI(true, `Listen शुरू हो रहा है (${nameA} ⇄ ${nameB})...`);
  setLed("recording");

  listenWs.onopen = () => {
    listenWs.send(
      JSON.stringify({
        action: "start",
        lang_a: langA,
        lang_b: langB,
        speed: voiceSpeed,
        voice_profiles: voiceProfiles,
      })
    );
  };

  listenWs.onmessage = (event) => {
    const msg = JSON.parse(event.data);
    if (msg.type === "state") {
      if (msg.state === "listening") {
        setLed("recording");
        listeningLabel.textContent = `Listen चालू (${nameA} ⇄ ${nameB})... बोलिए`;
      } else if (msg.state === "speaking") {
        setLed("recording");
        listeningLabel.textContent = "आवाज़ सुन रहा हूँ...";
      } else if (msg.state === "translating") {
        setLed("busy");
        listeningLabel.textContent = "पहचान व अनुवाद हो रहा है...";
      }
    } else if (msg.type === "result") {
      setLed("busy");
      listeningLabel.textContent = "अनुवाद बोल रहा है (माइक Pause)...";
      appendBubble(msg, () => {
        if (isListenActive && listenWs && listenWs.readyState === WebSocket.OPEN) {
          listenWs.send(JSON.stringify({ action: "resume" }));
        }
      });
    } else if (msg.type === "error") {
      alert(msg.message || "Listen mode error");
      stopListenMode();
    }
  };

  listenWs.onerror = () => {
    if (isListenActive) {
      alert("Listen कनेक्शन टूट गया। कृपया दोबारा चालू करें।");
      stopListenMode();
    }
  };

  listenWs.onclose = () => {
    if (isListenActive) {
      setListenUI(false);
    }
    listenWs = null;
  };
}

listenBtn.addEventListener("click", () => {
  if (isListenActive) {
    stopListenMode();
  } else {
    startListenMode();
  }
});

/* Manual Push-to-Talk (Left Button) */
async function startPttRecording() {
  if (isBusy || isPttRecording || isListenActive) return;
  const srcMeta = getLangMeta(langA);
  if (srcMeta.has_asr === false) {
    alert(`${srcMeta.hindi_name || srcMeta.name} के लिए बोलकर इनपुट उपलब्ध नहीं है — कृपया नीचे टेक्स्ट लिखकर अनुवाद करें।`);
    return;
  }

  isPttRecording = true;
  pttA.classList.add("active");
  setLed("recording");
  const srcLabel = srcMeta.hindi_name || srcMeta.native_name || srcMeta.name;
  listeningLabel.textContent = `सुन रहा हूँ (${srcLabel})... बोलने के बाद छोड़ें`;
  listeningBanner.classList.remove("hidden");

  try {
    const res = await fetch("/api/ptt/start", { method: "POST" });
    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      alert(formatApiError(errData.detail, "Unable to start microphone"));
      resetPttUI();
      setLed("ready");
    }
  } catch (err) {
    console.error("Failed to start PTT:", err);
    resetPttUI();
    setLed("ready");
  }
}

function resetPttUI() {
  pttA.classList.remove("active");
  listeningBanner.classList.add("hidden");
  isPttRecording = false;
}

async function stopPttAndTranslate() {
  if (!isPttRecording || isBusy) return;
  resetPttUI();
  isBusy = true;
  setLed("busy");
  pttA.disabled = true;
  listenBtn.disabled = true;

  try {
    const res = await fetch("/api/ptt/stop", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        src_lang: langA,
        tgt_lang: langB,
        speed: voiceSpeed,
        voice_profile: getVoiceProfile(langB),
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      alert(formatApiError(data.detail, "Translation failed"));
    } else if (data.source_text) {
      appendBubble(data);
    }
  } catch (err) {
    console.error("PTT translation error:", err);
  } finally {
    isBusy = false;
    setLed("ready");
    pttA.disabled = isListenActive;
    listenBtn.disabled = false;
  }
}

pttA.addEventListener("pointerdown", (e) => {
  e.preventDefault();
  startPttRecording();
});

const stopPttAHandler = () => {
  if (isPttRecording) {
    stopPttAndTranslate();
  }
};
pttA.addEventListener("pointerup", stopPttAHandler);
pttA.addEventListener("pointercancel", stopPttAHandler);
pttA.addEventListener("pointerleave", stopPttAHandler);

// Hardware keyboard shortcuts: Hold [H] to speak (Lang A), Press [L] to toggle Listen ON/OFF
window.addEventListener("keydown", (e) => {
  const tag = (document.activeElement && document.activeElement.tagName) || "";
  const isTyping = ["INPUT", "TEXTAREA", "SELECT"].includes(tag);
  const authOpen = authOverlay && !authOverlay.classList.contains("hidden");
  const wizardOpen = setupWizardOverlay && !setupWizardOverlay.classList.contains("hidden");
  if (isTyping || e.repeat || !settingsOverlay.classList.contains("hidden") || authOpen || wizardOpen) {
    return;
  }
  const key = e.key.toLowerCase();
  if (key === "h") {
    startPttRecording();
  } else if (key === "l") {
    listenBtn.click();
  } else if (key === "c") {
    const camTab = document.querySelector('.tab-btn[data-tab="camera"]');
    if (camTab) camTab.click();
  } else if (key === "t") {
    const toolsTab = document.querySelector('.tab-btn[data-tab="tools"]');
    if (toolsTab) toolsTab.click();
  }
});

window.addEventListener("keyup", (e) => {
  if (document.activeElement === textInput) return;
  if (e.key.toLowerCase() === "h" && isPttRecording) {
    stopPttAndTranslate();
  }
});

// Text translation handler
async function translateText(text, srcLang, tgtLang) {
  if (!text.trim() || isBusy) return;
  isBusy = true;
  setLed("busy");
  try {
    const res = await fetch("/api/translate_text", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text,
        src_lang: srcLang,
        tgt_lang: tgtLang,
        speed: voiceSpeed,
        voice_profile: getVoiceProfile(tgtLang),
      }),
    });
    const data = await res.json();
    if (res.ok) {
      appendBubble(data);
    } else {
      alert(formatApiError(data.detail, "Text translation failed"));
    }
  } finally {
    isBusy = false;
    setLed(isListenActive ? "recording" : "ready");
  }
}

textForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const val = textInput.value;
  if (!val.trim()) return;
  textInput.value = "";
  const isAToB = textDirection.value === "a_to_b";
  await translateText(val, isAToB ? langA : langB, isAToB ? langB : langA);
});

// Screen Tabs
document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
    if (btn.dataset.tab === "phrases") {
      stopCameraStream();
      stopWorldClockTimer();
      loadPhrasebookForPrimary();
    } else if (btn.dataset.tab === "camera") {
      stopWorldClockTimer();
      fetchOcrStatus();
      loadOcrHistory();
    } else if (btn.dataset.tab === "tools") {
      stopCameraStream();
      initToolsTab();
      startWorldClockTimer();
    } else {
      stopCameraStream();
      stopWorldClockTimer();
    }
  });
});

/* 5-8 MP Camera OCR & Translate */
async function fetchOcrStatus() {
  if (!ocrStatusLine) return;
  try {
    const res = await fetch("/api/ocr/status");
    const data = await res.json();
    ocrStatusLine.textContent = data.message || "OCR स्थिति उपलब्ध नहीं है।";
    ocrStatusLine.classList.toggle("ok", Boolean(data.available));
    ocrStatusLine.classList.toggle("warn", !data.available);
  } catch (err) {
    ocrStatusLine.textContent = "OCR सर्वर स्थिति लोड नहीं हो सकी।";
    ocrStatusLine.classList.add("warn");
  }
}

function stopCameraStream() {
  if (cameraStream) {
    cameraStream.getTracks().forEach((t) => t.stop());
    cameraStream = null;
  }
  if (cameraVideo) {
    cameraVideo.srcObject = null;
    cameraVideo.classList.add("hidden");
  }
  if (ocrScanFrame) ocrScanFrame.classList.add("hidden");
  if (toggleCameraBtn) toggleCameraBtn.textContent = "📷 कैमरा";
  if (captureOcrBtn) captureOcrBtn.disabled = true;
  if (ocrPreviewImg && ocrPreviewImg.classList.contains("hidden") && ocrPlaceholder) {
    ocrPlaceholder.classList.remove("hidden");
  }
}

async function startCameraStream() {
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    alert("इस ब्राउज़र में लाइव कैमरा सपोर्ट उपलब्ध नहीं है — कृपया 'फोटो' बटन से इमेज चुनें।");
    return;
  }
  const is8Mp = !cameraProfileSelect || cameraProfileSelect.value === "8mp";
  const targetW = is8Mp ? 3264 : 2560;
  const targetH = is8Mp ? 2448 : 1920;
  try {
    stopCameraStream();
    cameraStream = await navigator.mediaDevices.getUserMedia({
      video: {
        facingMode: "environment",
        width: { ideal: targetW },
        height: { ideal: targetH },
      },
      audio: false,
    });
    cameraVideo.srcObject = cameraStream;
    cameraVideo.classList.remove("hidden");
    ocrPreviewImg.classList.add("hidden");
    ocrPlaceholder.classList.add("hidden");
    ocrScanFrame.classList.remove("hidden");
    toggleCameraBtn.textContent = "⏹ बंद";
    captureOcrBtn.disabled = false;
  } catch (err) {
    alert(`कैमरा नहीं खुल सका: ${err.message || err}`);
  }
}

if (toggleCameraBtn) {
  toggleCameraBtn.addEventListener("click", () => {
    if (cameraStream) {
      stopCameraStream();
    } else {
      startCameraStream();
    }
  });
}

if (cameraProfileSelect) {
  cameraProfileSelect.addEventListener("change", () => {
    if (cameraStream) startCameraStream();
  });
}

async function sendImageForOcr(dataUrl) {
  if (!dataUrl || isBusy) return;
  isBusy = true;
  setLed("busy");
  if (captureOcrBtn) captureOcrBtn.disabled = Boolean(!cameraStream);
  ocrStatusLine.textContent = "इमेज स्कैन व अनुवाद हो रहा है...";
  ocrStatusLine.classList.remove("ok", "warn");

  const isAToB = !ocrDirection || ocrDirection.value === "a_to_b";
  const srcLang = isAToB ? langA : langB;
  const tgtLang = isAToB ? langB : langA;
  const profile = cameraProfileSelect ? cameraProfileSelect.value : "8mp";

  try {
    const res = await fetch("/api/ocr_translate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        image_b64: dataUrl,
        src_lang: srcLang,
        tgt_lang: tgtLang,
        speed: voiceSpeed,
        voice_profile: getVoiceProfile(tgtLang),
        camera_profile: profile,
        save_history: saveOcrHistory,
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      const msg = formatApiError(data.detail, "OCR अनुवाद विफल रहा।");
      ocrStatusLine.textContent = msg;
      ocrStatusLine.classList.add("warn");
      return;
    }

    const ocrMeta = data.ocr || {};
    const mpLabel = ocrMeta.orig_mp ? `${ocrMeta.orig_mp} MP` : profile.toUpperCase();
    ocrStatusLine.textContent = `स्कैन पूरा (${mpLabel} • ${ocrMeta.backend || "ocr"} • ${ocrMeta.ocr_ms || 0} ms)`;
    ocrStatusLine.classList.add("ok");

    if (!data.source_text) {
      ocrResultCard.classList.add("hidden");
      ocrStatusLine.textContent = "फोटो में कोई स्पष्ट टेक्स्ट नहीं मिला — दोबारा साफ़ फोटो लें।";
      ocrStatusLine.classList.remove("ok");
      ocrStatusLine.classList.add("warn");
      return;
    }

    ocrResultMeta.textContent = `${srcLang.toUpperCase()} → ${tgtLang.toUpperCase()} • ${ocrMeta.orig_width}×${ocrMeta.orig_height} (${mpLabel})`;
    ocrResultSrc.textContent = data.source_text;
    ocrResultTgt.textContent = data.translated_text;
    lastOcrAudioB64 = data.audio_wav_b64 || "";
    ocrPlayBtn.style.display = lastOcrAudioB64 ? "inline-flex" : "none";
    ocrResultCard.classList.remove("hidden");

    appendBubble(data);
    if (saveOcrHistory) {
      loadOcrHistory();
    }
  } catch (err) {
    ocrStatusLine.textContent = `नेटवर्क/सर्वर त्रुटि: ${err.message || err}`;
    ocrStatusLine.classList.add("warn");
  } finally {
    isBusy = false;
    setLed(isListenActive ? "recording" : "ready");
    if (captureOcrBtn) captureOcrBtn.disabled = !cameraStream;
  }
}

if (captureOcrBtn) {
  captureOcrBtn.addEventListener("click", () => {
    if (!cameraStream || !cameraVideo.videoWidth) return;
    ocrCanvas.width = cameraVideo.videoWidth;
    ocrCanvas.height = cameraVideo.videoHeight;
    const ctx = ocrCanvas.getContext("2d");
    ctx.drawImage(cameraVideo, 0, 0, ocrCanvas.width, ocrCanvas.height);
    const dataUrl = ocrCanvas.toDataURL("image/jpeg", 0.92);
    ocrPreviewImg.src = dataUrl;
    ocrPreviewImg.classList.remove("hidden");
    ocrPlaceholder.classList.add("hidden");
    stopCameraStream();
    sendImageForOcr(dataUrl);
  });
}

if (ocrFileInput) {
  ocrFileInput.addEventListener("change", () => {
    const file = ocrFileInput.files && ocrFileInput.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const dataUrl = String(reader.result || "");
      stopCameraStream();
      ocrPreviewImg.src = dataUrl;
      ocrPreviewImg.classList.remove("hidden");
      ocrPlaceholder.classList.add("hidden");
      sendImageForOcr(dataUrl);
    };
    reader.readAsDataURL(file);
    ocrFileInput.value = "";
  });
}

if (ocrPlayBtn) {
  ocrPlayBtn.addEventListener("click", () => {
    if (lastOcrAudioB64) playBase64Wav(lastOcrAudioB64);
  });
}

/* OCR Photo History */
if (saveHistoryToggle) {
  saveHistoryToggle.checked = saveOcrHistory;
  saveHistoryToggle.addEventListener("change", () => {
    saveOcrHistory = saveHistoryToggle.checked;
    localStorage.setItem("translator_save_ocr_history", saveOcrHistory ? "1" : "0");
  });
}

async function loadOcrHistory() {
  if (!ocrHistoryList) return;
  try {
    const res = await fetch("/api/ocr/history?limit=30");
    if (!res.ok) return;
    const data = await res.json();
    const entries = data.entries || [];
    ocrHistoryList.innerHTML = "";
    if (entries.length === 0) {
      ocrHistoryList.innerHTML = `<div class="ocr-history-empty">अभी कोई फोटो इतिहास नहीं है।</div>`;
      return;
    }
    entries.forEach((entry) => {
      const card = document.createElement("div");
      card.className = "ocr-history-item";

      if (entry.has_thumb) {
        const img = document.createElement("img");
        img.className = "ocr-history-thumb";
        img.src = `/api/ocr/history/${encodeURIComponent(entry.id)}/thumb`;
        img.alt = "OCR";
        card.appendChild(img);
      } else {
        const ph = document.createElement("div");
        ph.className = "ocr-history-thumb";
        card.appendChild(ph);
      }

      const body = document.createElement("div");
      body.className = "ocr-history-body";
      const meta = document.createElement("div");
      meta.className = "ocr-history-meta";
      meta.textContent = `${String(entry.src_lang || "").toUpperCase()}→${String(entry.tgt_lang || "").toUpperCase()} • ${entry.created_at || ""}`;
      const src = document.createElement("div");
      src.className = "ocr-history-src";
      src.textContent = entry.source_text || "";
      const tgt = document.createElement("div");
      tgt.className = "ocr-history-tgt";
      tgt.textContent = entry.translated_text || "";
      body.appendChild(meta);
      body.appendChild(src);
      body.appendChild(tgt);
      card.appendChild(body);

      const actions = document.createElement("div");
      actions.className = "ocr-history-actions";
      const playBtn = document.createElement("button");
      playBtn.type = "button";
      playBtn.className = "history-icon-btn";
      playBtn.title = "सुनें";
      playBtn.textContent = "🔊";
      playBtn.addEventListener("click", () => speakTextDirectly(entry.translated_text, entry.tgt_lang, playBtn));

      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "history-icon-btn del";
      delBtn.title = "हटाएँ";
      delBtn.textContent = "✕";
      delBtn.addEventListener("click", async () => {
        await fetch(`/api/ocr/history/${encodeURIComponent(entry.id)}`, { method: "DELETE" });
        loadOcrHistory();
      });

      actions.appendChild(playBtn);
      actions.appendChild(delBtn);
      card.appendChild(actions);
      ocrHistoryList.appendChild(card);
    });
  } catch (err) {
    console.warn("Failed to load OCR history:", err);
  }
}

if (clearOcrHistoryBtn) {
  clearOcrHistoryBtn.addEventListener("click", async () => {
    const ok = await showConfirmModal("क्या आप सारा फोटो इतिहास हमेशा के लिए मिटाना चाहते हैं?", true);
    if (!ok) return;
    await fetch("/api/ocr/history/clear", { method: "POST" });
    loadOcrHistory();
  });
}

/* Travel Tools: World Clock / Currency Converter / Unit Conversion */
const WORLD_CITIES = [
  { id: "Asia/Kolkata", label: "नई दिल्ली (India)" },
  { id: "Europe/London", label: "लंदन (UK)" },
  { id: "America/New_York", label: "न्यूयॉर्क (USA)" },
  { id: "Asia/Tokyo", label: "टोक्यो (Japan)" },
  { id: "Asia/Dubai", label: "दुबई (UAE)" },
  { id: "Europe/Paris", label: "पेरिस (France)" },
  { id: "Europe/Madrid", label: "मैड्रिड (Spain)" },
  { id: "Asia/Singapore", label: "सिंगापुर" },
  { id: "Asia/Bangkok", label: "बैंकॉक (Thailand)" },
  { id: "Australia/Sydney", label: "सिडनी (Australia)" },
  { id: "Europe/Berlin", label: "बर्लिन (Germany)" },
  { id: "America/Toronto", label: "टोरंटो (Canada)" },
];

const DEFAULT_CLOCK_CITIES = ["Asia/Kolkata", "Europe/London", "America/New_York", "Asia/Tokyo"];
let savedClockCities = DEFAULT_CLOCK_CITIES.slice();
try {
  const parsed = JSON.parse(localStorage.getItem("translator_world_clocks") || "null");
  if (Array.isArray(parsed) && parsed.length > 0) savedClockCities = parsed;
} catch {
  savedClockCities = DEFAULT_CLOCK_CITIES.slice();
}

let clockTimerId = null;
let toolsInitialized = false;

const FALLBACK_RATES = {
  USD: 1.0, INR: 84.5, EUR: 0.92, GBP: 0.79, JPY: 154.0, AED: 3.67,
  THB: 34.5, SGD: 1.34, CAD: 1.4, AUD: 1.54, CHF: 0.88, CNY: 7.24, SAR: 3.75, KRW: 1395.0,
};
let currencyRates = { ...FALLBACK_RATES };

const UNIT_DEFS = {
  length: {
    base: "m",
    units: { m: { label: "m (मीटर)", factor: 1 }, km: { label: "km (किमी)", factor: 1000 }, cm: { label: "cm (सेमी)", factor: 0.01 }, mi: { label: "mi (मील)", factor: 1609.344 }, ft: { label: "ft (फ़ुट)", factor: 0.3048 }, in: { label: "in (इंच)", factor: 0.0254 } },
    defaults: ["km", "mi"],
  },
  weight: {
    base: "kg",
    units: { kg: { label: "kg (किलो)", factor: 1 }, g: { label: "g (ग्राम)", factor: 0.001 }, lb: { label: "lb (पाउंड)", factor: 0.453592 }, oz: { label: "oz (औंस)", factor: 0.0283495 } },
    defaults: ["kg", "lb"],
  },
  temp: {
    units: { C: { label: "°C (सेल्सियस)" }, F: { label: "°F (फ़ारेनहाइट)" }, K: { label: "K (केल्विन)" } },
    defaults: ["C", "F"],
  },
  volume: {
    base: "L",
    units: { L: { label: "L (लीटर)", factor: 1 }, mL: { label: "mL (मिली)", factor: 0.001 }, gal: { label: "gal (गैलन US)", factor: 3.78541 }, floz: { label: "fl oz", factor: 0.0295735 } },
    defaults: ["L", "gal"],
  },
  speed: {
    base: "kmh",
    units: { kmh: { label: "km/h", factor: 1 }, mph: { label: "mph", factor: 1.609344 }, ms: { label: "m/s", factor: 3.6 } },
    defaults: ["kmh", "mph"],
  },
};

const clockCitySelect = document.getElementById("clockCitySelect");
const addClockCityBtn = document.getElementById("addClockCityBtn");
const clockList = document.getElementById("clockList");
const currencyAmount = document.getElementById("currencyAmount");
const currencyFrom = document.getElementById("currencyFrom");
const currencyTo = document.getElementById("currencyTo");
const swapCurrencyBtn = document.getElementById("swapCurrencyBtn");
const currencyResult = document.getElementById("currencyResult");
const currencyUpdated = document.getElementById("currencyUpdated");
const refreshRatesBtn = document.getElementById("refreshRatesBtn");
const unitCategory = document.getElementById("unitCategory");
const unitValue = document.getElementById("unitValue");
const unitFrom = document.getElementById("unitFrom");
const unitTo = document.getElementById("unitTo");
const swapUnitBtn = document.getElementById("swapUnitBtn");
const unitResult = document.getElementById("unitResult");

document.querySelectorAll(".tools-subtab").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tools-subtab").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tool-pane").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    const pane = document.getElementById(`tool-${btn.dataset.tool}`);
    if (pane) pane.classList.add("active");
  });
});

function renderWorldClocks() {
  if (!clockList) return;
  const now = new Date();
  clockList.innerHTML = "";
  savedClockCities.forEach((tz) => {
    const meta = WORLD_CITIES.find((c) => c.id === tz) || { id: tz, label: tz };
    let timeStr = "--:--:--";
    let dateStr = "";
    try {
      timeStr = new Intl.DateTimeFormat("en-IN", { timeZone: tz, hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: true }).format(now);
      dateStr = new Intl.DateTimeFormat("en-IN", { timeZone: tz, weekday: "short", day: "numeric", month: "short" }).format(now);
    } catch {
      timeStr = now.toLocaleTimeString();
    }

    const card = document.createElement("div");
    card.className = "clock-card";
    card.innerHTML = `<div><div class="clock-city"></div><div class="clock-date"></div></div><div class="clock-right"><div class="clock-time"></div></div>`;
    card.querySelector(".clock-city").textContent = meta.label;
    card.querySelector(".clock-date").textContent = dateStr;
    card.querySelector(".clock-time").textContent = timeStr;

    if (savedClockCities.length > 1) {
      const rmBtn = document.createElement("button");
      rmBtn.type = "button";
      rmBtn.className = "clock-remove-btn";
      rmBtn.textContent = "✕";
      rmBtn.title = "हटाएँ";
      rmBtn.addEventListener("click", () => {
        savedClockCities = savedClockCities.filter((c) => c !== tz);
        localStorage.setItem("translator_world_clocks", JSON.stringify(savedClockCities));
        renderWorldClocks();
      });
      card.querySelector(".clock-right").appendChild(rmBtn);
    }
    clockList.appendChild(card);
  });
}

function startWorldClockTimer() {
  renderWorldClocks();
  if (!clockTimerId) {
    clockTimerId = setInterval(renderWorldClocks, 1000);
  }
}

function stopWorldClockTimer() {
  if (clockTimerId) {
    clearInterval(clockTimerId);
    clockTimerId = null;
  }
}

function populateCurrencyDropdowns() {
  if (!currencyFrom || !currencyTo) return;
  const codes = Object.keys(currencyRates);
  const prevFrom = currencyFrom.value || "INR";
  const prevTo = currencyTo.value || "USD";
  [currencyFrom, currencyTo].forEach((sel) => {
    sel.innerHTML = "";
    codes.forEach((code) => {
      const opt = document.createElement("option");
      opt.value = code;
      opt.textContent = code;
      sel.appendChild(opt);
    });
  });
  currencyFrom.value = currencyRates[prevFrom] ? prevFrom : "INR";
  currencyTo.value = currencyRates[prevTo] ? prevTo : "USD";
  updateCurrencyResult();
}

function updateCurrencyResult() {
  if (!currencyAmount || !currencyResult) return;
  const amt = parseFloat(currencyAmount.value);
  const from = currencyFrom.value;
  const to = currencyTo.value;
  if (Number.isNaN(amt) || !currencyRates[from] || !currencyRates[to]) {
    currencyResult.textContent = "—";
    return;
  }
  const usd = amt / currencyRates[from];
  const converted = usd * currencyRates[to];
  const formatted = converted >= 1000 ? converted.toLocaleString("en-IN", { maximumFractionDigits: 2 }) : converted.toFixed(2);
  currencyResult.textContent = `${amt} ${from} = ${formatted} ${to}`;
}

async function loadRatesFromBackend() {
  try {
    const res = await fetch("/api/tools/rates");
    if (!res.ok) return;
    const data = await res.json();
    if (data.rates) {
      currencyRates = data.rates;
      if (currencyUpdated) currencyUpdated.textContent = `रेट: ${data.updated_at || "ऑफलाइन"}`;
      populateCurrencyDropdowns();
    }
  } catch {
    populateCurrencyDropdowns();
  }
}

function populateUnitDropdowns() {
  if (!unitCategory || !unitFrom || !unitTo) return;
  const def = UNIT_DEFS[unitCategory.value] || UNIT_DEFS.length;
  const keys = Object.keys(def.units);
  [unitFrom, unitTo].forEach((sel) => {
    sel.innerHTML = "";
    keys.forEach((k) => {
      const opt = document.createElement("option");
      opt.value = k;
      opt.textContent = def.units[k].label;
      sel.appendChild(opt);
    });
  });
  unitFrom.value = def.defaults[0];
  unitTo.value = def.defaults[1];
  updateUnitResult();
}

function updateUnitResult() {
  if (!unitCategory || !unitValue || !unitResult) return;
  const cat = unitCategory.value;
  const val = parseFloat(unitValue.value);
  const from = unitFrom.value;
  const to = unitTo.value;
  if (Number.isNaN(val)) {
    unitResult.textContent = "—";
    return;
  }
  let out = val;
  if (cat === "temp") {
    let c = val;
    if (from === "F") c = ((val - 32) * 5) / 9;
    else if (from === "K") c = val - 273.15;
    if (to === "C") out = c;
    else if (to === "F") out = (c * 9) / 5 + 32;
    else if (to === "K") out = c + 273.15;
  } else {
    const def = UNIT_DEFS[cat];
    const baseVal = val * def.units[from].factor;
    out = baseVal / def.units[to].factor;
  }
  const formatted = Math.abs(out) >= 1000 ? out.toLocaleString("en-IN", { maximumFractionDigits: 3 }) : Number(out.toFixed(4));
  unitResult.textContent = `${val} ${from} = ${formatted} ${to}`;
}

function initToolsTab() {
  if (toolsInitialized) return;
  toolsInitialized = true;

  if (clockCitySelect) {
    clockCitySelect.innerHTML = "";
    WORLD_CITIES.forEach((c) => {
      const opt = document.createElement("option");
      opt.value = c.id;
      opt.textContent = c.label;
      clockCitySelect.appendChild(opt);
    });
  }
  if (addClockCityBtn) {
    addClockCityBtn.addEventListener("click", () => {
      const tz = clockCitySelect.value;
      if (tz && !savedClockCities.includes(tz)) {
        savedClockCities.push(tz);
        localStorage.setItem("translator_world_clocks", JSON.stringify(savedClockCities));
        renderWorldClocks();
      }
    });
  }

  if (currencyAmount) currencyAmount.addEventListener("input", updateCurrencyResult);
  if (currencyFrom) currencyFrom.addEventListener("change", updateCurrencyResult);
  if (currencyTo) currencyTo.addEventListener("change", updateCurrencyResult);
  if (swapCurrencyBtn) {
    swapCurrencyBtn.addEventListener("click", () => {
      const tmp = currencyFrom.value;
      currencyFrom.value = currencyTo.value;
      currencyTo.value = tmp;
      updateCurrencyResult();
    });
  }
  if (refreshRatesBtn) {
    refreshRatesBtn.addEventListener("click", async () => {
      refreshRatesBtn.disabled = true;
      refreshRatesBtn.textContent = "...";
      try {
        const res = await fetch("/api/tools/rates/refresh", { method: "POST" });
        const data = await res.json();
        if (res.ok && data.rates) {
          currencyRates = data.rates;
          currencyUpdated.textContent = `अपडेट: ${data.updated_at}`;
          updateCurrencyResult();
        } else {
          currencyUpdated.textContent = formatApiError(data.detail, "ऑफलाइन रेट सक्रिय हैं");
        }
      } catch {
        currencyUpdated.textContent = "इंटरनेट उपलब्ध नहीं (ऑफलाइन रेट सक्रिय)";
      } finally {
        refreshRatesBtn.disabled = false;
        refreshRatesBtn.textContent = "↻ अपडेट";
      }
    });
  }

  if (unitCategory) unitCategory.addEventListener("change", populateUnitDropdowns);
  if (unitValue) unitValue.addEventListener("input", updateUnitResult);
  if (unitFrom) unitFrom.addEventListener("change", updateUnitResult);
  if (unitTo) unitTo.addEventListener("change", updateUnitResult);
  if (swapUnitBtn) {
    swapUnitBtn.addEventListener("click", () => {
      const tmp = unitFrom.value;
      unitFrom.value = unitTo.value;
      unitTo.value = tmp;
      updateUnitResult();
    });
  }

  loadRatesFromBackend();
  populateUnitDropdowns();
}

/* Vakya (Single-Language Primary Sentences + Play Button) */
async function loadPhrasebookForPrimary() {
  const targetLang = langA;
  if (phraseCacheByLang[targetLang]) {
    renderPhrasebook(targetLang);
    return;
  }
  const listContainer = document.getElementById("phraseList");
  if (listContainer) {
    listContainer.innerHTML = `<div style="text-align:center;color:#94a3b8;padding:24px;font-size:13px;">वाक्य लोड हो रहे हैं...</div>`;
  }
  try {
    const res = await fetch(`/api/phrasebook?lang=${encodeURIComponent(targetLang)}`);
    const data = await res.json();
    phraseCacheByLang[targetLang] = data.entries || [];
    if (targetLang === langA) {
      renderPhrasebook(targetLang);
    }
  } catch (err) {
    console.warn("Failed to load phrasebook:", err);
  }
}

function renderPhrasebook(displayLang = langA) {
  const catContainer = document.getElementById("phraseCategories");
  const listContainer = document.getElementById("phraseList");
  const entries = phraseCacheByLang[displayLang] || [];
  const cats = ["All", ...new Set(entries.map((e) => e.category))];

  catContainer.innerHTML = "";
  cats.forEach((cat) => {
    const chip = document.createElement("button");
    chip.className = `cat-chip ${cat === activeCategory ? "active" : ""}`;
    chip.textContent = cat;
    chip.type = "button";
    chip.addEventListener("click", () => {
      activeCategory = cat;
      renderPhrasebook(displayLang);
    });
    catContainer.appendChild(chip);
  });

  listContainer.innerHTML = "";
  const filtered =
    activeCategory === "All"
      ? entries
      : entries.filter((e) => e.category === activeCategory);

  filtered.forEach((item) => {
    const card = document.createElement("div");
    card.className = "phrase-card";

    const textDiv = document.createElement("div");
    textDiv.className = "phrase-single-text";
    textDiv.textContent = item.text;

    const playBtn = document.createElement("button");
    playBtn.type = "button";
    playBtn.className = "phrase-play-btn";
    playBtn.title = "वाक्य सुनें";
    playBtn.textContent = "▶";
    playBtn.addEventListener("click", () => speakTextDirectly(item.text, displayLang, playBtn));

    card.appendChild(textDiv);
    card.appendChild(playBtn);
    listContainer.appendChild(card);
  });
}

rebuildLanguageDropdowns();
initAuthFlow();
setInterval(fetchStatus, 5000);

/* Default English Auth (Login + Registration) & 2-Step Language Setup Wizard */
function showAuthMsg(el, text, kind = "error") {
  if (!el) return;
  if (!text) {
    el.classList.add("hidden");
    el.textContent = "";
    return;
  }
  el.textContent = text;
  el.className = `auth-message ${kind}`;
}

function switchAuthTab(mode) {
  const isLogin = mode === "login";
  if (authTabLogin) authTabLogin.classList.toggle("active", isLogin);
  if (authTabRegister) authTabRegister.classList.toggle("active", !isLogin);
  if (loginForm) loginForm.classList.toggle("hidden", !isLogin);
  if (registerForm) registerForm.classList.toggle("hidden", isLogin);
  if (authSubtitle) authSubtitle.textContent = isLogin ? "Sign in to continue" : "Create your offline account";
  showAuthMsg(authMessage, "");
}

function applyAuthenticatedUser(user) {
  currentUser = user;
  if (!user) {
    if (authOverlay) authOverlay.classList.remove("hidden");
    if (setupWizardOverlay) setupWizardOverlay.classList.add("hidden");
    if (hardwareControls) hardwareControls.classList.add("hidden");
    switchAuthTab("login");
    return;
  }

  if (accountUserName) accountUserName.textContent = user.full_name || user.username || "User";
  if (accountUserHandle) {
    const parts = [user.username, user.mobile].filter(Boolean);
    accountUserHandle.textContent = parts.join(" • ");
  }

  if (authOverlay) authOverlay.classList.add("hidden");

  if (user.needs_language_setup) {
    if (hardwareControls) hardwareControls.classList.add("hidden");
    openSetupWizard(user.setup_step === 2 ? "target" : "base");
  } else {
    if (setupWizardOverlay) setupWizardOverlay.classList.add("hidden");
    if (hardwareControls) hardwareControls.classList.remove("hidden");
    if (user.base_lang && installedLanguages[user.base_lang]) {
      langA = user.base_lang;
    }
    if (user.target_lang && installedLanguages[user.target_lang] && user.target_lang !== langA) {
      langB = user.target_lang;
    }
    rebuildLanguageDropdowns();
  }
}

async function ensureCatalogLoaded(force = false) {
  if (!force && catalogLanguages && catalogLanguages.length > 0) return;
  try {
    const res = await fetch("/api/languages");
    const data = await res.json();
    if (res.ok && data.catalog) {
      catalogLanguages = data.catalog;
      installedLanguages = data.installed || installedLanguages;
    }
  } catch (err) {
    console.warn("Could not load language catalog:", err);
  }
}

async function openSetupWizard(step) {
  wizardActiveStep = step === "target" ? "target" : "base";
  wizardSelectedCode = null;
  if (setupWizardOverlay) setupWizardOverlay.classList.remove("hidden");
  showAuthMsg(wizardMessage, "");
  await ensureCatalogLoaded(true);

  const isBase = wizardActiveStep === "base";
  if (wizardStepBadge) wizardStepBadge.textContent = isBase ? "Step 1 of 2" : "Step 2 of 2";
  if (wizardTitle) {
    wizardTitle.textContent = isBase
      ? "Choose Your Default Language"
      : "Choose Communication Language";
  }
  if (wizardDesc) {
    wizardDesc.textContent = isBase
      ? "Select the language you know best. It will be installed for offline use."
      : "Select the second language you want to communicate in and translate to.";
  }
  if (wizardContinueBtn) {
    wizardContinueBtn.disabled = true;
    wizardContinueBtn.textContent = isBase ? "Install & Continue" : "Install & Finish";
  }

  if (!wizardLangList) return;
  wizardLangList.innerHTML = "";
  const baseCode = currentUser ? currentUser.base_lang : null;
  const list = catalogLanguages.filter((item) => isBase || item.code !== baseCode);

  list.forEach((item) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "wizard-lang-item";

    const left = document.createElement("div");
    const nameEl = document.createElement("div");
    nameEl.className = "wizard-lang-name";
    nameEl.textContent = item.native_name && item.native_name !== item.name
      ? `${item.name} (${item.native_name})`
      : item.name;
    const subEl = document.createElement("div");
    subEl.className = "wizard-lang-sub";
    const caps = [];
    if (item.has_asr === false) caps.push("Text/Voice Out");
    if (item.has_tts === false) caps.push("Text Only");
    subEl.textContent = caps.length ? caps.join(" • ") : "Speech + Text + Voice";
    left.appendChild(nameEl);
    left.appendChild(subEl);

    const badge = document.createElement("span");
    badge.className = `wizard-lang-badge ${item.installed ? "installed" : ""}`;
    badge.textContent = item.installed
      ? "Installed"
      : item.size_mb > 0
      ? `~${item.size_mb} MB`
      : "Ready";

    btn.appendChild(left);
    btn.appendChild(badge);
    btn.addEventListener("click", () => {
      wizardLangList.querySelectorAll(".wizard-lang-item").forEach((el) => el.classList.remove("selected"));
      btn.classList.add("selected");
      wizardSelectedCode = item.code;
      if (wizardContinueBtn) wizardContinueBtn.disabled = false;
    });
    wizardLangList.appendChild(btn);
  });
}

async function initAuthFlow() {
  await fetchStatus();
  syncAllSavedVoicesToBackend();
  if (langA && installedLanguages[langA]) {
    loadPhrasebookForPrimary();
  }
  try {
    const res = await fetch("/api/auth/me");
    const data = await res.json();
    applyAuthenticatedUser(data.user || null);
  } catch {
    applyAuthenticatedUser(null);
  }
}

if (authTabLogin) authTabLogin.addEventListener("click", () => switchAuthTab("login"));
if (authTabRegister) authTabRegister.addEventListener("click", () => switchAuthTab("register"));
if (goToRegisterBtn) goToRegisterBtn.addEventListener("click", () => switchAuthTab("register"));
if (goToLoginBtn) goToLoginBtn.addEventListener("click", () => switchAuthTab("login"));

if (loginForm) {
  loginForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    showAuthMsg(authMessage, "");
    if (loginSubmitBtn) loginSubmitBtn.disabled = true;
    try {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          username: loginUsername.value.trim(),
          password: loginPassword.value,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        showAuthMsg(authMessage, formatApiError(data.detail, "Sign in failed."), "error");
        return;
      }
      loginPassword.value = "";
      await ensureCatalogLoaded(true);
      applyAuthenticatedUser(data.user);
    } catch {
      showAuthMsg(authMessage, "Cannot reach local server. Please try again.", "error");
    } finally {
      if (loginSubmitBtn) loginSubmitBtn.disabled = false;
    }
  });
}

// Digits-only enforcement for all mobile number fields
[regMobile, regAltMobile1, regAltMobile2].forEach((el) => {
  if (!el) return;
  el.addEventListener("input", () => {
    el.value = el.value.replace(/\D/g, "").slice(0, 10);
  });
});

if (registerForm) {
  registerForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    showAuthMsg(authMessage, "");

    const fullName = regFullName.value.trim();
    const username = regUsername.value.trim();
    const email = regEmail.value.trim();
    const mobile = regMobile.value.trim();
    const alt1 = regAltMobile1.value.trim();
    const alt2 = regAltMobile2.value.trim();
    const password = regPassword.value;
    const confirmPw = regConfirmPassword.value;

    const usernameRe = /^[a-zA-Z0-9_]{3,24}$/;
    const emailRe = /^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$/;
    const mobileRe = /^\d{10}$/;

    if (fullName.length < 2) {
      showAuthMsg(authMessage, "Please enter your full name (minimum 2 characters).", "error");
      return;
    }
    if (!usernameRe.test(username)) {
      showAuthMsg(authMessage, "Username must be 3-24 characters (letters, numbers, underscore only).", "error");
      return;
    }
    if (!emailRe.test(email)) {
      showAuthMsg(authMessage, "Please enter a valid email address (e.g. name@example.com).", "error");
      return;
    }
    if (!mobileRe.test(mobile)) {
      showAuthMsg(authMessage, "Primary mobile number must be exactly 10 digits.", "error");
      return;
    }
    if (alt1 && !mobileRe.test(alt1)) {
      showAuthMsg(authMessage, "Alternate mobile 1 must be exactly 10 digits.", "error");
      return;
    }
    if (alt2 && !mobileRe.test(alt2)) {
      showAuthMsg(authMessage, "Alternate mobile 2 must be exactly 10 digits.", "error");
      return;
    }
    if (alt1 && alt1 === mobile) {
      showAuthMsg(authMessage, "Alternate mobile 1 must be different from primary mobile.", "error");
      return;
    }
    if (alt2 && (alt2 === mobile || (alt1 && alt2 === alt1))) {
      showAuthMsg(authMessage, "Alternate mobile 2 must be different from other mobile numbers.", "error");
      return;
    }
    if (password.length < 6) {
      showAuthMsg(authMessage, "Password must be at least 6 characters.", "error");
      return;
    }
    if (password !== confirmPw) {
      showAuthMsg(authMessage, "Passwords do not match.", "error");
      return;
    }

    if (registerSubmitBtn) registerSubmitBtn.disabled = true;
    try {
      const res = await fetch("/api/auth/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          full_name: fullName,
          username,
          email,
          mobile,
          alt_mobile_1: alt1,
          alt_mobile_2: alt2,
          password,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        showAuthMsg(authMessage, formatApiError(data.detail, "Registration failed."), "error");
        return;
      }
      registerForm.reset();
      switchAuthTab("login");
      if (loginUsername) loginUsername.value = username;
      showAuthMsg(authMessage, "Account created successfully! Please sign in.", "success");
    } catch {
      showAuthMsg(authMessage, "Cannot reach local server. Please try again.", "error");
    } finally {
      if (registerSubmitBtn) registerSubmitBtn.disabled = false;
    }
  });
}

if (wizardContinueBtn) {
  wizardContinueBtn.addEventListener("click", async () => {
    if (!wizardSelectedCode) return;
    wizardContinueBtn.disabled = true;
    const origLabel = wizardContinueBtn.textContent;
    wizardContinueBtn.textContent = "Installing...";
    showAuthMsg(wizardMessage, "Installing selected language pack, please wait...", "info");
    try {
      const res = await fetch("/api/auth/setup_language", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ step: wizardActiveStep, code: wizardSelectedCode }),
      });
      const data = await res.json();
      if (!res.ok) {
        showAuthMsg(wizardMessage, formatApiError(data.detail, "Could not install language."), "error");
        wizardContinueBtn.disabled = false;
        wizardContinueBtn.textContent = origLabel;
        return;
      }
      if (data.catalog) catalogLanguages = data.catalog;
      if (data.installed) installedLanguages = data.installed;
      applyAuthenticatedUser(data.user);
    } catch {
      showAuthMsg(wizardMessage, "Cannot reach local Neo Translator server. Please run start_app.bat and try again.", "error");
      wizardContinueBtn.disabled = false;
      wizardContinueBtn.textContent = origLabel;
    }
  });
}

async function handleLogout() {
  try {
    await fetch("/api/auth/logout", { method: "POST" });
  } catch {
    // ignore
  }
  if (settingsOverlay) settingsOverlay.classList.add("hidden");
  applyAuthenticatedUser(null);
}

if (logoutBtn) logoutBtn.addEventListener("click", handleLogout);
if (wizardLogoutBtn) wizardLogoutBtn.addEventListener("click", handleLogout);
