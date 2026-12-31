import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../features/auth/login_screen.dart';
import '../features/seva/seva_partner_screen.dart';
import '../features/seva/shravan_family_screen.dart';
import '../state/auth_state.dart';

final appRouterProvider = Provider<GoRouter>((ref) {
  final auth = ref.watch(authStateProvider);

  return GoRouter(
    initialLocation: '/login',
    redirect: (context, state) {
      final loggedIn = auth.isAuthenticated;
      final onLogin = state.matchedLocation == '/login';

      if (!loggedIn && !onLogin) {
        return '/login';
      }
      if (loggedIn && onLogin) {
        final session = auth.session!;
        if (session.roles.contains('practitioner')) {
          return '/partner/care';
        }
        return '/family/care';
      }
      return null;
    },
    routes: [
      GoRoute(
        path: '/login',
        builder: (context, state) => const LoginScreen(),
      ),
      GoRoute(
        path: '/family/care',
        builder: (context, state) => const ShravanFamilyScreen(),
      ),
      GoRoute(
        path: '/partner/care',
        builder: (context, state) => const SevaPartnerScreen(),
      ),
    ],
  );
});
