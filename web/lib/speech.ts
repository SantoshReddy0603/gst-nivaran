export function speechSupported(): boolean {
  return typeof window !== "undefined" && "speechSynthesis" in window && "SpeechSynthesisUtterance" in window;
}

function pickVoice(lang: string, localOnly = false): SpeechSynthesisVoice | null {
  const voices = window.speechSynthesis.getVoices().filter((v) => !localOnly || v.localService);
  const exact = voices.filter((v) => v.lang.replace("_", "-").toLowerCase() === lang.toLowerCase());
  const base = lang.split("-")[0].toLowerCase();
  const loose = voices.filter((v) => v.lang.toLowerCase().startsWith(base));
  const pool = exact.length ? exact : loose;
  return pool.find((v) => !v.localService) ?? pool[0] ?? null;
}

export function hasVoice(lang: string): boolean {
  return speechSupported() && pickVoice(lang) !== null;
}

// Browsers load their voices late: the first getVoices() is often empty, so wait for the list, up to 2 seconds.
export function voicesReady(): Promise<void> {
  if (!speechSupported()) return Promise.resolve();
  const synth = window.speechSynthesis;
  if (synth.getVoices().length) return Promise.resolve();
  return new Promise((done) => {
    const finish = () => {
      clearTimeout(timer);
      synth.removeEventListener("voiceschanged", finish);
      done();
    };
    const timer = setTimeout(finish, 2000);
    synth.addEventListener("voiceschanged", finish);
  });
}

let current: SpeechSynthesisUtterance | null = null; // kept here so the browser does not drop it while it is speaking

export function speak(text: string, lang: string, onEnd: () => void, localOnly = false) {
  const synth = window.speechSynthesis;
  if (synth.speaking || synth.pending) synth.cancel();
  const u = new SpeechSynthesisUtterance(text);
  current = u;
  u.lang = lang;
  const v = pickVoice(lang, localOnly);
  if (v) u.voice = v;
  u.onend = onEnd;
  u.onerror = (e) => {
    const stopped = e.error === "canceled" || e.error === "interrupted";
    // an online voice can fail on a weak network, so try one installed on the device
    if (!stopped && current === u && !localOnly && v && !v.localService && pickVoice(lang, true)) speak(text, lang, onEnd, true);
    else onEnd();
  };
  synth.speak(u);
}

export function stopSpeech() {
  if (speechSupported()) window.speechSynthesis.cancel();
}

// Speech to text, where the browser has it (Chrome, Edge, Safari). Not in the TypeScript DOM types yet.
interface Recogniser {
  lang: string; interimResults: boolean; maxAlternatives: number;
  onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onerror: (() => void) | null; onend: (() => void) | null;
  start(): void; abort(): void;
}
type RecogniserClass = new () => Recogniser;

const recogniser = (): RecogniserClass | undefined => {
  const w = window as unknown as { SpeechRecognition?: RecogniserClass; webkitSpeechRecognition?: RecogniserClass };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition;
};

export const canListen = (): boolean => typeof window !== "undefined" && !!recogniser();

// Listens for one sentence. onDone gets the text, or "" when nothing was heard. Returns a function that stops it.
export function listen(lang: string, onDone: (text: string) => void): () => void {
  const r = new (recogniser()!)();
  let text = "";
  let stopped = false;
  r.lang = lang;
  r.interimResults = false;
  r.maxAlternatives = 1;
  r.onresult = (e) => { text = e.results[0]?.[0]?.transcript ?? ""; };
  r.onerror = () => { text = ""; };
  r.onend = () => { if (!stopped) onDone(text.trim()); };
  r.start();
  return () => { stopped = true; r.abort(); };
}
