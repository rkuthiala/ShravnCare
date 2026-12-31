/// Bilingual English / Hindi strings for ShravnCare Mobile.
enum AppLocale { en, hi }

class AppStrings {
  const AppStrings(this.locale);

  final AppLocale locale;

  bool get isHindi => locale == AppLocale.hi;

  String get appTitle => isHindi ? 'श्रवण केयर' : 'ShravnCare';
  String get signInTitle => isHindi ? 'श्रवण केयर में साइन इन करें' : 'Sign in to ShravnCare';
  String get phoneLabel => isHindi ? 'मोबाइल नंबर (+91)' : 'Mobile number (+91)';
  String get otpLabel => isHindi ? '6-अंकीय OTP कोड' : '6-digit OTP code';
  String get sendOtp => isHindi ? 'OTP भेजें' : 'Send OTP';
  String get verifySignIn => isHindi ? 'सत्यापित करें और साइन इन करें' : 'Verify & sign in';
  String get continueWithGoogle => isHindi ? 'Google से जारी रखें' : 'Continue with Google';
  String get dpdpConsent => isHindi
      ? 'मैं DPDP अधिनियम 2023 के अंतर्गत देखभाल रिकॉर्ड और सहमति लॉगिंग की अनुमति देता/देती हूँ।'
      : 'I consent to home-care coordination records under the DPDP Act 2023.';
  String get orDivider => isHindi ? 'या' : 'or';

  // Family & Home Care
  String get shravnCareTitle =>
      isHindi ? 'श्रवण केयर (होम नर्सिंग)' : 'ShravnCare (Home Nursing)';
  String get shravanPlansHeading =>
      isHindi ? 'मासिक श्रवण केयर प्लान' : 'Monthly ShravnCare Plans';
  String get fixedNurseLabel =>
      isHindi ? 'नियमित प्राइमरी और बैकअप नर्स' : 'Fixed Primary & Backup Nurse';
  String get whatsappVitalsToggle =>
      isHindi ? 'परिवार को लाइव WhatsApp वाइटल्स भेजें' : 'Send live vitals on WhatsApp to family';
  String get escalateEmergencyButton =>
      isHindi ? '1-टैप इमरजेंसी पार्टनर एस्केलेशन' : '1-Tap Emergency Partner Escalation';
  String get call108Primary =>
      isHindi ? 'आपातकाल के लिए 108 / 112 पर कॉल करें' : 'Call 108 / 112 for emergencies';
  String get pausePlan => isHindi ? 'प्लान रोकें' : 'Pause Plan';
  String get cancelPlan => isHindi ? 'प्लान रद्द करें' : 'Cancel Plan';
  String get resumePlan => isHindi ? 'प्लान पुनः शुरू करें' : 'Resume Plan';

  // Clinician Partner
  String get sevaPartnerTitle =>
      isHindi ? 'श्रवण केयर क्लिनिकल पार्टनर (L1-L4)' : 'ShravnCare Clinician (L1-L4)';
  String get preSlotCheckin =>
      isHindi ? '30-मिनट पूर्व स्लॉट चेक-इन' : '30-min pre-slot check-in';
  String get startVisitOtp =>
      isHindi ? '4-अंकीय मरीज़ OTP से विजिट शुरू करें' : 'Start visit with 4-digit patient OTP';
  String get uploadBiowastePhoto =>
      isHindi ? 'अनिवार्य BMW बायो-वेस्ट फोटो अपलोड करें' : 'Upload mandatory BMW bio-waste photo';
  String get completeVisitPayout =>
      isHindi ? 'विजिट पूर्ण करें' : 'Complete visit';
  String get postInjectionTimer =>
      isHindi ? '15-मिनट पोस्ट-इंजेक्शन निगरानी टाइमर' : '15-min post-injection wait timer';
  String get silentSosAction =>
      isHindi ? '1-टैप साइलेंट SOS अलर्ट' : '1-Tap Silent SOS Alert';
  String get careerLadderTitle =>
      isHindi ? 'करियर सीढ़ी और TDS 194J आय विवरण' : 'Career Ladder & TDS 194J Earnings';
}
