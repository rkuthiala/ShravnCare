import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:google_sign_in/google_sign_in.dart';

import '../api/api_client.dart';
import '../api/models.dart';
import '../config/env.dart';
import '../i18n/strings.dart';

final envConfigProvider = Provider<EnvConfig>((ref) => EnvConfig.fromEnvironment());

final apiClientProvider = Provider<AarogyaApiClient>((ref) {
  final env = ref.watch(envConfigProvider);
  return initApiClient(env);
});

final localeProvider = StateProvider<AppLocale>((ref) => AppLocale.en);

final stringsProvider = Provider<AppStrings>((ref) {
  return AppStrings(ref.watch(localeProvider));
});

/// Injectable Google Sign-In token fetcher (production uses google_sign_in; tests inject fake).
typedef GoogleIdTokenFetcher = Future<String?> Function();

Future<String?> defaultGoogleIdTokenFetcher(String clientId) async {
  final gsi = GoogleSignIn(
    scopes: const <String>['email', 'profile'],
    serverClientId: clientId.isEmpty ? null : clientId,
  );
  final account = await gsi.signIn();
  if (account == null) {
    return null;
  }
  final auth = await account.authentication;
  return auth.idToken;
}

class AuthState {
  const AuthState({
    this.session,
    this.pendingRequestId,
    this.isLoading = false,
    this.errorMessage,
  });

  final AuthSession? session;
  final String? pendingRequestId;
  final bool isLoading;
  final String? errorMessage;

  bool get isAuthenticated => session != null;

  AuthState copyWith({
    AuthSession? session,
    bool clearSession = false,
    String? pendingRequestId,
    bool? isLoading,
    String? errorMessage,
    bool clearError = false,
  }) {
    return AuthState(
      session: clearSession ? null : (session ?? this.session),
      pendingRequestId: pendingRequestId ?? this.pendingRequestId,
      isLoading: isLoading ?? this.isLoading,
      errorMessage: clearError ? null : (errorMessage ?? this.errorMessage),
    );
  }
}

class AuthNotifier extends StateNotifier<AuthState> {
  AuthNotifier({
    required this.client,
    GoogleIdTokenFetcher? googleTokenFetcher,
  })  : _googleTokenFetcher =
            googleTokenFetcher ?? (() => defaultGoogleIdTokenFetcher(client.env.googleClientId)),
        super(const AuthState());

  final AarogyaApiClient client;
  final GoogleIdTokenFetcher _googleTokenFetcher;

  Future<bool> sendOtp(String phoneE164) async {
    state = state.copyWith(isLoading: true, clearError: true);
    try {
      final res = await client.sendOtp(phoneE164);
      state = state.copyWith(
        isLoading: false,
        pendingRequestId: res['request_id'] as String?,
      );
      return true;
    } catch (err) {
      state = state.copyWith(isLoading: false, errorMessage: err.toString());
      return false;
    }
  }

  Future<bool> verifyOtp({
    required String phoneE164,
    required String otp,
    required bool dpdpConsentAccepted,
    String? requestId,
  }) async {
    if (!dpdpConsentAccepted) {
      state = state.copyWith(errorMessage: 'DPDP Act 2023 consent is required before signing in.');
      return false;
    }
    final effectiveReqId = requestId ?? state.pendingRequestId;
    if (effectiveReqId == null || effectiveReqId.isEmpty) {
      state = state.copyWith(errorMessage: 'Request an OTP first before verifying.');
      return false;
    }
    state = state.copyWith(isLoading: true, clearError: true);
    try {
      final session = await client.verifyOtp(
        phoneE164: phoneE164,
        requestId: effectiveReqId,
        otp: otp,
        dpdpConsentAccepted: dpdpConsentAccepted,
      );
      state = AuthState(session: session);
      return true;
    } catch (err) {
      state = state.copyWith(isLoading: false, errorMessage: err.toString());
      return false;
    }
  }

  Future<bool> signInWithGoogle({required bool dpdpConsentAccepted}) async {
    if (!dpdpConsentAccepted) {
      state = state.copyWith(errorMessage: 'DPDP Act 2023 consent is required before Google sign-in.');
      return false;
    }
    state = state.copyWith(isLoading: true, clearError: true);
    try {
      final idToken = await _googleTokenFetcher();
      if (idToken == null || idToken.isEmpty) {
        state = state.copyWith(
          isLoading: false,
          errorMessage: 'Google sign-in was cancelled or returned no ID token.',
        );
        return false;
      }
      final session = await client.googleLogin(
        idToken: idToken,
        dpdpConsentAccepted: dpdpConsentAccepted,
        surface: 'customer',
      );
      state = AuthState(session: session);
      return true;
    } catch (err) {
      state = state.copyWith(isLoading: false, errorMessage: err.toString());
      return false;
    }
  }

  Future<void> logout() async {
    await client.logout();
    state = const AuthState();
  }
}

final authStateProvider = StateNotifierProvider<AuthNotifier, AuthState>((ref) {
  return AuthNotifier(client: ref.watch(apiClientProvider));
});
