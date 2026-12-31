import 'package:flutter/material.dart';

/// Compile-time environment configuration for ShravnCare Mobile.
class EnvConfig {
  const EnvConfig({
    required this.apiBaseUrl,
    required this.wsUrl,
    required this.tenantBrandId,
    required this.googleClientId,
    required this.sentryDsn,
    required this.appEnv,
  });

  final String apiBaseUrl;
  final String wsUrl;
  final String tenantBrandId;
  final String googleClientId;
  final String sentryDsn;
  final String appEnv;

  factory EnvConfig.fromEnvironment() {
    return EnvConfig(
      apiBaseUrl: const String.fromEnvironment(
        'API_BASE_URL',
        defaultValue: 'http://localhost:8000',
      ),
      wsUrl: const String.fromEnvironment(
        'WS_URL',
        defaultValue: 'ws://localhost:8000/v1/realtime/ws',
      ),
      tenantBrandId: const String.fromEnvironment(
        'TENANT_BRAND_ID',
        defaultValue: 'shravan-care',
      ),
      googleClientId: const String.fromEnvironment('GOOGLE_CLIENT_ID', defaultValue: ''),
      sentryDsn: const String.fromEnvironment('SENTRY_DSN', defaultValue: ''),
      appEnv: const String.fromEnvironment('APP_ENV', defaultValue: 'development'),
    );
  }

  /// Fail-fast validation invoked before runApp().
  void assertConfigured() {
    final apiUri = Uri.tryParse(apiBaseUrl);
    if (apiUri == null || !apiUri.hasScheme || apiUri.host.isEmpty) {
      throw StateError('Invalid API_BASE_URL: $apiBaseUrl');
    }
    final wsUri = Uri.tryParse(wsUrl);
    if (wsUri == null || !wsUri.hasScheme || wsUri.host.isEmpty) {
      throw StateError('Invalid WS_URL: $wsUrl');
    }
    if (appEnv == 'production') {
      if (apiUri.scheme != 'https') {
        throw StateError('Production API_BASE_URL must use https://');
      }
      if (wsUri.scheme != 'wss') {
        throw StateError('Production WS_URL must use wss://');
      }
    }
  }
}

/// Direction C - Warm Clinical Command tokens.
class BrandTheme {
  const BrandTheme({
    required this.brandName,
    required this.primary,
    required this.canvas,
    required this.surface,
    required this.surfaceAlt,
    required this.hairline,
    required this.ink,
    required this.inkMuted,
    required this.alsCrimson,
    required this.warningTerracotta,
    required this.successEmerald,
  });

  final String brandName;
  final Color primary;
  final Color canvas;
  final Color surface;
  final Color surfaceAlt;
  final Color hairline;
  final Color ink;
  final Color inkMuted;
  final Color alsCrimson;
  final Color warningTerracotta;
  final Color successEmerald;

  static const BrandTheme directionCDefault = BrandTheme(
    brandName: 'ShravnCare',
    primary: Color(0xFF0F5132),
    canvas: Color(0xFFFBF8F3),
    surface: Color(0xFFFFFFFF),
    surfaceAlt: Color(0xFFF4EFE6),
    hairline: Color(0xFFDFD7C8),
    ink: Color(0xFF1A1917),
    inkMuted: Color(0xFF5C5549),
    alsCrimson: Color(0xFFB42318),
    warningTerracotta: Color(0xFFC2410C),
    successEmerald: Color(0xFF067647),
  );

  factory BrandTheme.forTenant(String tenantBrandId, {String? customName, Color? customPrimary}) {
    return BrandTheme(
      brandName: customName ??
          (tenantBrandId == 'shravan-care' ? 'ShravnCare' : tenantBrandId),
      primary: customPrimary ?? directionCDefault.primary,
      canvas: directionCDefault.canvas,
      surface: directionCDefault.surface,
      surfaceAlt: directionCDefault.surfaceAlt,
      hairline: directionCDefault.hairline,
      ink: directionCDefault.ink,
      inkMuted: directionCDefault.inkMuted,
      alsCrimson: directionCDefault.alsCrimson,
      warningTerracotta: directionCDefault.warningTerracotta,
      successEmerald: directionCDefault.successEmerald,
    );
  }

  ThemeData toMaterialTheme() {
    final scheme = ColorScheme.light(
      primary: primary,
      onPrimary: Colors.white,
      surface: surface,
      onSurface: ink,
      error: alsCrimson,
      onError: Colors.white,
    );
    return ThemeData(
      useMaterial3: true,
      colorScheme: scheme,
      scaffoldBackgroundColor: canvas,
      appBarTheme: AppBarTheme(
        backgroundColor: surface,
        foregroundColor: ink,
        elevation: 0,
        shape: Border(bottom: BorderSide(color: hairline)),
      ),
      cardTheme: CardThemeData(
        color: surface,
        elevation: 0,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(8),
          side: BorderSide(color: hairline),
        ),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          backgroundColor: primary,
          foregroundColor: Colors.white,
          minimumSize: const Size(44, 48),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          foregroundColor: ink,
          minimumSize: const Size(44, 48),
          side: BorderSide(color: hairline),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
        ),
      ),
    );
  }
}
