"""Plain-language explanation of a notice: templates (en, hi) plus optional model rewrite."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from datetime import datetime, timedelta, timezone
from typing import Annotated, Optional

from pydantic import BaseModel, Field

from . import drc07_langs, kb, ladder, llm
from .extract import FORMS
from .grounding import grounded
from .models import Citation, Deadline, Explanation, NoticeExtraction

IST = timezone(timedelta(hours=5, minutes=30))
SPEECH = {"en": "en-IN", "hi": "hi-IN", "kn": "kn-IN", "ta": "ta-IN", "te": "te-IN", "mr": "mr-IN",
          "gu": "gu-IN", "bn": "bn-IN"}
LANG_NAME = {"en": "English", "hi": "Hindi", "kn": "Kannada", "ta": "Tamil", "te": "Telugu",
             "mr": "Marathi", "gu": "Gujarati", "bn": "Bengali"}

# kb section ids and labels cited per form
CITES: dict[str, list[tuple[str, str]]] = {
    "ASMT-10": [("61", "Section 61, CGST Act"), ("16(2)(aa)", "Section 16(2)(aa), CGST Act")],
    "DRC-01A": [("74A", "Section 74A, CGST Act"), ("50", "Section 50, CGST Act")],
    "DRC-01": [("73", "Section 73, CGST Act"), ("74A", "Section 74A, CGST Act")],
    "DRC-01C": [("Rule 88D", "Rule 88D, CGST Rules"), ("50", "Section 50, CGST Act")],
    "DRC-01B": [("50", "Section 50, CGST Act")],
    "DRC-07": [("107", "Section 107, CGST Act"), ("161", "Section 161, CGST Act")],
    "REG-17": [("29 and Rule 21/21A/22", "Section 29 and Rule 22, CGST Act and Rules")],
    "GSTR-3A": [("46", "Section 46, CGST Act")],
}

RULE_TEXT = {
    "ASMT-10": ("30 days from service of notice (Section 61(3), Rule 99)",
                "नोटिस मिलने की तारीख़ से 30 दिन (धारा 61(3), नियम 99)"),
    "DRC-01A": ("Date written in the notice (Rule 142(1A) fixes no number of days)",
                "नोटिस में लिखी तारीख़ (नियम 142(1A) में दिनों की संख्या तय नहीं है)"),
    "DRC-01": ("Date stated in the notice (Rule 142(4))", "नोटिस में लिखी तारीख़ (नियम 142(4))"),
    "DRC-01C": ("7 days from the intimation (Rule 88D)", "सूचना मिलने से 7 दिन (नियम 88D)"),
    "DRC-01B": ("7 days from the intimation (Rule 88C; the rule text itself was not verified, the notice date governs)",
                "सूचना मिलने से 7 दिन (नियम 88C; नियम का मूल पाठ जाँचा नहीं गया, नोटिस की तारीख़ मान्य है)"),
    "DRC-07": ("Appeal within 3 months from the date the order is communicated (Section 107); counted here from the "
               "order date; if the order reached you later, your date may be later",
               "आदेश मिलने की तारीख़ से 3 महीने के भीतर अपील (धारा 107); यहाँ आदेश की तारीख़ से गिना गया है; आदेश देर से "
               "मिला हो तो आपकी तारीख़ बाद की हो सकती है"),
    "REG-17": ("7 working days from service of notice (Rule 22(1))",
               "नोटिस मिलने से 7 कार्य-दिवस (नियम 22(1))"),
}


def indian(v: float, decimals: int) -> str:
    """Indian digit grouping: 1234567.5 -> 12,34,567.50 (decimals=2)."""
    s = f"{abs(v):.{decimals}f}"
    whole, _, frac = s.partition(".")
    if len(whole) > 3:
        head, tail, parts = whole[:-3], whole[-3:], []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        whole = ",".join(([head] if head else []) + parts + [tail])
    return ("-" if v < 0 else "") + whole + ("." + frac if frac else "")


def money(v: Optional[float]) -> str:
    if v is None:
        return ""
    return "Rs " + indian(v, 0 if float(v).is_integer() else 2)


ISO_DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")


def human_date(iso: str) -> str:
    """2027-01-03 -> 3 Jan 2027; anything else is returned unchanged."""
    try:
        d = datetime.fromisoformat(iso).date()
    except ValueError:
        return iso
    return f"{d.day} {d.strftime('%b %Y')}"


def humanize_dates(t: "Texts") -> "Texts":
    sub = lambda s: ISO_DATE.sub(lambda m: human_date(m.group(0)), s)
    return Texts(headline=sub(t.headline), what_it_means=sub(t.what_it_means), if_ignored=sub(t.if_ignored),
                 steps=[sub(x) for x in t.steps], documents_needed=[sub(x) for x in t.documents_needed])


class Texts(BaseModel):
    headline: str = Field(max_length=200)
    what_it_means: str = Field(max_length=1200)
    if_ignored: str = Field(max_length=800)
    steps: list[Annotated[str, Field(max_length=400)]] = Field(max_length=10)
    documents_needed: list[Annotated[str, Field(max_length=300)]] = Field(max_length=12)


def _period(n: NoticeExtraction, hi: bool) -> str:
    return n.tax_period.label if n.tax_period and n.tax_period.label else ("संबंधित अवधि" if hi else "the notice period")


def template_en(n: NoticeExtraction) -> Texts:
    amt = n.amounts.tax if n.amounts else None
    due = n.reply_due_date or "the date in the notice"
    rf = n.reply_form or "the reply form"
    per = _period(n, False)
    e = kb.notice_entry(n.form)
    if n.form == "ASMT-10":
        what = (f"The tax officer checked your returns for {per} and found that the input tax credit (ITC) "
                f"you claimed in GSTR-3B is more than the ITC shown in GSTR-2B"
                + (f", a difference of {money(amt)}" if amt else "") +
                ". This is a request to explain, not yet a demand for tax.")
        steps = [f"Note the reply date: {due}.",
                 "Match your purchase register against GSTR-2B invoice by invoice (the Reconcile step does this).",
                 "Ask suppliers whose invoices are missing in GSTR-2B to file or amend their GSTR-1.",
                 "If you accept any part, reverse that ITC or pay the tax and interest through DRC-03.",
                 f"File your reply in {rf} on the portal with supporting documents, after a CA review."]
        docs = [f"GSTR-1, GSTR-3B and GSTR-2B for {per}", "Purchase register",
                "Purchase invoices, proof of receipt of goods and payment proof", "Supplier correspondence"]
    elif n.form == "DRC-01A":
        what = ("Before issuing a formal show cause notice, the officer has told you the tax the officer believes is "
                "payable" + (f": {money(amt)}" if amt else "") +
                ". You can pay it through DRC-03, or give your side in Part B if you disagree.")
        steps = [f"Note the date to pay or reply: {due}.",
                 "Check the officer's computation of tax and interest against your own reconciliation.",
                 "Pay the amount you accept through DRC-03.",
                 "Give reasons and documents for any disputed amount in Part B of DRC-01A.",
                 "Have a CA review before filing."]
        docs = ["Computation shown in Part A of the notice", "Your ITC reconciliation with GSTR-2B",
                "Invoices and payment proof for disputed items", "DRC-03 challan for any amount paid"]
    elif n.form == "DRC-01C":
        what = ("The system found that the ITC you took in GSTR-3B is more than the ITC shown in GSTR-2B"
                + (f", a difference of {money(amt)}" if amt else "") +
                ". You can pay the excess ITC with interest through DRC-03, or give your reasons in Part B of "
                "DRC-01C. This is an automatic intimation, not yet a demand.")
        steps = [f"Note the last date: {due} (7 days from the intimation).",
                 "Match your purchase register against GSTR-2B invoice by invoice (the Reconcile step does this).",
                 "Check whether the difference is due to ITC of an earlier month, import or SEZ credit that "
                 "does not show in GSTR-2B, and keep proof.",
                 "Pay the excess ITC with Section 50 interest through DRC-03 for any part you cannot justify.",
                 f"Give your reasons and payment details in {rf} on the portal. Have a CA review before filing."]
        docs = ["GSTR-2B and GSTR-3B for the period", "Purchase register",
                "Proof for each reason you give (invoices, import or SEZ documents)", "DRC-03 challan for any amount paid"]
    elif n.form == "DRC-01B":
        what = ("The system found that the tax declared in GSTR-1 is more than the tax paid in GSTR-3B"
                + (f", a difference of {money(amt)}" if amt else "") +
                ". You can pay the difference with interest through DRC-03, or give your reasons in Part B of "
                "DRC-01B. This is an automatic intimation, not yet a demand.")
        steps = [f"Note the last date: {due} (7 days from the intimation, as per secondary sources).",
                 "Compare GSTR-1 and GSTR-3B month by month and head by head (the Outward check does this).",
                 "Check whether the difference is due to timing or amended invoices, and keep proof.",
                 "Pay any real shortfall with interest through DRC-03.",
                 f"Give your reasons and payment details in {rf} on the portal. Have a CA review before filing."]
        docs = ["GSTR-1 (and GSTR-1A) and GSTR-3B for the months", "Reasons for the difference with proof",
                "DRC-03 challan for any amount paid"]
    elif n.form == "REG-17":
        what = ("The officer is asking why your GST registration should not be cancelled. The notice "
                "says you have not filed returns for a continuous period." )
        steps = [f"Note the reply date: {due} (7 working days from service).",
                 "File all pending returns (GSTR-3B, GSTR-1) with tax, interest and late fee.",
                 f"File your reply in {rf} with proof of the returns filed.",
                 "Attend the hearing if one is fixed, and keep the acknowledgement.",
                 "Have a CA review before filing."]
        docs = ["Filed return acknowledgements (ARN)", "Proof of tax, interest and late fee paid",
                "Reason for the delay, if any"]
    elif n.form == "DRC-01":
        what = ("This is a formal show cause notice. The officer says tax" + (f" of {money(amt)}" if amt else "") +
                ", with interest and penalty, is payable and asks why it should not be demanded from you. "
                "It is a legal demand step and needs a written reply.")
        steps = [f"Note the reply date: {due}.",
                 "Check the tax, interest and penalty in the notice against your own reconciliation.",
                 "Pay through DRC-03 any amount you accept.",
                 f"File your reply in {rf} with grounds, documents and a request for a personal hearing.",
                 "Have a CA review before filing."]
        docs = ["The full notice and its annexures", "Invoice-wise ITC reconciliation with GSTR-2B",
                "Invoices, proof of receipt of goods and payment proof", "DRC-03 challan for any amount paid"]
    elif n.form == "DRC-07":
        L = ladder.check(n) or {}
        dep = L.get("pre_deposit")
        what = ("The officer has passed an order" + (f" for tax of {money(amt)}" if amt else "") + ", with "
                "interest and penalty as stated in it. This is the end of the notice stage. You can pay it, "
                "appeal against it, or ask for an error in the order to be rectified.")
        steps = [f"Appeal in FORM GST APL-01 by {L.get('appeal_by') or 'the date in the order'}: 3 months from the "
                 "date the order is communicated to you, counted here from the order date. If you received it "
                 "later, your date may be later. One more month can be allowed for sufficient cause"
                 + (f" (up to {L['appeal_condonable_to']})" if L.get("appeal_condonable_to") else "") + ".",
                 "Pay before appealing: the whole tax you admit plus 10 percent of the tax in dispute"
                 + (f", about {money(dep)} on {money(amt)} of disputed tax" if dep else "") +
                 ". For central tax this 10 percent is capped at Rs 20 crore under the CGST Act. The cap under a State "
                 "GST Act and under the IGST Act is not checked here, ask your CA.",
                 "To correct an error apparent on the face of the order, apply under Section 161 by "
                 f"{L.get('rectify_by') or '3 months from the order date'}.",
                 "Have a CA prepare the grounds of appeal."]
        docs = ["The order and its annexures", "Proof of the date the order was communicated to you",
                "Challan for the pre-deposit", "Your earlier reply and documents"]
    else:
        what = (e["what_it_means"] if e else "The tax department has sent you a notice that needs a reply.")
        steps = [f"Note the reply date: {due}.", "Read the notice fully and list what it asks for.",
                 "Collect the documents it refers to.", f"Prepare and file your reply ({rf}).",
                 "Have a CA review before filing."]
        docs = list(e["what_to_prepare"]) if e else ["The notice", "Returns and records for the period"]
    ignored = (e["consequence_if_ignored"] if e else
               "Ignoring the notice can lead to an order against you, with interest and penalty.")
    ignored = re.split(r"(?<=\.)\s", ignored)
    headline = f"{n.form or 'GST'} notice: {n.form_title or 'reply needed'}"
    return Texts(headline=headline, what_it_means=what, if_ignored=" ".join(ignored[:2]),
                 steps=steps, documents_needed=docs)


def template_hi(n: NoticeExtraction) -> Texts:
    amt = n.amounts.tax if n.amounts else None
    due = n.reply_due_date or "नोटिस में लिखी तारीख़"
    rf = n.reply_form or "उचित फ़ॉर्म"
    per = _period(n, True)
    a = f" ({money(amt)})" if amt else ""
    ca = "दाखिल करने से पहले अपने CA से जाँच करा लें।"
    if n.form == "ASMT-10":
        return Texts(
            headline="आपके रिटर्न में अंतर मिला है: कर अधिकारी ने स्पष्टीकरण माँगा है (ASMT-10)",
            what_it_means=(f"कर अधिकारी ने {per} के आपके रिटर्न की जाँच की और पाया कि GSTR-3B में लिया गया "
                           f"इनपुट टैक्स क्रेडिट (ITC) GSTR-2B में दिखने वाले ITC से ज़्यादा है{a}। यह अभी कर की "
                           "माँग नहीं है, केवल स्पष्टीकरण माँगा गया है।"),
            if_ignored=("समय पर जवाब न देने पर अधिकारी आगे की कार्यवाही कर सकता है, जैसे ऑडिट या जाँच, "
                        "या कर, ब्याज और जुर्माने की माँग।"),
            steps=[f"जवाब की अंतिम तारीख़ नोट करें: {due}।",
                   "अपने खरीद रजिस्टर को GSTR-2B से बीजक-दर-बीजक मिलाएँ (यह ऐप यही करता है)।",
                   "जिन सप्लायर के बीजक GSTR-2B में नहीं दिख रहे, उनसे GSTR-1 दाखिल या संशोधित करने को कहें।",
                   "जो अंतर आप मानते हैं, उसका ITC वापस करें या DRC-03 से कर और ब्याज जमा करें।",
                   f"पोर्टल पर {rf} में सहायक दस्तावेज़ों के साथ जवाब दें। {ca}"],
            documents_needed=[f"{per} के GSTR-1, GSTR-3B और GSTR-2B", "खरीद रजिस्टर",
                              "खरीद बीजक, माल मिलने और भुगतान का प्रमाण", "सप्लायर से हुआ पत्राचार"])
    if n.form == "DRC-01A":
        return Texts(
            headline="कर देनदारी की पूर्व-सूचना (DRC-01A): भुगतान करें या भाग B में जवाब दें",
            what_it_means=("कारण बताओ नोटिस जारी करने से पहले अधिकारी ने आपको बताया है कि उनके अनुसार "
                           f"आपसे कर{a} देय है। आप यह राशि DRC-03 से जमा कर सकते हैं, या सहमत न होने पर "
                           "भाग B में अपना पक्ष रख सकते हैं।"),
            if_ignored=("जवाब या भुगतान न करने पर अधिकारी कारण बताओ नोटिस (DRC-01) जारी कर सकता है, "
                        "जिसमें ब्याज और जुर्माना जुड़ सकता है।"),
            steps=[f"भुगतान या जवाब की तारीख़ नोट करें: {due}।",
                   "अधिकारी की कर और ब्याज की गणना को अपने मिलान से जाँचें।",
                   "जो राशि आप मानते हैं, उसे DRC-03 से जमा करें।",
                   "जिस राशि पर असहमति है, उसके कारण और दस्तावेज़ DRC-01A के भाग B में दें।",
                   ca],
            documents_needed=["नोटिस के भाग A में दी गई गणना", "GSTR-2B के साथ आपका ITC मिलान",
                              "विवादित बीजकों के कागज़ात और भुगतान का प्रमाण", "जमा की गई राशि का DRC-03 चालान"])
    if n.form == "DRC-01":
        return Texts(
            headline="कारण बताओ नोटिस (DRC-01): DRC-06 में जवाब दें",
            what_it_means=("यह औपचारिक कारण बताओ नोटिस है। अधिकारी के अनुसार ब्याज और जुर्माने सहित कर"
                           f"{a} देय है, और वह पूछ रहा है कि यह राशि आपसे क्यों न वसूली जाए। यह क़ानूनी माँग का "
                           "चरण है, इसलिए लिखित जवाब ज़रूरी है।"),
            if_ignored=("जवाब न देने पर अधिकारी आपकी बात सुने बिना आदेश (DRC-07) जारी कर सकता है, जिसमें कर, "
                        "ब्याज और जुर्माना होगा, और फिर वसूली हो सकती है।"),
            steps=[f"जवाब की अंतिम तारीख़ नोट करें: {due}।",
                   "नोटिस में दिए कर, ब्याज और जुर्माने को अपने मिलान से जाँचें।",
                   "जो राशि आप मानते हैं, उसे DRC-03 से जमा करें।",
                   f"{rf} में कारणों, दस्तावेज़ों और व्यक्तिगत सुनवाई के अनुरोध के साथ जवाब दें।",
                   ca],
            documents_needed=["पूरा नोटिस और उसके संलग्नक", "GSTR-2B के साथ बीजक-वार ITC मिलान",
                              "बीजक, माल मिलने और भुगतान का प्रमाण", "जमा की गई राशि का DRC-03 चालान"])
    if n.form == "DRC-07":
        L = ladder.check(n) or {}
        dep = L.get("pre_deposit")
        return Texts(
            headline="आदेश (DRC-07): अपील की तारीख़ और पूर्व-जमा",
            what_it_means=(f"अधिकारी ने कर{a} का आदेश पारित किया है, जिसमें ब्याज और जुर्माना भी बताया गया है। "
                           "नोटिस का चरण पूरा हो गया है। आप राशि जमा कर सकते हैं, अपील कर सकते हैं, या आदेश की "
                           "स्पष्ट त्रुटि सुधारने का अनुरोध कर सकते हैं।"),
            if_ignored=("राशि वसूली योग्य हो जाती है और बैंक खाता कुर्क करने जैसी कार्रवाई हो सकती है। अपील की "
                        "अवधि रुकती नहीं है।"),
            steps=[f"APL-01 में अपील की अंतिम तारीख़: {L.get('appeal_by') or 'आदेश में लिखी तारीख़'}। यह आदेश "
                   "मिलने की तारीख़ से 3 महीने है, यहाँ आदेश की तारीख़ से गिना गया है। आदेश देर से मिला हो तो आपकी "
                   "तारीख़ बाद की हो सकती है। उचित कारण पर एक महीना और मिल सकता है।",
                   "अपील से पहले जमा करें: आप जो कर मानते हैं वह पूरा, और विवादित कर का 10 प्रतिशत"
                   + (f" (विवादित {money(amt)} पर लगभग {money(dep)})" if dep and amt else "") +
                   "। केंद्रीय कर पर यह 10 प्रतिशत CGST अधिनियम में 20 करोड़ रुपये पर सीमित है। राज्य GST अधिनियम और IGST "
                   "अधिनियम में यह सीमा यहाँ जाँची नहीं गई है; अपने CA से पूछें।",
                   f"आदेश की स्पष्ट त्रुटि सुधारवाने के लिए धारा 161 में {L.get('rectify_by') or 'आदेश से 3 महीने के भीतर'} "
                   "तक आवेदन करें।",
                   "अपील के आधार किसी CA से तैयार कराएँ।"],
            documents_needed=["आदेश और उसके संलग्नक", "आदेश आपको कब मिला, इसका प्रमाण", "पूर्व-जमा का चालान",
                              "आपका पिछला जवाब और दस्तावेज़"])
    if n.form == "DRC-01C":
        return Texts(
            headline="ITC में अंतर की सूचना (DRC-01C): भाग B में जवाब दें या DRC-03 से भुगतान करें",
            what_it_means=("सिस्टम ने पाया कि GSTR-3B में लिया गया ITC GSTR-2B में दिखने वाले ITC से ज़्यादा "
                           f"है{a}। आप अधिक लिया गया ITC ब्याज सहित DRC-03 से जमा कर सकते हैं, या DRC-01C के "
                           "भाग B में कारण बता सकते हैं। यह स्वचालित सूचना है, अभी माँग नहीं है।"),
            if_ignored=("जवाब या भुगतान न करने पर अधिकारी धारा 73, 74 या 74A के तहत राशि तय कर सकता है, और "
                        "आगे के GSTR-1/IFF रुक सकते हैं।"),
            steps=[f"अंतिम तारीख़ नोट करें: {due} (सूचना से 7 दिन)।",
                   "अपने खरीद रजिस्टर को GSTR-2B से बीजक-दर-बीजक मिलाएँ (यह ऐप यही करता है)।",
                   "देखें कि अंतर पिछले महीने के ITC या आयात/SEZ के क्रेडिट के कारण तो नहीं है, और प्रमाण रखें।",
                   "जिस हिस्से को आप सही नहीं ठहरा सकते, उसका ITC धारा 50 के ब्याज सहित DRC-03 से जमा करें।",
                   f"{rf} में कारण और भुगतान का विवरण दें। {ca}"],
            documents_needed=["अवधि के GSTR-2B और GSTR-3B", "खरीद रजिस्टर",
                              "हर कारण का प्रमाण (बीजक, आयात या SEZ के कागज़ात)", "जमा की गई राशि का DRC-03 चालान"])
    if n.form == "DRC-01B":
        return Texts(
            headline="देयता में अंतर की सूचना (DRC-01B): भाग B में जवाब दें या DRC-03 से भुगतान करें",
            what_it_means=("सिस्टम ने पाया कि GSTR-1 में घोषित कर GSTR-3B में भरे गए कर से ज़्यादा है"
                           f"{a}। आप अंतर ब्याज सहित DRC-03 से जमा कर सकते हैं, या DRC-01B के भाग B में कारण "
                           "बता सकते हैं। यह स्वचालित सूचना है, अभी माँग नहीं है।"),
            if_ignored=("जवाब या भुगतान न करने पर आगे के GSTR-1 रुक सकते हैं और अधिकारी राशि की वसूली कर सकता है "
                        "या माँग का नोटिस जारी कर सकता है।"),
            steps=[f"अंतिम तारीख़ नोट करें: {due} (सूचना से 7 दिन, गौण स्रोतों के अनुसार)।",
                   "GSTR-1 और GSTR-3B को महीने-दर-महीने और कर-मद-दर-कर-मद मिलाएँ (आउटवर्ड जाँच यही करती है)।",
                   "देखें कि अंतर समय के फ़र्क या संशोधित बीजकों के कारण तो नहीं है, और प्रमाण रखें।",
                   "असली कमी हो तो उसे ब्याज सहित DRC-03 से जमा करें।",
                   f"{rf} में कारण और भुगतान का विवरण दें। {ca}"],
            documents_needed=["संबंधित महीनों के GSTR-1 (और GSTR-1A) और GSTR-3B", "अंतर के कारण और प्रमाण",
                              "जमा की गई राशि का DRC-03 चालान"])
    if n.form == "REG-17":
        return Texts(
            headline="पंजीकरण रद्द करने का कारण बताओ नोटिस (REG-17): 7 कार्य-दिवस में REG-18 में जवाब दें",
            what_it_means=("अधिकारी पूछ रहा है कि आपका GST पंजीकरण रद्द क्यों न किया जाए। नोटिस के अनुसार आपने "
                           "लगातार लंबी अवधि तक रिटर्न दाखिल नहीं किए हैं।"),
            if_ignored=("समय पर जवाब न देने पर पंजीकरण रद्द हो सकता है। फिर आप GST चालान जारी नहीं कर पाएँगे, "
                        "और बकाया कर, ब्याज व विलंब शुल्क की देनदारी बनी रहेगी।"),
            steps=[f"जवाब की अंतिम तारीख़ नोट करें: {due} (नोटिस मिलने से 7 कार्य-दिवस)।",
                   "सभी बकाया रिटर्न (GSTR-3B, GSTR-1) कर, ब्याज और विलंब शुल्क के साथ दाखिल करें।",
                   f"रिटर्न दाखिल करने के प्रमाण के साथ {rf} में जवाब दें।",
                   "सुनवाई की तारीख़ तय हो तो उपस्थित हों और पावती सँभालकर रखें।",
                   ca],
            documents_needed=["दाखिल रिटर्न की पावती (ARN)", "भरे गए कर, ब्याज और विलंब शुल्क का प्रमाण",
                              "देरी का कारण, यदि कोई हो"])
    return Texts(
        headline=f"GST विभाग का नोटिस ({n.form or 'नोटिस'}): जवाब देना ज़रूरी है",
        what_it_means=("कर विभाग ने आपको एक नोटिस भेजा है जिसका निर्धारित समय में जवाब देना ज़रूरी है। "
                       "नोटिस में माँगी गई जानकारी और दस्तावेज़ ध्यान से पढ़ें।"),
        if_ignored="जवाब न देने पर आपके विरुद्ध आदेश पारित हो सकता है, जिसमें ब्याज और जुर्माना शामिल हो सकता है।",
        steps=[f"जवाब की अंतिम तारीख़ नोट करें: {due}।", "नोटिस पूरा पढ़ें और माँगी गई चीज़ों की सूची बनाएँ।",
               "संबंधित दस्तावेज़ इकट्ठा करें।", f"{rf} में जवाब तैयार कर दाखिल करें।", ca],
        documents_needed=["नोटिस की प्रति", f"{per} के रिटर्न और रिकॉर्ड"])


def build_deadline(n: NoticeExtraction, hi: bool, today: Optional[datetime] = None) -> Deadline:
    days = None
    if n.reply_due_date:
        now = (today or datetime.now(IST)).date()
        days = (datetime.fromisoformat(n.reply_due_date).date() - now).days
    en_rule, hi_rule = RULE_TEXT.get(n.form or "", ("Date stated in the notice", "नोटिस में लिखी तारीख़"))
    info = FORMS.get(n.form or "", {})
    return Deadline(date=n.reply_due_date, days_left=days, rule=hi_rule if hi else en_rule,
                    estimated=bool(info.get("working")), from_issue=bool(info.get("days") or n.form == "DRC-07"))


def build_citations(n: NoticeExtraction) -> list[Citation]:
    out = []
    for sid, label in CITES.get(n.form or "", []):
        c = kb.cite(sid, label)
        if c:
            out.append(Citation(**c))
    return out


@lru_cache(maxsize=1)
def _lang_shots() -> dict:
    f = Path(__file__).parent / "shots_lang.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def style_note(lang: str, kind: str) -> str:
    """One translated example (from the Adaption translation of the English samples) so the model copies the
    wording of the language. Its numbers belong to another notice."""
    ex = _lang_shots().get(lang, {}).get(kind)
    return (f" STYLE EXAMPLE in {LANG_NAME[lang]} (wording only; every number, date and section in it belongs to "
            f"another notice and is not a fact about this one): {ex}") if ex else ""


_LEAK = re.compile(r"KB_ENTRY|Use ONLY|[Ss]ystem prompt|JSON object with keys")


def _llm_rewrite(n: NoticeExtraction, base: Texts, lang: str) -> Optional[Texts]:
    entry = kb.notice_entry(n.form)
    sections = [s for s in (kb.section(i) for i, _ in CITES.get(n.form or "", [])) if s]
    instructions = (
        f"You write short, simple explanations of Indian GST notices for small traders, in {LANG_NAME[lang]}. "
        "Use ONLY the facts in the KB ENTRY, SECTIONS, NOTICE and DRAFT given. Do not add any new legal "
        "claim, section number, deadline, amount or penalty. Keep numbers and dates exactly as given. "
        "Reply with one JSON object with keys headline, what_it_means (2-4 sentences), if_ignored "
        "(1-2 sentences), steps (list of strings), documents_needed (list of strings). No prose outside JSON."
        + style_note(lang, "explain"))
    payload = json.dumps({
        "KB_ENTRY": entry, "SECTIONS": sections,
        "NOTICE": n.model_dump(by_alias=True, exclude={"raw_text"}), "DRAFT": base.model_dump(),
    }, ensure_ascii=False)
    out = llm.complete(instructions, payload, max_tokens=1800)
    m = re.search(r"\{.*\}", out or "", re.S)
    if not m:
        return None
    try:
        t = Texts.model_validate(json.loads(m.group(0)))
        out = json.dumps(t.model_dump(), ensure_ascii=False)
        if _LEAK.search(out):  # echoing our prompt is never a valid explanation
            return None
        if not grounded(out, payload):  # invented amounts, dates or sections
            return None
        return t
    except Exception:
        return None


CACHE_FILE = Path(__file__).parent / "cache" / "explain.json"


@lru_cache(maxsize=8)
def _read_json(path: str, mtime: float) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_cache(path: Path) -> dict:
    """Parsed cache file, read again only when the file changes."""
    if not path.exists():
        return {}
    return _read_json(str(path), path.stat().st_mtime)
CACHE_MODEL = "gemma-4-31b-it"  # the model that wrote the stored sample explanations


@lru_cache(maxsize=1)
def _sample_keys() -> dict[tuple, tuple]:
    """(form, gstin, issue date) -> (cache key, total) for each built-in sample notice."""
    from . import extract
    out = {}
    for pdf in sorted((Path(__file__).resolve().parents[1] / "samples").glob("*/notice.pdf")):
        s = extract.extract_from_text(extract.pdf_text(pdf.read_bytes()), use_model=False)
        if s.form and s.gstin and s.issue_date and s.reference_no:
            out[(s.form, s.gstin, s.issue_date)] = (f"{s.form}|{s.reference_no}", _total(s))
    return out


def _total(n: NoticeExtraction) -> Optional[float]:
    return n.amounts.total if n.amounts else None


def sample_key(n: NoticeExtraction) -> Optional[str]:
    """Cache key when n is a built-in sample: same form and reference no or, when a photo misreads the reference
    no, same form, GSTIN and issue date. The total must agree too, since the stored texts quote it."""
    samples = _sample_keys()
    ref = f"{n.form}|{n.reference_no}"
    key, total = next((v for v in samples.values() if v[0] == ref),
                      samples.get((n.form, n.gstin, n.issue_date), (None, None)))
    return key if key and _total(n) == total else None


def _cached(n: NoticeExtraction, lang: str) -> Optional[Texts]:
    """Pre-generated explanation for a built-in sample notice."""
    data = load_cache(CACHE_FILE)
    if not data:
        return None
    key = sample_key(n)
    hit = data.get(key, {}).get(lang) if key else None
    return Texts.model_validate(hit) if hit else None


def explain(n: NoticeExtraction, lang: str = "en", today: Optional[datetime] = None,
            use_cache: bool = True) -> Explanation:
    hit = _cached(n, lang) if use_cache else None
    if hit:
        base = template_hi(n) if lang == "hi" else template_en(n)
        by = CACHE_MODEL if lang not in ("en", "hi") or hit != base else "rules"
        hit = humanize_dates(hit)
        return Explanation(lang=lang, speech_lang=SPEECH[lang], deadline=build_deadline(n, lang == "hi", today),
                           citations=build_citations(n), model=by, recorded=True, **hit.model_dump())
    if n.form == "DRC-07" and lang in drc07_langs.TEXT:  # fixed wording for this order, no model rewrite
        L = ladder.check(n) or {}
        amt = n.amounts.tax if n.amounts else None
        texts = humanize_dates(Texts(**drc07_langs.build(
            lang, L, money(amt) if amt else "", money(L["pre_deposit"]) if L.get("pre_deposit") else "")))
        return Explanation(lang=lang, speech_lang=SPEECH[lang], deadline=build_deadline(n, False, today),
                           citations=build_citations(n), model="rules", **texts.model_dump())
    texts = template_hi(n) if lang == "hi" else template_en(n)
    used = "hi" if lang == "hi" else "en"
    rewritten = _llm_rewrite(n, texts, lang) if llm.enabled() else None
    if rewritten:
        texts, used = rewritten, lang
    texts = humanize_dates(texts)
    # without a model only en and hi are available; the reply says which language it is in
    return Explanation(lang=used, speech_lang=SPEECH[used], deadline=build_deadline(n, used == "hi", today),
                       citations=build_citations(n), model=llm.text_model() if rewritten else "rules",
                       **texts.model_dump())
