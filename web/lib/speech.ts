export function speechSupported(): boolean {
  return typeof window !== "undefined" && "speechSynthesis" in window && "SpeechSynthesisUtterance" in window;
}

function pickVoice(lang: string): SpeechSynthesisVoice | null {
  const voices = window.speechSynthesis.getVoices();
  const exact = voices.filter((v) => v.lang.replace("_", "-").toLowerCase() === lang.toLowerCase());
  const base = lang.split("-")[0].toLowerCase();
  const loose = voices.filter((v) => v.lang.toLowerCase().startsWith(base));
  const pool = exact.length ? exact : loose;
  return pool.find((v) => !v.localService) ?? pool[0] ?? null;
}

export function hasVoice(lang: string): boolean {
  return speechSupported() && pickVoice(lang) !== null;
}

export function speak(text: string, lang: string, onEnd: () => void) {
  const synth = window.speechSynthesis;
  synth.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = lang;
  const v = pickVoice(lang);
  if (v) u.voice = v;
  u.onend = onEnd;
  u.onerror = onEnd;
  synth.speak(u);
}

export function stopSpeech() {
  if (speechSupported()) window.speechSynthesis.cancel();
}
