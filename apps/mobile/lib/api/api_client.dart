import 'dart:math';

import 'package:dio/dio.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import '../config/env.dart';
import 'models.dart';

/// Secure token storage abstraction (production uses flutter_secure_storage; tests inject fake).
abstract class TokenStore {
  Future<String?> readAccessToken();
  Future<String?> readRefreshToken();
  Future<void> writeTokens({required String accessToken, required String refreshToken});
  Future<void> clear();
}

class SecureTokenStore implements TokenStore {
  SecureTokenStore([FlutterSecureStorage? storage])
      : _storage = storage ?? const FlutterSecureStorage();

  final FlutterSecureStorage _storage;
  static const _kAccess = 'av_access_token';
  static const _kRefresh = 'av_refresh_token';

  @override
  Future<String?> readAccessToken() => _storage.read(key: _kAccess);

  @override
  Future<String?> readRefreshToken() => _storage.read(key: _kRefresh);

  @override
  Future<void> writeTokens({required String accessToken, required String refreshToken}) async {
    await _storage.write(key: _kAccess, value: accessToken);
    await _storage.write(key: _kRefresh, value: refreshToken);
  }

  @override
  Future<void> clear() async {
    await _storage.delete(key: _kAccess);
    await _storage.delete(key: _kRefresh);
  }
}

/// Typed OpenAPI Dio client initialized cleanly in main.dart via [initApiClient].
class AarogyaApiClient {
  AarogyaApiClient({
    required this.env,
    required this.tokenStore,
    Dio? dio,
  }) : _dio = dio ??
            Dio(
              BaseOptions(
                baseUrl: env.apiBaseUrl,
                connectTimeout: const Duration(seconds: 10),
                receiveTimeout: const Duration(seconds: 15),
                headers: const <String, String>{'Accept': 'application/json'},
              ),
            ) {
    _dio.interceptors.add(
      InterceptorsWrapper(
        onRequest: (options, handler) async {
          final token = await tokenStore.readAccessToken();
          if (token != null && token.isNotEmpty) {
            options.headers['Authorization'] = 'Bearer $token';
          }
          final method = options.method.toUpperCase();
          final isMutating =
              method == 'POST' || method == 'PUT' || method == 'PATCH' || method == 'DELETE';
          if (isMutating &&
              options.path.startsWith('/v1/') &&
              !options.path.startsWith('/v1/auth/') &&
              !options.headers.containsKey('Idempotency-Key')) {
            options.headers['Idempotency-Key'] = _generateIdempotencyKey();
          }
          handler.next(options);
        },
      ),
    );
  }

  final EnvConfig env;
  final TokenStore tokenStore;
  final Dio _dio;
  static final Random _rng = Random.secure();

  static String _generateIdempotencyKey() {
    final ts = DateTime.now().microsecondsSinceEpoch.toRadixString(16);
    final rand = _rng.nextInt(1 << 30).toRadixString(16);
    return 'mob-$ts-$rand';
  }

  Future<Map<String, dynamic>> sendOtp(String phoneE164) async {
    final res = await _dio.post<Map<String, dynamic>>(
      '/v1/auth/send-otp',
      data: <String, dynamic>{'phone_e164': phoneE164},
    );
    return res.data ?? <String, dynamic>{};
  }

  Future<AuthSession> verifyOtp({
    required String phoneE164,
    required String requestId,
    required String otp,
    required bool dpdpConsentAccepted,
  }) async {
    final res = await _dio.post<Map<String, dynamic>>(
      '/v1/auth/verify-otp',
      data: <String, dynamic>{
        'phone_e164': phoneE164,
        'request_id': requestId,
        'otp': otp,
      },
    );
    final session = AuthSession.fromJson(res.data!);
    await tokenStore.writeTokens(
      accessToken: session.accessToken,
      refreshToken: session.refreshToken,
    );
    return session;
  }

  Future<AuthSession> googleLogin({
    required String idToken,
    required bool dpdpConsentAccepted,
    String surface = 'customer',
  }) async {
    final res = await _dio.post<Map<String, dynamic>>(
      '/v1/auth/google',
      data: <String, dynamic>{
        'id_token': idToken,
        'surface': surface,
        'dpdp_consent_accepted': dpdpConsentAccepted,
      },
    );
    final session = AuthSession.fromJson(res.data!);
    await tokenStore.writeTokens(
      accessToken: session.accessToken,
      refreshToken: session.refreshToken,
    );
    return session;
  }

  Future<void> logout() async {
    final refresh = await tokenStore.readRefreshToken();
    try {
      if (refresh != null && refresh.isNotEmpty) {
        await _dio.post<void>(
          '/v1/auth/logout',
          data: <String, dynamic>{'refresh_token': refresh},
        );
      }
    } finally {
      await tokenStore.clear();
    }
  }

  Future<Map<String, dynamic>> startShift({
    required String vehicleId,
    List<String> staffUserIds = const <String>[],
  }) async {
    final res = await _dio.post<Map<String, dynamic>>(
      '/v1/fleet/shifts',
      data: <String, dynamic>{
        'vehicle_id': vehicleId,
        'staff_user_ids': staffUserIds,
      },
    );
    return res.data ?? <String, dynamic>{};
  }

  Future<Map<String, dynamic>> submitReadinessCheck({
    required String shiftId,
    required String vehicleId,
    required bool oxygenOk,
    required bool aedDefibOk,
    required bool stretcherOk,
    required bool firstAidOk,
    bool acDeepFreezeOk = false,
    String? notes,
  }) async {
    final safeShift = Uri.encodeComponent(shiftId);
    final res = await _dio.post<Map<String, dynamic>>(
      '/v1/fleet/shifts/$safeShift/readiness-check',
      data: <String, dynamic>{
        'vehicle_id': vehicleId,
        'oxygen_ok': oxygenOk,
        'aed_defib_ok': aedDefibOk,
        'stretcher_ok': stretcherOk,
        'first_aid_ok': firstAidOk,
        'ac_deep_freeze_ok': acDeepFreezeOk,
        'notes': notes,
      },
    );
    return res.data ?? <String, dynamic>{};
  }

  Future<Map<String, dynamic>> setSanitizationHold({
    required String vehicleId,
    required String reason,
  }) async {
    final safeVeh = Uri.encodeComponent(vehicleId);
    final res = await _dio.post<Map<String, dynamic>>(
      '/v1/fleet/vehicles/$safeVeh/sanitization-hold',
      data: <String, dynamic>{'reason': reason},
    );
    return res.data ?? <String, dynamic>{};
  }

  Future<Map<String, dynamic>> releaseSanitizationHold(String vehicleId) async {
    final safeVeh = Uri.encodeComponent(vehicleId);
    final res = await _dio.post<Map<String, dynamic>>(
      '/v1/fleet/vehicles/$safeVeh/release-hold',
    );
    return res.data ?? <String, dynamic>{};
  }

  Future<OperatorEarningsDto> getOperatorEarnings(String operatorId) async {
    final safeOp = Uri.encodeComponent(operatorId);
    final res = await _dio.get<Map<String, dynamic>>(
      '/v1/reporting/operator-earnings/$safeOp',
    );
    return OperatorEarningsDto.fromJson(res.data ?? <String, dynamic>{});
  }

  Future<void> sendGpsHeartbeat(GpsHeartbeatPayload payload) async {
    await _dio.post<void>(
      '/v1/fleet/gps/heartbeat',
      data: payload.toJson(),
    );
  }

  Future<Map<String, dynamic>> acceptOffer(String offerId) async {
    final safeId = Uri.encodeComponent(offerId);
    final res = await _dio.post<Map<String, dynamic>>('/v1/offers/$safeId/accept');
    return res.data ?? <String, dynamic>{};
  }

  Future<Map<String, dynamic>> verifyPatientPin({
    required String tripId,
    required String pin,
    required int assignmentEpoch,
  }) async {
    final safeId = Uri.encodeComponent(tripId);
    final res = await _dio.post<Map<String, dynamic>>(
      '/v1/trips/$safeId/verify-pin',
      data: <String, dynamic>{'pin': pin, 'assignment_epoch': assignmentEpoch},
    );
    return res.data ?? <String, dynamic>{};
  }

  Future<Map<String, dynamic>> markTripEnRoute({
    required String tripId,
    int? assignmentEpoch,
  }) async {
    final safeId = Uri.encodeComponent(tripId);
    final res = await _dio.post<Map<String, dynamic>>(
      '/v1/trips/$safeId/en-route',
      data: <String, dynamic>{'assignment_epoch': assignmentEpoch},
    );
    return res.data ?? <String, dynamic>{};
  }

  Future<Map<String, dynamic>> markTripArrived({
    required String tripId,
    int? assignmentEpoch,
  }) async {
    final safeId = Uri.encodeComponent(tripId);
    final res = await _dio.post<Map<String, dynamic>>(
      '/v1/trips/$safeId/arrived',
      data: <String, dynamic>{'assignment_epoch': assignmentEpoch},
    );
    return res.data ?? <String, dynamic>{};
  }

  Future<Map<String, dynamic>> startTrip({
    required String tripId,
    int? assignmentEpoch,
  }) async {
    final safeId = Uri.encodeComponent(tripId);
    final res = await _dio.post<Map<String, dynamic>>(
      '/v1/trips/$safeId/start',
      data: <String, dynamic>{'assignment_epoch': assignmentEpoch},
    );
    return res.data ?? <String, dynamic>{};
  }

  Future<Map<String, dynamic>> completeTrip({
    required String tripId,
    int? assignmentEpoch,
  }) async {
    final safeId = Uri.encodeComponent(tripId);
    final res = await _dio.post<Map<String, dynamic>>(
      '/v1/trips/$safeId/complete',
      data: <String, dynamic>{'assignment_epoch': assignmentEpoch},
    );
    return res.data ?? <String, dynamic>{};
  }

  Future<Map<String, dynamic>> collectCash({
    required String tripId,
    required double driverLat,
    required double driverLng,
  }) async {
    final res = await _dio.post<Map<String, dynamic>>(
      '/v1/billing/cash/collect',
      data: <String, dynamic>{
        'trip_id': tripId,
        'driver_location': <String, double>{'lat': driverLat, 'lng': driverLng},
      },
    );
    return res.data ?? <String, dynamic>{};
  }

  Future<Map<String, dynamic>> presignDocument({
    required String category,
    required String filename,
    required String contentType,
  }) async {
    final res = await _dio.post<Map<String, dynamic>>(
      '/v1/core/documents/presign',
      data: <String, dynamic>{
        'category': category,
        'filename': filename,
        'content_type': contentType,
      },
    );
    return res.data ?? <String, dynamic>{};
  }

  Future<Map<String, dynamic>> submitPrivacyDataRequest({
    required String kind,
    required String reason,
  }) async {
    final res = await _dio.post<Map<String, dynamic>>(
      '/v1/privacy/data-requests',
      data: <String, dynamic>{'kind': kind, 'reason': reason},
    );
    return res.data ?? <String, dynamic>{};
  }

  Future<Map<String, dynamic>> revokeConsent({
    required String purpose,
    String reason = 'User withdrew consent via mobile app',
  }) async {
    final res = await _dio.post<Map<String, dynamic>>(
      '/v1/privacy/consents/revoke',
      data: <String, dynamic>{'purpose': purpose, 'reason': reason},
    );
    return res.data ?? <String, dynamic>{};
  }

  Future<UnservicedDemandResponse> reportUnservicedDemand({
    required String verticalCode,
    required String? servicePillar,
    required double lat,
    required double lng,
    required String city,
    required String pincode,
  }) async {
    final res = await _dio.post<Map<String, dynamic>>(
      '/v1/growth/unserviced-demand',
      data: <String, dynamic>{
        'vertical_code': verticalCode,
        'service_pillar': servicePillar,
        'lat': lat,
        'lng': lng,
        'city': city,
        'pincode': pincode,
      },
    );
    return UnservicedDemandResponse.fromJson(res.data!);
  }

  Future<OperatorReferralResponse> submitOperatorReferral({
    required String operatorName,
    required String operatorPhone,
    required String city,
    required String pincode,
    String verticalCode = 'vahan',
    String? notes,
  }) async {
    final res = await _dio.post<Map<String, dynamic>>(
      '/v1/growth/operator-referrals',
      data: <String, dynamic>{
        'operator_name': operatorName,
        'operator_phone': operatorPhone,
        'city': city,
        'pincode': pincode,
        'vertical_code': verticalCode,
        'notes': notes,
      },
    );
    return OperatorReferralResponse.fromJson(res.data!);
  }

  Future<List<ShravanPlanDto>> getSevaPlans() async {
    final res = await _dio.get<Map<String, dynamic>>('/v1/seva/plans');
    final rawPlans = (res.data?['plans'] as List<dynamic>? ?? const <dynamic>[]);
    return rawPlans
        .map((e) => ShravanPlanDto.fromJson(e as Map<String, dynamic>))
        .toList(growable: false);
  }

  Future<List<SevaServiceItemDto>> getSevaCatalog() async {
    final res = await _dio.get<Map<String, dynamic>>('/v1/seva/catalog');
    final rawItems = (res.data?['items'] as List<dynamic>? ?? const <dynamic>[]);
    return rawItems
        .map((e) => SevaServiceItemDto.fromJson(e as Map<String, dynamic>))
        .toList(growable: false);
  }

  Future<SevaSubscriptionDto> createSevaSubscription({
    required String householdId,
    required String tier,
    required bool isCouple,
    String billingCycle = 'monthly',
  }) async {
    final res = await _dio.post<Map<String, dynamic>>(
      '/v1/seva/subscriptions',
      data: <String, dynamic>{
        'household_id': householdId,
        'tier': tier,
        'is_couple': isCouple,
        'billing_cycle': billingCycle,
      },
    );
    return SevaSubscriptionDto.fromJson(res.data!);
  }

  Future<Map<String, dynamic>> setSevaAvailability({
    required String practitionerId,
    required SevaAvailabilityMode mode,
  }) async {
    final safeId = Uri.encodeComponent(practitionerId);
    final res = await _dio.patch<Map<String, dynamic>>(
      '/v1/seva/practitioners/$safeId/availability',
      data: <String, dynamic>{'mode': mode.apiValue},
    );
    return res.data ?? <String, dynamic>{};
  }

  Future<Map<String, dynamic>> startSevaVisit({
    required String visitId,
    required String patientOtp,
  }) async {
    final safeId = Uri.encodeComponent(visitId);
    final res = await _dio.post<Map<String, dynamic>>(
      '/v1/seva/visits/$safeId/start',
      data: <String, dynamic>{'patient_otp': patientOtp},
    );
    return res.data ?? <String, dynamic>{};
  }

  Future<Map<String, dynamic>> uploadSevaBiowaste({
    required String visitId,
    required String biowastePhotoKey,
  }) async {
    final safeId = Uri.encodeComponent(visitId);
    final res = await _dio.post<Map<String, dynamic>>(
      '/v1/seva/visits/$safeId/biowaste',
      data: <String, dynamic>{'biowaste_photo_key': biowastePhotoKey},
    );
    return res.data ?? <String, dynamic>{};
  }

  Future<Map<String, dynamic>> preSlotCheckin(String visitId) async {
    final safeId = Uri.encodeComponent(visitId);
    final res = await _dio.post<Map<String, dynamic>>('/v1/seva/visits/$safeId/checkin');
    return res.data ?? <String, dynamic>{};
  }

  Future<Map<String, dynamic>> triggerSilentSos(String visitId) async {
    final safeId = Uri.encodeComponent(visitId);
    final res = await _dio.post<Map<String, dynamic>>('/v1/seva/visits/$safeId/sos');
    return res.data ?? <String, dynamic>{};
  }

  Future<Map<String, dynamic>> completeSevaVisit(String visitId) async {
    final safeId = Uri.encodeComponent(visitId);
    final res = await _dio.post<Map<String, dynamic>>('/v1/seva/visits/$safeId/complete');
    return res.data ?? <String, dynamic>{};
  }

  Future<List<SevaSubscriptionDto>> listSevaSubscriptions() async {
    final res = await _dio.get<Map<String, dynamic>>('/v1/seva/subscriptions');
    final items = (res.data?['items'] as List<dynamic>? ?? const <dynamic>[])
        .cast<Map<String, dynamic>>();
    return items.map(SevaSubscriptionDto.fromJson).toList(growable: false);
  }

  Future<Map<String, dynamic>> updateSevaSubscriptionStatus({
    required String subscriptionId,
    required String status,
    String? reason,
  }) async {
    final safeId = Uri.encodeComponent(subscriptionId);
    final res = await _dio.patch<Map<String, dynamic>>(
      '/v1/seva/subscriptions/$safeId/status',
      data: <String, dynamic>{
        'status': status,
        if (reason != null && reason.isNotEmpty) 'reason': reason,
      },
    );
    return res.data ?? <String, dynamic>{};
  }

  Future<void> uploadPresignedBytes({
    required String uploadUrl,
    required List<int> bytes,
    required String contentType,
  }) async {
    await Dio().put<void>(
      uploadUrl,
      data: Stream<List<int>>.fromIterable(<List<int>>[bytes]),
      options: Options(
        headers: <String, dynamic>{
          'Content-Type': contentType,
          'Content-Length': bytes.length,
        },
      ),
    );
  }

  Future<CareerSummaryDto> getPractitionerCareer(String practitionerId) async {
    final safeId = Uri.encodeComponent(practitionerId);
    final res = await _dio.get<Map<String, dynamic>>(
      '/v1/seva/career/practitioners/$safeId',
    );
    return CareerSummaryDto.fromJson(res.data ?? <String, dynamic>{});
  }

  Future<List<GigEarningsEntryDto>> listGigEarnings(String practitionerId) async {
    final safeId = Uri.encodeComponent(practitionerId);
    final res = await _dio.get<Map<String, dynamic>>(
      '/v1/billing/gig-ledger/entries',
      queryParameters: <String, dynamic>{'practitioner_id': safeId},
    );
    final items = (res.data?['items'] as List<dynamic>? ?? const <dynamic>[])
        .cast<Map<String, dynamic>>();
    return items.map(GigEarningsEntryDto.fromJson).toList(growable: false);
  }

  Future<EmergencyEscalationDto> triggerEmergencyEscalation({
    String? visitId,
    String? householdId,
    required String patientName,
    required String pickupAddress,
    required double pickupLat,
    required double pickupLng,
    required String destinationHospital,
    required String clinicalSummary,
  }) async {
    final res = await _dio.post<Map<String, dynamic>>(
      '/v1/seva/emergency-escalations',
      data: <String, dynamic>{
        if (visitId != null && visitId.isNotEmpty) 'visit_id': visitId,
        if (householdId != null && householdId.isNotEmpty) 'household_id': householdId,
        'patient_name': patientName,
        'pickup_address': pickupAddress,
        'pickup_lat': pickupLat,
        'pickup_lng': pickupLng,
        'destination_hospital': destinationHospital,
        'acuity_level': 'high_acuity_als',
        'clinical_summary': clinicalSummary,
      },
    );
    return EmergencyEscalationDto.fromJson(res.data ?? <String, dynamic>{});
  }
}

AarogyaApiClient? _singletonClient;

/// Initializes the canonical API client at app startup (fixes MVP's missing initApiClient).
AarogyaApiClient initApiClient(EnvConfig env, {TokenStore? tokenStore}) {
  _singletonClient = AarogyaApiClient(
    env: env,
    tokenStore: tokenStore ?? SecureTokenStore(),
  );
  return _singletonClient!;
}

AarogyaApiClient get apiClient {
  final client = _singletonClient;
  if (client == null) {
    throw StateError('initApiClient() must be called before accessing apiClient');
  }
  return client;
}
