/// Typed Dart DTOs matching ShravnCare API (`apps/api/openapi.json`).

class AuthSession {
  const AuthSession({
    required this.accessToken,
    required this.refreshToken,
    required this.userId,
    required this.tenantId,
    required this.roles,
  });

  final String accessToken;
  final String refreshToken;
  final String userId;
  final String? tenantId;
  final List<String> roles;

  bool get isDriver => roles.contains('driver') || roles.contains('medical_staff');
  bool get isSoloOwner => roles.contains('operator_owner');
  bool get isCustomer => roles.contains('customer') || (!isDriver && !isSoloOwner);

  factory AuthSession.fromJson(Map<String, dynamic> json) {
    final rawRoles = (json['roles'] as List<dynamic>? ?? const <dynamic>[])
        .map((e) => e.toString())
        .toList(growable: false);
    return AuthSession(
      accessToken: json['access_token'] as String,
      refreshToken: json['refresh_token'] as String,
      userId: json['user_id'] as String,
      tenantId: json['tenant_id'] as String?,
      roles: rawRoles,
    );
  }
}

class UnservicedDemandResponse {
  const UnservicedDemandResponse({
    required this.eventId,
    required this.verticalCode,
    required this.city,
    required this.pincode,
    required this.messageEn,
    required this.messageHi,
    required this.emergencyHelplines,
  });

  final String eventId;
  final String verticalCode;
  final String city;
  final String pincode;
  final String messageEn;
  final String messageHi;
  final List<String> emergencyHelplines;

  factory UnservicedDemandResponse.fromJson(Map<String, dynamic> json) {
    final helplines = (json['emergency_helplines'] as List<dynamic>? ?? const ['108', '112'])
        .map((e) => e.toString())
        .toList(growable: false);
    return UnservicedDemandResponse(
      eventId: json['event_id'] as String,
      verticalCode: json['vertical_code'] as String? ?? 'vahan',
      city: json['city'] as String,
      pincode: json['pincode'] as String,
      messageEn: json['message_en'] as String,
      messageHi: json['message_hi'] as String,
      emergencyHelplines: helplines,
    );
  }
}

class OperatorReferralResponse {
  const OperatorReferralResponse({
    required this.id,
    required this.operatorName,
    required this.operatorPhone,
    required this.city,
    required this.pincode,
    required this.status,
  });

  final String id;
  final String operatorName;
  final String operatorPhone;
  final String city;
  final String pincode;
  final String status;

  factory OperatorReferralResponse.fromJson(Map<String, dynamic> json) {
    return OperatorReferralResponse(
      id: json['id'] as String,
      operatorName: json['operator_name'] as String,
      operatorPhone: json['operator_phone'] as String,
      city: json['city'] as String,
      pincode: json['pincode'] as String,
      status: json['status'] as String? ?? 'RECEIVED',
    );
  }
}

class GpsHeartbeatPayload {
  const GpsHeartbeatPayload({
    required this.vehicleId,
    required this.lat,
    required this.lng,
    required this.speedKmph,
    required this.recordedAtIso,
    required this.assignmentEpoch,
  });

  final String vehicleId;
  final double lat;
  final double lng;
  final double speedKmph;
  final String recordedAtIso;
  final int assignmentEpoch;

  Map<String, dynamic> toJson() => <String, dynamic>{
        'vehicle_id': vehicleId,
        'lat': lat,
        'lng': lng,
        'speed_kmph': speedKmph,
        'recorded_at': recordedAtIso,
        'assignment_epoch': assignmentEpoch,
      };
}

enum SevaAvailabilityMode {
  offline('offline', 'Offline'),
  scheduledCare('scheduled_care', 'Scheduled Care'),
  rapidResponseStandby('rapid_response_standby', 'Rapid Response Standby');

  const SevaAvailabilityMode(this.apiValue, this.label);
  final String apiValue;
  final String label;
}

class SevaServiceItemDto {
  const SevaServiceItemDto({
    required this.code,
    required this.nameEn,
    required this.nameHi,
    required this.minSkillLevel,
    required this.singlePricePaise,
    required this.singlePriceDisplay,
    required this.requiresRx,
    required this.generatesBiowaste,
  });

  final String code;
  final String nameEn;
  final String nameHi;
  final String minSkillLevel;
  final int singlePricePaise;
  final String singlePriceDisplay;
  final bool requiresRx;
  final bool generatesBiowaste;

  factory SevaServiceItemDto.fromJson(Map<String, dynamic> json) {
    return SevaServiceItemDto(
      code: json['code'] as String,
      nameEn: json['name_en'] as String,
      nameHi: json['name_hi'] as String,
      minSkillLevel: json['min_skill_level'] as String? ?? 'l2_gnm_bsc',
      singlePricePaise: (json['single_price_paise'] as num?)?.toInt() ?? 0,
      singlePriceDisplay: json['single_price_display'] as String? ?? '₹0',
      requiresRx: json['requires_rx'] as bool? ?? false,
      generatesBiowaste: json['generates_biowaste'] as bool? ?? false,
    );
  }
}

class SevaSubscriptionDto {
  const SevaSubscriptionDto({
    required this.id,
    required this.tier,
    required this.billingCycle,
    required this.billedAmountPaise,
    required this.billedAmountDisplay,
    this.status = 'active',
    this.householdId = '',
  });

  final String id;
  final String tier;
  final String billingCycle;
  final int billedAmountPaise;
  final String billedAmountDisplay;
  final String status;
  final String householdId;

  factory SevaSubscriptionDto.fromJson(Map<String, dynamic> json) {
    return SevaSubscriptionDto(
      id: json['id'] as String,
      tier: json['tier'] as String,
      billingCycle: json['billing_cycle'] as String? ?? 'monthly',
      billedAmountPaise: (json['billed_amount_paise'] as num?)?.toInt() ?? 0,
      billedAmountDisplay: json['billed_amount_display'] as String? ?? '₹0',
      status: json['status'] as String? ?? 'active',
      householdId: json['household_id'] as String? ?? '',
    );
  }
}

class EmergencyEscalationDto {
  const EmergencyEscalationDto({
    required this.id,
    required this.status,
    required this.assignedVendorCode,
    this.reportedEtaMinutes,
    this.liveTrackingUrl,
  });

  final String id;
  final String status;
  final String? assignedVendorCode;
  final int? reportedEtaMinutes;
  final String? liveTrackingUrl;

  factory EmergencyEscalationDto.fromJson(Map<String, dynamic> json) {
    return EmergencyEscalationDto(
      id: json['id'] as String? ?? '',
      status: json['status'] as String? ?? 'dispatched',
      assignedVendorCode: json['assigned_vendor_code'] as String?,
      reportedEtaMinutes: (json['reported_eta_minutes'] as num?)?.toInt(),
      liveTrackingUrl: json['live_tracking_url'] as String?,
    );
  }
}

class CareerSummaryDto {
  const CareerSummaryDto({
    required this.currentTier,
    required this.verifiedVisitsCount,
    required this.upskillingCreditBalanceInr,
    required this.dispatchPausedCertExpiry,
  });

  final String currentTier;
  final int verifiedVisitsCount;
  final String upskillingCreditBalanceInr;
  final bool dispatchPausedCertExpiry;

  factory CareerSummaryDto.fromJson(Map<String, dynamic> json) {
    return CareerSummaryDto(
      currentTier: json['current_tier'] as String? ?? 'TIER_1_AIDE',
      verifiedVisitsCount: (json['verified_visits_count'] as num?)?.toInt() ?? 0,
      upskillingCreditBalanceInr: json['upskilling_credit_balance_inr'] as String? ?? '₹0',
      dispatchPausedCertExpiry: json['dispatch_paused_cert_expiry'] as bool? ?? false,
    );
  }
}

class GigEarningsEntryDto {
  const GigEarningsEntryDto({
    required this.id,
    required this.workType,
    required this.grossFeeDisplay,
    required this.tdsDisplay,
    required this.netPayableDisplay,
  });

  final String id;
  final String workType;
  final String grossFeeDisplay;
  final String tdsDisplay;
  final String netPayableDisplay;

  factory GigEarningsEntryDto.fromJson(Map<String, dynamic> json) {
    return GigEarningsEntryDto(
      id: json['id'] as String? ?? '',
      workType: json['work_type'] as String? ?? 'nursing_visit',
      grossFeeDisplay: json['gross_fee_display'] as String? ?? '₹0',
      tdsDisplay: json['tds_display'] as String? ?? '₹0',
      netPayableDisplay: json['net_payable_display'] as String? ?? '₹0',
    );
  }
}

class ShravanPlanDto {
  const ShravanPlanDto({
    required this.tier,
    required this.nameEn,
    required this.nameHi,
    required this.singleMonthlyDisplay,
    required this.coupleMonthlyDisplay,
    required this.monthlyVisits,
    required this.monthlyLabCredits,
  });

  final String tier;
  final String nameEn;
  final String nameHi;
  final String singleMonthlyDisplay;
  final String coupleMonthlyDisplay;
  final int monthlyVisits;
  final int monthlyLabCredits;

  factory ShravanPlanDto.fromJson(Map<String, dynamic> json) {
    return ShravanPlanDto(
      tier: json['tier'] as String,
      nameEn: json['name_en'] as String? ?? json['tier'] as String,
      nameHi: json['name_hi'] as String? ?? json['tier'] as String,
      singleMonthlyDisplay: json['single_monthly_display'] as String? ?? '₹0',
      coupleMonthlyDisplay: json['couple_monthly_display'] as String? ?? '₹0',
      monthlyVisits: (json['monthly_visits'] as num?)?.toInt() ?? 0,
      monthlyLabCredits: (json['monthly_lab_credits'] as num?)?.toInt() ?? 0,
    );
  }
}

class OperatorEarningsDto {
  const OperatorEarningsDto({
    required this.pendingCashFeeDisplay,
    required this.shortfallInvoiceCount,
    required this.shortfallTotalDisplay,
  });

  final String pendingCashFeeDisplay;
  final int shortfallInvoiceCount;
  final String shortfallTotalDisplay;

  factory OperatorEarningsDto.fromJson(Map<String, dynamic> json) {
    return OperatorEarningsDto(
      pendingCashFeeDisplay: json['pending_cash_fee_display'] as String? ?? '₹0',
      shortfallInvoiceCount: (json['shortfall_invoice_count'] as num?)?.toInt() ?? 0,
      shortfallTotalDisplay: json['shortfall_total_display'] as String? ?? '₹0',
    );
  }
}
