import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../config/env.dart';
import '../../i18n/strings.dart';
import '../../state/auth_state.dart';

class LoginScreen extends ConsumerStatefulWidget {
  const LoginScreen({super.key});

  @override
  ConsumerState<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends ConsumerState<LoginScreen> {
  final _phoneCtrl = TextEditingController(text: '+91');
  final _otpCtrl = TextEditingController();
  bool _otpSent = false;
  bool _dpdpConsent = false;

  @override
  void dispose() {
    _phoneCtrl.dispose();
    _otpCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final s = ref.watch(stringsProvider);
    final auth = ref.watch(authStateProvider);
    final notifier = ref.read(authStateProvider.notifier);

    return Scaffold(
      appBar: AppBar(
        title: Text(s.appTitle),
        actions: [
          TextButton(
            onPressed: () {
              final next =
                  ref.read(localeProvider) == AppLocale.en ? AppLocale.hi : AppLocale.en;
              ref.read(localeProvider.notifier).state = next;
            },
            child: Text(s.isHindi ? 'EN' : 'हिन्दी'),
          ),
        ],
      ),
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(20),
          child: Card(
            child: Padding(
              padding: const EdgeInsets.all(20),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(
                    s.signInTitle,
                    style: Theme.of(context).textTheme.titleLarge?.copyWith(
                          fontWeight: FontWeight.w600,
                        ),
                  ),
                  const SizedBox(height: 16),
                  TextField(
                    key: const Key('login_phone_field'),
                    controller: _phoneCtrl,
                    keyboardType: TextInputType.phone,
                    decoration: InputDecoration(
                      labelText: s.phoneLabel,
                      border: const OutlineInputBorder(),
                    ),
                  ),
                  if (_otpSent) ...[
                    const SizedBox(height: 12),
                    TextField(
                      key: const Key('login_otp_field'),
                      controller: _otpCtrl,
                      keyboardType: TextInputType.number,
                      maxLength: 6,
                      decoration: InputDecoration(
                        labelText: s.otpLabel,
                        border: const OutlineInputBorder(),
                      ),
                    ),
                  ],
                  const SizedBox(height: 12),
                  CheckboxListTile(
                    key: const Key('login_dpdp_checkbox'),
                    value: _dpdpConsent,
                    contentPadding: EdgeInsets.zero,
                    controlAffinity: ListTileControlAffinity.leading,
                    onChanged: (v) => setState(() => _dpdpConsent = v ?? false),
                    title: Text(
                      s.dpdpConsent,
                      style: Theme.of(context).textTheme.bodySmall,
                    ),
                  ),
                  if (auth.errorMessage != null) ...[
                    const SizedBox(height: 8),
                    Container(
                      key: const Key('login_error_banner'),
                      padding: const EdgeInsets.all(10),
                      decoration: BoxDecoration(
                        color: BrandTheme.directionCDefault.alsCrimson.withValues(alpha: 0.08),
                        borderRadius: BorderRadius.circular(6),
                        border: Border.all(color: BrandTheme.directionCDefault.alsCrimson),
                      ),
                      child: Text(
                        auth.errorMessage!,
                        style: TextStyle(color: BrandTheme.directionCDefault.alsCrimson),
                      ),
                    ),
                  ],
                  const SizedBox(height: 16),
                  FilledButton(
                    key: const Key('login_otp_submit_btn'),
                    onPressed: auth.isLoading
                        ? null
                        : () async {
                            if (!_otpSent) {
                              final ok = await notifier.sendOtp(_phoneCtrl.text.trim());
                              if (ok && mounted) {
                                setState(() => _otpSent = true);
                              }
                            } else {
                              await notifier.verifyOtp(
                                phoneE164: _phoneCtrl.text.trim(),
                                otp: _otpCtrl.text.trim(),
                                dpdpConsentAccepted: _dpdpConsent,
                              );
                            }
                          },
                    child: Text(_otpSent ? s.verifySignIn : s.sendOtp),
                  ),
                  const SizedBox(height: 16),
                  Row(
                    children: [
                      const Expanded(child: Divider()),
                      Padding(
                        padding: const EdgeInsets.symmetric(horizontal: 12),
                        child: Text(s.orDivider),
                      ),
                      const Expanded(child: Divider()),
                    ],
                  ),
                  const SizedBox(height: 16),
                  OutlinedButton.icon(
                    key: const Key('login_google_btn'),
                    onPressed: auth.isLoading
                        ? null
                        : () => notifier.signInWithGoogle(dpdpConsentAccepted: _dpdpConsent),
                    icon: const Icon(Icons.login),
                    label: Text(s.continueWithGoogle),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
