"""Fixed Hindi/English templates. No model-generated medical text anywhere."""
from __future__ import annotations

from sanraksha.core.schemas import Decision, Localized, State

DECISION_LABEL = {
    Decision.REFER_NOW: Localized(hi="तुरंत रेफर करें", en="Refer now"),
    Decision.REFER_SOON: Localized(hi="जल्द रेफर करें", en="Refer soon"),
    Decision.MONITOR: Localized(hi="निगरानी रखें", en="Monitor"),
    Decision.INSUFFICIENT_INFO: Localized(hi="जानकारी अधूरी है", en="Information incomplete"),
}

DECISION_NOTE = {
    Decision.MONITOR: Localized(
        hi="दी गई जानकारी में कोई खतरे का संकेत नहीं मिला। फिर भी स्थानीय प्रोटोकॉल का पालन करें।",
        en="No danger sign was found in the information given. Still follow local protocol."),
    Decision.INSUFFICIENT_INFO: Localized(
        hi="कुछ जरूरी जानकारी नहीं मिली। नीचे के सवाल पूछकर दोबारा जांचें। यह 'सब ठीक है' नहीं है।",
        en="Some important information is missing. Ask the questions below and check again. "
           "This is not an all-clear."),
}

SYMPTOM_LABEL = {
    "vaginal_bleeding": Localized(hi="योनि से रक्तस्राव", en="Vaginal bleeding"),
    "fever": Localized(hi="बुखार", en="Fever"),
    "convulsions": Localized(hi="दौरे / झटके", en="Convulsions"),
    "severe_abdominal_pain": Localized(hi="पेट में तेज दर्द", en="Severe abdominal pain"),
    "leg_swelling": Localized(hi="पैरों में सूजन", en="Leg swelling"),
    "generalised_weakness_breathlessness": Localized(
        hi="कमजोरी / जल्दी थकान / सांस फूलना", en="Weakness / tiredness / breathlessness"),
}

STATE_LABEL = {
    State.PRESENT: Localized(hi="है", en="present"),
    State.ABSENT: Localized(hi="नहीं है", en="absent"),
    State.UNKNOWN: Localized(hi="पता नहीं", en="unknown"),
}

HEADINGS = {
    "decision": Localized(hi="निर्णय", en="Decision"),
    "reasons": Localized(hi="कारण (स्रोत सहित)", en="Reasons (with sources)"),
    "heard": Localized(hi="जो सुना गया", en="What was heard"),
    "understood": Localized(hi="जो समझा गया", en="What was understood"),
    "missing": Localized(hi="जो जानकारी कम है", en="What is missing"),
    "ask": Localized(hi="ये सवाल पूछें", en="Ask these questions"),
    "uncertain": Localized(hi="जहाँ अनिश्चितता है", en="Where there is uncertainty"),
    "weeks": Localized(hi="गर्भावस्था के हफ्ते", en="Gestational weeks"),
    "bp": Localized(hi="ब्लड प्रेशर", en="Blood pressure"),
    "source": Localized(hi="स्रोत", en="Source"),
    "page": Localized(hi="पृष्ठ", en="page"),
}

SCOPE = Localized(
    hi="यह टूल केवल नीचे दिए गए खतरे के संकेत जांचता है। कोई और परेशानी हो तो भी डॉक्टर से संपर्क करें।",
    en="This tool checks only the danger signs listed below. For any other problem, contact a doctor.",
)

BP_NOT_ASSESSED = Localized(
    hi="ब्लड प्रेशर नोट किया गया है, पर यह टूल उसकी जांच नहीं करता। स्थानीय प्रोटोकॉल से जांचें।",
    en="Blood pressure was noted, but this tool does not assess it. Check it against local protocol.",
)

DISCLAIMER = Localized(
    hi="यह केवल निर्णय-सहायता है, निदान नहीं। स्थानीय प्रोटोकॉल का पालन करें और डॉक्टर से संपर्क करें।",
    en="This is decision support, not a diagnosis. Follow local protocol and contact a doctor.",
)

OUT_OF_SCOPE = Localized(
    hi="दवा या खुराक के बारे में यह टूल जवाब नहीं देता। कृपया डॉक्टर से पूछें।",
    en="This tool does not answer questions about medicines or doses. Please ask a doctor.",
)

REPEAT = Localized(
    hi="आवाज़ साफ़ नहीं आई। कृपया दोबारा बोलें या ट्रांसक्रिप्ट सुधारें।",
    en="The audio was not clear. Please record again or edit the transcript.",
)
SILENCE = Localized(
    hi="कोई आवाज़ नहीं मिली। कृपया दोबारा रिकॉर्ड करें।",
    en="No speech was detected. Please record again.",
)
