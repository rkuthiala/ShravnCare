import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:sentry_flutter/sentry_flutter.dart';

import 'api/api_client.dart';
import 'config/env.dart';
import 'router/app_router.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final env = EnvConfig.fromEnvironment();
  env.assertConfigured();
  initApiClient(env);

  if (env.sentryDsn.isNotEmpty) {
    await SentryFlutter.init(
      (options) {
        options.dsn = env.sentryDsn;
        options.environment = env.appEnv;
        options.tracesSampleRate = 0.2;
      },
      appRunner: () => runApp(ProviderScope(child: ShravnCareApp(env: env))),
    );
  } else {
    runApp(ProviderScope(child: ShravnCareApp(env: env)));
  }
}

class ShravnCareApp extends ConsumerWidget {
  const ShravnCareApp({super.key, required this.env});

  final EnvConfig env;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final router = ref.watch(appRouterProvider);
    final brand = BrandTheme.forTenant(env.tenantBrandId);
    return MaterialApp.router(
      title: brand.brandName,
      debugShowCheckedModeBanner: false,
      theme: brand.toMaterialTheme(),
      routerConfig: router,
    );
  }
}
