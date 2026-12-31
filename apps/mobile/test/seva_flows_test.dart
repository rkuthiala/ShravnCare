import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:aarogyavahan_mobile/api/api_client.dart';
import 'package:aarogyavahan_mobile/api/models.dart';
import 'package:aarogyavahan_mobile/config/env.dart';
import 'package:aarogyavahan_mobile/features/seva/seva_partner_screen.dart';
import 'package:aarogyavahan_mobile/features/seva/shravan_family_screen.dart';
import 'package:aarogyavahan_mobile/state/auth_state.dart';

class _MemTokenStore implements TokenStore {
  @override
  Future<void> clear() async {}
  @override
  Future<String?> readAccessToken() async => 'tok_test';
  @override
  Future<String?> readRefreshToken() async => 'rt_test';
  @override
  Future<void> writeTokens({required String accessToken, required String refreshToken}) async {}
}

class _FakeSevaApiClient extends AarogyaApiClient {
  _FakeSevaApiClient()
      : super(
          env: const EnvConfig(
            apiBaseUrl: 'http://localhost:8000',
            wsUrl: 'ws://localhost:8000/v1/realtime/ws',
            tenantBrandId: 'shravan-care',
            googleClientId: '',
            sentryDsn: '',
            appEnv: 'test',
          ),
          tokenStore: _MemTokenStore(),
          dio: Dio(),
        );

  bool escalateCalled = false;
  bool biowasteCalled = false;
  bool bytesUploaded = false;
  bool completeCalled = false;
  String? updatedSubStatus;

  @override
  Future<List<ShravanPlanDto>> getSevaPlans() async => const <ShravanPlanDto>[];

  @override
  Future<List<SevaServiceItemDto>> getSevaCatalog() async => const <SevaServiceItemDto>[
        SevaServiceItemDto(
          code: 'P1_SKILLED_NURSING',
          nameEn: 'Skilled Nursing Visit',
          nameHi: 'कुशल नर्सिंग विजिट',
          minSkillLevel: 'l2_gnm_bsc',
          singlePricePaise: 79900,
          singlePriceDisplay: '₹799',
          requiresRx: false,
          generatesBiowaste: true,
        ),
      ];

  @override
  Future<List<SevaSubscriptionDto>> listSevaSubscriptions() async => const <SevaSubscriptionDto>[
        SevaSubscriptionDto(
          id: 'sub-live-1',
          tier: 'gold',
          billingCycle: 'monthly',
          billedAmountPaise: 329900,
          billedAmountDisplay: '₹3,299',
          status: 'active',
          householdId: 'hh-live-1',
        ),
      ];

  @override
  Future<Map<String, dynamic>> updateSevaSubscriptionStatus({
    required String subscriptionId,
    required String status,
    String? reason,
  }) async {
    updatedSubStatus = status;
    return <String, dynamic>{'id': subscriptionId, 'status': status};
  }

  @override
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
    escalateCalled = true;
    return const EmergencyEscalationDto(
      id: 'esc-partner-99',
      status: 'dispatched',
      assignedVendorCode: 'red_health',
      reportedEtaMinutes: 8,
      liveTrackingUrl: 'https://track.shravncare.in/esc-99',
    );
  }

  @override
  Future<Map<String, dynamic>> startSevaVisit({
    required String visitId,
    required String patientOtp,
  }) async =>
      <String, dynamic>{'id': visitId, 'status': 'in_progress'};

  @override
  Future<Map<String, dynamic>> presignDocument({
    required String category,
    required String filename,
    required String contentType,
  }) async =>
      <String, dynamic>{
        'object_key': '$category/$filename',
        'upload_url': 'https://storage.shravncare.in/upload',
        'expires_in_seconds': 300,
      };

  @override
  Future<void> uploadPresignedBytes({
    required String uploadUrl,
    required List<int> bytes,
    required String contentType,
  }) async {
    bytesUploaded = bytes.isNotEmpty;
  }

  @override
  Future<Map<String, dynamic>> triggerSilentSos(String visitId) async =>
      <String, dynamic>{'id': visitId, 'status': 'sos_dispatched'};

  @override
  Future<Map<String, dynamic>> preSlotCheckin(String visitId) async =>
      <String, dynamic>{'id': visitId, 'status': 'arrived'};

  @override
  Future<Map<String, dynamic>> uploadSevaBiowaste({
    required String visitId,
    required String biowastePhotoKey,
  }) async {
    biowasteCalled = true;
    return <String, dynamic>{'id': visitId, 'biowaste_photo_key': biowastePhotoKey};
  }

  @override
  Future<Map<String, dynamic>> completeSevaVisit(String visitId) async {
    completeCalled = true;
    return <String, dynamic>{'id': visitId, 'status': 'completed', 'payout_eligible': true};
  }

  @override
  Future<CareerSummaryDto> getPractitionerCareer(String practitionerId) async =>
      const CareerSummaryDto(
        currentTier: 'TIER_2_GERIATRIC_SPECIALIST',
        verifiedVisitsCount: 24,
        upskillingCreditBalanceInr: '₹1,200',
        dispatchPausedCertExpiry: false,
      );

  @override
  Future<List<GigEarningsEntryDto>> listGigEarnings(String practitionerId) async =>
      const <GigEarningsEntryDto>[
        GigEarningsEntryDto(
          id: 'gig-1',
          workType: 'nursing_visit',
          grossFeeDisplay: '₹1,500',
          tdsDisplay: '₹150',
          netPayableDisplay: '₹1,350',
        ),
      ];
}

void main() {
  testWidgets(
      'ShravanFamilyScreen pauses subscription and confirms 1-tap emergency partner escalation',
      (tester) async {
    final fakeApi = _FakeSevaApiClient();
    await tester.pumpWidget(
      ProviderScope(
        overrides: [apiClientProvider.overrideWithValue(fakeApi)],
        child: const MaterialApp(
          home: ShravanFamilyScreen(
            activeVisitId: 'visit-live-01',
            householdId: 'hh-live-1',
            pickupLat: 28.6139,
            pickupLng: 77.2090,
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Fixed Primary & Backup Nurse'), findsOneWidget);
    await tester.tap(find.text('Pause Plan'));
    await tester.pumpAndSettle();
    expect(fakeApi.updatedSubStatus, 'paused');

    await tester.tap(find.text('1-Tap Emergency Partner Escalation'));
    await tester.pumpAndSettle();
    expect(find.text('Confirm Emergency Partner Dispatch'), findsOneWidget);

    await tester.tap(find.text('Confirm Partner Dispatch'));
    await tester.pumpAndSettle();

    expect(fakeApi.escalateCalled, isTrue);
    expect(find.textContaining('esc-partner-99'), findsOneWidget);
    expect(find.textContaining('Partner ETA: 8 min'), findsOneWidget);
  });

  testWidgets(
      'SevaPartnerScreen uploads real bio-waste bytes, enforces OTP gate, and shows Career Ladder + TDS 194J earnings',
      (tester) async {
    tester.view.physicalSize = const Size(1080, 1920);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    final fakeApi = _FakeSevaApiClient();
    await tester.pumpWidget(
      ProviderScope(
        overrides: [apiClientProvider.overrideWithValue(fakeApi)],
        child: MaterialApp(
          home: SevaPartnerScreen(
            practitionerId: 'prac-live-01',
            activeVisitId: 'visit-live-01',
            capturePhotoBytes: () async => Uint8List.fromList(<int>[1, 2, 3, 4]),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.textContaining('TIER_2_GERIATRIC_SPECIALIST'), findsOneWidget);
    expect(find.textContaining('Net ₹1,350'), findsOneWidget);

    await tester.enterText(find.byType(TextField), '4821');
    await tester.tap(find.text('Start visit with 4-digit patient OTP'));
    await tester.pumpAndSettle();

    await tester.ensureVisible(find.text('Complete visit'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Complete visit'));
    await tester.pumpAndSettle();
    expect(fakeApi.completeCalled, isFalse);

    await tester.ensureVisible(find.text('Upload mandatory BMW bio-waste photo'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Upload mandatory BMW bio-waste photo'));
    await tester.pumpAndSettle();
    expect(fakeApi.bytesUploaded, isTrue);
    expect(fakeApi.biowasteCalled, isTrue);

    await tester.ensureVisible(find.text('Complete visit'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Complete visit'));
    await tester.pumpAndSettle();
    expect(fakeApi.completeCalled, isTrue);
  });
}
