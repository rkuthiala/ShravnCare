export type Locale = "en" | "hi";

export interface ClinicalPillarCard {
  code: string;
  liveV1: boolean;
  titleEn: string;
  titleHi: string;
  summaryEn: string;
  summaryHi: string;
  priceEn: string;
  priceHi: string;
}

export interface ShravanPlanCard {
  tier: string;
  nameEn: string;
  nameHi: string;
  singleEn: string;
  singleHi: string;
  coupleEn: string;
  coupleHi: string;
  pointsEn: readonly string[];
  pointsHi: readonly string[];
  featured?: boolean;
}

export const CLINICAL_PILLARS: readonly ClinicalPillarCard[] = [
  {
    code: "skilled_nursing",
    liveV1: true,
    titleEn: "Skilled Nursing (IV, Wound & Catheter Care)",
    titleHi: "कुशल होम नर्सिंग (IV, घाव व कैथेटर देखभाल)",
    summaryEn:
      "GNM and B.Sc. RN home visits for post-op and diabetic dressings, non-first-dose IV infusions, and Foley, Ryle's, or PICC care.",
    summaryHi:
      "सर्जरी के बाद ड्रेसिंग, डायबिटिक घाव देखभाल, सुरक्षित IV इन्फ्यूजन और कैथेटर देखभाल हेतु प्रशिक्षित नर्स।",
    priceEn: "From ₹799/visit",
    priceHi: "₹799/विजिट से",
  },
  {
    code: "elder_neuro_geriatric",
    liveV1: true,
    titleEn: "Long-Term Elder & Neuro-Geriatric Care",
    titleHi: "वरिष्ठ व न्यूरो-जेरियाट्रिक देखभाल (NRI प्लान)",
    summaryEn:
      "Dementia and post-stroke care, vitals monitoring, fall and bedsore prevention, and dedicated monthly care retainers for NRI and out-of-city families.",
    summaryHi:
      "डिमेंशिया व स्ट्रोक के बाद देखभाल, नियमित वाइटल्स जांच और देश-विदेश में रहने वाले बच्चों के लिए मासिक केयर प्लान।",
    priceEn: "From ₹1,999/mo",
    priceHi: "₹1,999/माह से",
  },
  {
    code: "post_surgical_physio",
    liveV1: true,
    titleEn: "Post-Surgical & Neuro Physiotherapy",
    titleHi: "पोस्ट-सर्जिकल व न्यूरो फिजियोथेरेपी",
    summaryEn:
      "Structured home rehabilitation for knee and hip replacement (TKR/THR), post-stroke recovery, and cardiopulmonary strength.",
    summaryHi:
      "घुटने व कूल्हे की सर्जरी, स्ट्रोक रिकवरी और फेफड़ों की मजबूती के लिए घर पर विशेषज्ञ फिजियोथेरेपी।",
    priceEn: "From ₹899/session",
    priceHi: "₹899/सत्र से",
  },
  {
    code: "home_diagnostics",
    liveV1: true,
    titleEn: "Home Diagnostics & Point-of-Care Monitoring",
    titleHi: "होम डायग्नोस्टिक्स और पॉइंट-ऑफ-केयर जांच",
    summaryEn:
      "Home phlebotomy with 90-minute NABL cold-chain lab transfer, 12-lead ECG, ABG, and Holter monitoring for seniors.",
    summaryHi:
      "90-मिनट NABL कोल्ड-चेन लैब सैंपल संग्रह, घर पर 12-लीड ECG, ABG और होल्टर जांच।",
    priceEn: "From ₹499/test",
    priceHi: "₹499/जांच से",
  },
  {
    code: "step_down_icu",
    liveV1: false,
    titleEn: "Step-Down ICU-at-Home",
    titleHi: "स्टेप-डाउन ICU-एट-होम (पार्टनर एस्केलेटेड)",
    summaryEn:
      "Tracheostomy, BiPAP/CPAP, and home ventilator setups coordinated strictly through accredited hospital ICU partners.",
    summaryHi:
      "ट्रैकियोस्टॉमी, BiPAP/CPAP और वेंटिलेटर देखभाल केवल प्रमाणित अस्पताल ICU साझेदारों के माध्यम से।",
    priceEn: "Clinical Inquiry",
    priceHi: "क्लिनिकल परामर्श",
  },
  {
    code: "oncology_palliative",
    liveV1: false,
    titleEn: "Oncology Palliative & High-Acuity Chronic Care",
    titleHi: "ऑन्कोलॉजी पैलिएटिव और जटिल देखभाल",
    summaryEn:
      "Home pain management, port care, and specialist palliative protocols routed through certified oncology partner teams.",
    summaryHi:
      "घर पर दर्द प्रबंधन, पोर्ट केयर और विशेष पैलिएटिव देखभाल प्रमाणित ऑन्कोलॉजी टीमों के साथ।",
    priceEn: "Clinical Inquiry",
    priceHi: "क्लिनिकल परामर्श",
  },
];

export const SHRAVAN_PLANS: readonly ShravanPlanCard[] = [
  {
    tier: "essential",
    nameEn: "Essential Care",
    nameHi: "एसेंशियल केयर",
    singleEn: "₹1,999/mo",
    singleHi: "₹1,999/माह",
    coupleEn: "Couple: ₹3,299/mo",
    coupleHi: "दंपत्ति: ₹3,299/माह",
    pointsEn: [
      "2 scheduled visits per month by a fixed hospital-trained nurse",
      "Automatic backup nurse within 10 minutes if primary is delayed",
      "Live vitals and visit summary sent to family on WhatsApp",
      "4-digit OTP patient consent and sterile single-use clinical kits",
    ],
    pointsHi: [
      "नियमित अस्पताल-प्रशिक्षित नर्स द्वारा माह में 2 निर्धारित होम विजिट",
      "देरी होने पर 10 मिनट में स्वचालित बैकअप नर्स",
      "परिवार के WhatsApp पर लाइव वाइटल्स और विजिट सारांश",
      "4-अंकीय OTP मरीज़ सहमति और सुरक्षित स्टराइल क्लिनिकल किट",
    ],
  },
  {
    tier: "gold",
    nameEn: "Gold Family Care",
    nameHi: "गोल्ड फैमिली केयर",
    singleEn: "₹3,299/mo",
    singleHi: "₹3,299/माह",
    coupleEn: "Couple: ₹5,499/mo",
    coupleHi: "दंपत्ति: ₹5,499/माह",
    featured: true,
    pointsEn: [
      "4 scheduled nurse visits per month plus quarterly NABL home lab tests",
      "At-home 12-lead ECG and 30-minute MBBS doctor review on red flags",
      "Certified bio-waste sealing and safe disposal after every clinical visit",
      "100% of Visit 1 fee credited when subscribing within 48 hours",
    ],
    pointsHi: [
      "माह में 4 नर्स विजिट और तिमाही NABL होम लैब जांच",
      "घर पर 12-लीड ECG और खतरे के संकेत पर 30 मिनट में MBBS डॉक्टर समीक्षा",
      "हर क्लिनिकल विजिट के बाद प्रमाणित बायो-वेस्ट सीलिंग व सुरक्षित निपटान",
      "48 घंटे में सदस्यता लेने पर पहली विजिट शुल्क का 100% समायोजन",
    ],
  },
  {
    tier: "platinum",
    nameEn: "Platinum Senior Shield",
    nameHi: "प्लैटिनम सीनियर शील्ड",
    singleEn: "₹4,999/mo",
    singleHi: "₹4,999/माह",
    coupleEn: "Couple: ₹8,299/mo",
    coupleHi: "दंपत्ति: ₹8,299/माह",
    pointsEn: [
      "8 nurse visits per month for post-surgery or chronic senior care",
      "Bi-monthly NABL blood panels with 90-minute cold-chain lab drop",
      "24/7 Dual-Vendor Certified Emergency Transport Escalation with live tracking",
      "Quarterly (-5%) and annual (-10%) family savings via UPI AutoPay",
    ],
    pointsHi: [
      "सर्जरी के बाद या दीर्घकालिक देखभाल हेतु माह में 8 नर्स विजिट",
      "द्वि-मासिक NABL ब्लड जांच और 90-मिनट कोल्ड-चेन लैब ट्रांसफर",
      "लाइव ट्रैकिंग के साथ 24/7 डुअल-वेंडर प्रमाणित आपातकालीन परिवहन एस्केलेशन",
      "UPI AutoPay पर तिमाही (-5%) और वार्षिक (-10%) पारिवारिक बचत",
    ],
  },
];

export const COPY = {
  en: {
    emergencyStrip: "Medical emergency right now? Dial government helplines 108 or 112 immediately.",
    brand: "ShravnCare",
    regionTag: "Trusted Clinical Home Nursing & Elder Care Across India",
    navServices: "Clinical Care",
    navPlans: "Family Plans",
    navSafety: "Safety & Escalation",
    navContact: "Get Started",
    navContactCompact: "Start",
    heroTitle: "Hospital-grade home nursing and senior care for parents across India.",
    heroLead:
      "ShravnCare brings verified hospital-trained nurses, physiotherapists, and home diagnostics directly to your parents' doorstep, with live WhatsApp vitals for children anywhere in the world and 24/7 partner emergency escalation.",
    ctaStart: "Enroll Your Parents",
    ctaPlans: "View Family Plans",
    trustHeading: "Clinical governance built for peace of mind",
    trustItems: [
      {
        title: "Fixed Primary + Backup Nurse",
        desc: "Your parents see the same familiar clinician every visit, backed by an automatic 10-minute backup.",
      },
      {
        title: "2-Stage Police & Council Vetting",
        desc: "Private-hospital trained clinicians with verified council registration and mandatory character checks.",
      },
      {
        title: "Zero First-Dose IV Risk",
        desc: "Strict clinical safety protocols, 4-digit patient OTP consent, and photo-verified bio-waste sealing.",
      },
      {
        title: "Dual-Vendor Emergency Bridge",
        desc: "If red-flag vitals appear, certified partner transport dispatches with automatic 3-minute failover and live tracking.",
      },
    ],
    servicesHeading: "Six clinical pillars built around real family needs",
    servicesLead:
      "Four core clinical services are bookable right away for home visits and monthly plans. High-acuity ICU and oncology palliative care route directly through accredited hospital partners.",
    liveTag: "Bookable Now",
    partnerTag: "Partner-Escalated",
    plansHeading: "Predictable monthly plans for senior parents and NRI families",
    plansLead:
      "Zero app required for parents. Children in Mumbai, Bengaluru, London, or San Francisco receive instant WhatsApp vitals and clinical summaries after every visit.",
    recommendedTag: "Most Popular",
    homeAuditHeading: "Start with a ₹999 Senior Home Safety Audit (100% credited to Month 1)",
    homeAuditLead:
      "Before a fall happens, our clinical team inspects your parents' home room by room, shares a clear 0 to 100 Home Readiness Report with NRI children, and handles turnkey grab-bar retrofits with verified wall anchor-bolt load testing.",
    homeAuditCards: [
      {
        title: "₹999 Home Safety Audit (Credited to Month 1)",
        desc: "12-point fall-risk screening and 8-zone Indian home inspection. 100% of the ₹999 fee deducts automatically when you start any monthly plan within 30 days.",
      },
      {
        title: "Turnkey Fall-Proof Retrofit Packs",
        desc: "One-tap Bathroom Fall-Proof (₹9,999 to ₹14,999) and Whole-Home Mobility packs with mandatory Before, After, and Solid-Wall Anchor-Bolt load-test photos.",
      },
      {
        title: "Certified Career-Ladder Caregivers",
        desc: "Caregivers advance across 4 verified tiers through accredited HSSC and NSDC partner institutes, earning higher pay and sponsored upskilling credits.",
      },
    ],
    safetyHeading: "Hospital discharge partnerships and certified emergency escalation",
    safetyLead:
      "ShravnCare focuses 100% on clinical home care. We partner directly with hospital discharge desks and certified medical transport agencies so families have one calm, dependable care coordinator from home recovery to ER handover.",
    safetyCards: [
      {
        title: "Daytime Clinical Desk (07:00 to 19:00 IST)",
        desc: "Our care coordinators and MBBS physicians oversee red-flag reviews, hospital discharge handoffs, and certified transport dispatch.",
      },
      {
        title: "After-Hours Automated Dual-Vendor Escalation (19:00 to 07:00 IST)",
        desc: "If primary transport partner confirmation exceeds 3 minutes or ETA exceeds 15 minutes, dispatch automatically switches to our secondary partner.",
      },
      {
        title: "NMC-Compliant Transparent Healthcare Partnerships",
        desc: "Zero doctor referral commissions or fee-splitting. Clinicians earn fair, documented service fees for real care delivered.",
      },
    ],
    footerDisclaimer:
      "ShravnCare is a private clinical home-nursing and elder-care platform. For life-threatening emergencies, always call 108 or 112 first.",
    footerPrivacy: "Privacy (DPDP)",
    footerTerms: "Terms",
    footerRefund: "Refund Policy",
    footerContact: "Contact",
  },
  hi: {
    emergencyStrip: "क्या अभी चिकित्सीय आपातकाल है? तुरंत सरकारी हेल्पलाइन 108 या 112 पर कॉल करें।",
    brand: "श्रवण केयर",
    regionTag: "भारत भर में विश्वसनीय होम नर्सिंग और वरिष्ठ देखभाल",
    navServices: "क्लिनिकल सेवाएँ",
    navPlans: "पारिवारिक प्लान",
    navSafety: "सुरक्षा व एस्केलेशन",
    navContact: "शुरू करें",
    navContactCompact: "शुरू करें",
    heroTitle: "भारत भर में माता-पिता के लिए अस्पताल-स्तरीय होम नर्सिंग और वरिष्ठ देखभाल।",
    heroLead:
      "श्रवण केयर सत्यापित अस्पताल-प्रशिक्षित नर्सों, फिजियोथेरेपिस्ट और होम डायग्नोस्टिक्स को सीधे आपके माता-पिता के घर लाता है। देश या विदेश में रहने वाले बच्चों को हर विजिट के बाद WhatsApp पर लाइव वाइटल्स मिलते हैं।",
    ctaStart: "माता-पिता का पंजीकरण करें",
    ctaPlans: "पारिवारिक प्लान देखें",
    trustHeading: "परिवार की निश्चिंतता के लिए निर्मित क्लिनिकल सुरक्षा",
    trustItems: [
      {
        title: "नियमित और बैकअप नर्स",
        desc: "हर विजिट पर वही परिचित नर्स आती हैं, और देरी होने पर 10 मिनट में बैकअप नर्स स्वतः जुड़ जाती है।",
      },
      {
        title: "दो-चरणीय पुलिस व काउंसिल जांच",
        desc: "निजी अस्पताल प्रशिक्षित चिकित्सक, सत्यापित काउंसिल पंजीकरण और अनिवार्य चरित्र प्रमाणपत्र।",
      },
      {
        title: "सुरक्षित क्लिनिकल प्रोटोकॉल",
        desc: "4-अंकीय मरीज़ OTP सहमति, पहली खुराक IV प्रतिबंध और फोटो-सत्यापित बायो-वेस्ट निपटान।",
      },
      {
        title: "डुअल-वेंडर आपातकालीन ब्रिज",
        desc: "गंभीर लक्षण दिखने पर 3-मिनट ऑटो-फेलओवर के साथ प्रमाणित परिवहन साझेदार तुरंत रवाना होते हैं।",
      },
    ],
    servicesHeading: "वास्तविक पारिवारिक ज़रूरतों के लिए छह क्लिनिकल स्तंभ",
    servicesLead:
      "चार मुख्य सेवाएँ सीधे बुक की जा सकती हैं। जटिल ICU और ऑन्कोलॉजी पैलिएटिव देखभाल प्रमाणित अस्पताल साझेदारों के माध्यम से संचालित होती है।",
    liveTag: "अभी उपलब्ध",
    partnerTag: "पार्टनर एस्केलेटेड",
    plansHeading: "वरिष्ठ माता-पिता और NRI परिवारों के लिए मासिक प्लान",
    plansLead:
      "माता-पिता के लिए किसी ऐप की आवश्यकता नहीं। हर विजिट के बाद परिवार को WhatsApp पर वाइटल्स और डॉक्टर समीक्षा मिलती है।",
    recommendedTag: "सबसे लोकप्रिय",
    homeAuditHeading: "₹999 सीनियर होम सेफ्टी ऑडिट से शुरुआत करें (पहले माह में 100% समायोजन)",
    homeAuditLead:
      "गिरने के खतरे से पहले ही हमारी क्लिनिकल टीम हर कमरे की जांच करती है, परिवार को 0 से 100 होम सेफ्टी रिपोर्ट भेजती है, और प्रमाणित ग्रैब-बार व एंटी-स्किड सुरक्षा फिटिंग करवाती है।",
    homeAuditCards: [
      {
        title: "₹999 होम सेफ्टी ऑडिट (100% क्रेडिट)",
        desc: "12-बिंदु फॉल-रिस्क जांच और 8-ज़ोन होम निरीक्षण। 30 दिनों में मासिक प्लान शुरू करने पर ₹999 का पूरा शुल्क पहले माह में घट जाता है।",
      },
      {
        title: "टर्नकी फॉल-प्रूफ रेट्रोफिट पैक",
        desc: "बाथरूम सेफ्टी (₹9,999 से ₹14,999) और होल-होम मोबिलिटी पैक, अनिवार्य बिफोर, आफ्टर और एंकर-बोल्ट लोड-टेस्ट फोटो के साथ।",
      },
      {
        title: "प्रमाणित करियर-लैडर केयरगिवर्स",
        desc: "हमारे केयरगिवर्स मान्यता प्राप्त HSSC और NSDC साझेदार संस्थानों से निरंतर प्रशिक्षण प्राप्त कर 4 स्तरों में आगे बढ़ते हैं।",
      },
    ],
    safetyHeading: "अस्पताल डिस्चार्ज साझेदारी और प्रमाणित आपातकालीन एस्केलेशन",
    safetyLead:
      "श्रवण केयर 100% होम क्लिनिकल देखभाल पर केंद्रित है। हम अस्पताल डिस्चार्ज डेस्क और प्रमाणित मेडिकल ट्रांसपोर्ट साझेदारों के साथ मिलकर निर्बाध देखभाल देते हैं।",
    safetyCards: [
      {
        title: "डे-टाइम क्लिनिकल डेस्क (सुबह 7 से शाम 7 IST)",
        desc: "हमारे केयर कोऑर्डिनेटर और MBBS डॉक्टर रेड-फ्लैग समीक्षा और अस्पताल समन्वय संभालते हैं।",
      },
      {
        title: "रात्रि स्वचालित डुअल-वेंडर एस्केलेशन (शाम 7 से सुबह 7 IST)",
        desc: "यदि प्राथमिक परिवहन साझेदार 3 मिनट में पुष्टि न करे या ETA 15 मिनट से अधिक हो, तो द्वितीयक साझेदार स्वतः जुड़ जाता है।",
      },
      {
        title: "NMC अनुपालित पारदर्शी स्वास्थ्य साझेदारी",
        desc: "शून्य डॉक्टर रेफरल कमीशन। चिकित्सकों को केवल सत्यापित क्लिनिकल सेवा के लिए पारदर्शी शुल्क मिलता है।",
      },
    ],
    footerDisclaimer:
      "श्रवण केयर एक निजी क्लिनिकल होम-नर्सिंग और वरिष्ठ देखभाल प्लेटफॉर्म है। जीवन-संकट आपातकाल में पहले 108 या 112 पर कॉल करें।",
    footerPrivacy: "गोपनीयता (DPDP)",
    footerTerms: "नियम",
    footerRefund: "रिफंड नीति",
    footerContact: "संपर्क",
  },
} as const;
