"use client";
import { createContext, useCallback, useContext, useEffect, useSyncExternalStore } from "react";
import type { Lang } from "./types";

export const LANGS: { code: Lang; label: string }[] = [
  { code: "en", label: "English" },
  { code: "hi", label: "हिन्दी" },
  { code: "kn", label: "ಕನ್ನಡ" },
  { code: "ta", label: "தமிழ்" },
  { code: "te", label: "తెలుగు" },
  { code: "mr", label: "मराठी" },
  { code: "gu", label: "ગુજરાતી" },
  { code: "bn", label: "বাংলা" },
];

const en = {
  inbox: "Inbox",
  howItWorks: "How it works",
  language: "Language",
  tagline: "Understand your GST notice. Find the mismatch. Reply on time.",
  heroSub: "Got a GST notice and not sure what it means? Get a plain-language explanation, find the invoices behind the mismatch and draft a reply to review with your CA.",
  trySample: "Try a sample notice",
  trySampleSub: "No sign-up. Takes about 15 seconds.",
  uploadNotice: "Upload your notice",
  uploadHint: "PDF, JPG or PNG. On a phone you can take a photo.",
  chooseFile: "Choose a file",
  takePhoto: "Take a photo",
  reading: "Reading your notice",
  sample: "Sample",
  how1t: "Understand",
  how1: "Know what the notice means, how serious it is and the last date to reply.",
  how2t: "Find the mismatch",
  how2: "Match your purchase register with GSTR-2B to see which invoices cause it.",
  how3t: "Reply on time",
  how3: "Get a draft reply and a supplier message to share, then check it with your CA.",
  privacy: "Your notice never leaves this session; nothing is stored on our servers.",
  disclaimer: "GST Nivaran gives guidance, not legal advice. Review replies with a qualified professional.",
  retry: "Try again",
  errorTitle: "Something went wrong",
  notFound: "We could not find this notice. It may have been deleted or opened on another device.",
  goHome: "Go to home",
  daysLeft: "days left",
  dayLeft: "day left",
  dueToday: "Due today",
  overdue: "days overdue",
  replyBy: "Reply by",
  addCalendar: "Add to calendar",
  extracted: "Details we found",
  looksWrong: "Looks wrong? Edit",
  done: "Done",
  explanation: "What this means",
  ifIgnored: "If you ignore it",
  readAloud: "Read aloud",
  stop: "Stop",
  steps: "What to do",
  documents: "Documents you need",
  sources: "Sources",
  findMismatch: "Find the mismatch",
  draftReply: "Draft reply",
  next: "Next steps",
  myNotices: "My notices",
  emptyInbox: "No notices yet",
  emptyInboxSub: "Try a sample notice or upload your own. It will be listed here, saved only in this browser.",
  statusNew: "New",
  statusReconciled: "Reconciled",
  statusDrafted: "Reply drafted",
  statusFiled: "Filed",
  markFiled: "Mark as filed",
  filed: "Filed",
  del: "Delete",
  open: "Open",
};

type Dict = typeof en;

const hi: Dict = {
  inbox: "इनबॉक्स",
  howItWorks: "यह कैसे काम करता है",
  language: "भाषा",
  tagline: "अपना GST नोटिस समझें। अंतर ढूंढें। समय पर जवाब दें।",
  heroSub: "GST नोटिस मिला और समझ नहीं आ रहा? सरल भाषा में मतलब जानें, अंतर वाले बिल ढूंढें और अपने CA के साथ देखने के लिए जवाब का मसौदा बनाएं।",
  trySample: "नमूना नोटिस आज़माएं",
  trySampleSub: "साइन-अप नहीं। लगभग 15 सेकंड।",
  uploadNotice: "अपना नोटिस अपलोड करें",
  uploadHint: "PDF, JPG या PNG। फोन पर फोटो ले सकते हैं।",
  chooseFile: "फ़ाइल चुनें",
  takePhoto: "फोटो लें",
  reading: "आपका नोटिस पढ़ा जा रहा है",
  sample: "नमूना",
  how1t: "समझें",
  how1: "जानें कि नोटिस का मतलब क्या है, कितना गंभीर है और जवाब की अंतिम तारीख क्या है।",
  how2t: "अंतर ढूंढें",
  how2: "खरीद रजिस्टर को GSTR-2B से मिलाएं और देखें कौन से बिल अंतर का कारण हैं।",
  how3t: "समय पर जवाब दें",
  how3: "जवाब का मसौदा और आपूर्तिकर्ता के लिए संदेश पाएं, फिर CA से जांच करवाएं।",
  privacy: "आपका नोटिस इस सत्र से बाहर नहीं जाता; हमारे सर्वर पर कुछ भी सहेजा नहीं जाता।",
  disclaimer: "GST निवारण मार्गदर्शन देता है, कानूनी सलाह नहीं। जवाब किसी योग्य पेशेवर से जांचवाएं।",
  retry: "फिर कोशिश करें",
  errorTitle: "कुछ गड़बड़ हो गई",
  notFound: "यह नोटिस नहीं मिला। हो सकता है इसे हटा दिया गया हो या किसी दूसरे डिवाइस पर खोला गया हो।",
  goHome: "होम पर जाएं",
  daysLeft: "दिन बाकी",
  dayLeft: "दिन बाकी",
  dueToday: "आज अंतिम दिन",
  overdue: "दिन की देरी",
  replyBy: "जवाब की अंतिम तारीख",
  addCalendar: "कैलेंडर में जोड़ें",
  extracted: "हमें मिली जानकारी",
  looksWrong: "गलत लग रहा है? बदलें",
  done: "हो गया",
  explanation: "इसका मतलब",
  ifIgnored: "अनदेखा करने पर",
  readAloud: "सुनें",
  stop: "रोकें",
  steps: "क्या करें",
  documents: "ज़रूरी दस्तावेज़",
  sources: "स्रोत",
  findMismatch: "अंतर ढूंढें",
  draftReply: "जवाब का मसौदा",
  next: "अगले कदम",
  myNotices: "मेरे नोटिस",
  emptyInbox: "अभी कोई नोटिस नहीं",
  emptyInboxSub: "नमूना नोटिस आज़माएं या अपना अपलोड करें। वह यहां दिखेगा, सिर्फ इस ब्राउज़र में सहेजा जाएगा।",
  statusNew: "नया",
  statusReconciled: "मिलान हुआ",
  statusDrafted: "जवाब तैयार",
  statusFiled: "दाखिल",
  markFiled: "दाखिल चिह्नित करें",
  filed: "दाखिल",
  del: "हटाएं",
  open: "खोलें",
};

export type TKey = keyof Dict;
const dicts: Partial<Record<Lang, Dict>> = { en, hi };

interface Ctx {
  lang: Lang;
  setLang: (l: Lang) => void;
  t: (k: TKey) => string;
}
const LangCtx = createContext<Ctx>({ lang: "en", setLang: () => {}, t: (k) => en[k] });

const STORE = "gstn.lang";
const EVT = "gstn-lang";

function subscribe(cb: () => void) {
  window.addEventListener(EVT, cb);
  return () => window.removeEventListener(EVT, cb);
}

export function LangProvider({ children }: { children: React.ReactNode }) {
  const saved = useSyncExternalStore(
    subscribe,
    () => localStorage.getItem(STORE),
    () => null,
  );
  const lang: Lang = LANGS.some((l) => l.code === saved) ? (saved as Lang) : "en";
  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);
  const setLang = useCallback((l: Lang) => {
    localStorage.setItem(STORE, l);
    window.dispatchEvent(new Event(EVT));
  }, []);
  const t = useCallback((k: TKey) => (dicts[lang] ?? en)[k] ?? en[k], [lang]);
  return <LangCtx.Provider value={{ lang, setLang, t }}>{children}</LangCtx.Provider>;
}

export const useLang = () => useContext(LangCtx);
