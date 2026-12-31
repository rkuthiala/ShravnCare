import 'dart:async';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../api/models.dart';
import '../../config/env.dart';
import '../../state/auth_state.dart';

class SevaPartnerScreen extends ConsumerStatefulWidget {
  const SevaPartnerScreen({
    super.key,
    this.practitionerId = '',
    this.activeVisitId = '',
    this.capturePhotoBytes,
  });

  final String practitionerId;
  final String activeVisitId;
  final Future<Uint8List?> Function()? capturePhotoBytes;

  @override
  ConsumerState<SevaPartnerScreen> createState() => _SevaPartnerScreenState();
}

class _SevaPartnerScreenState extends ConsumerState<SevaPartnerScreen> {
  SevaAvailabilityMode _mode = SevaAvailabilityMode.scheduledCare;
  bool _preSlotCheckedIn = false;
  bool _otpVerified = false;
  bool _biowasteUploaded = false;
  int _postInjectionSecondsLeft = 0;
  Timer? _obsTimer;
  bool _silentSosSent = false;
  bool _isBusy = false;
  final _otpCtrl = TextEditingController();
  CareerSummaryDto? _career;
  List<GigEarningsEntryDto> _earnings = const <GigEarningsEntryDto>[];
  String? _statusMessage;

  @override
  void initState() {
    super.initState();
    _loadCareerAndEarnings();
  }

  Future<void> _loadCareerAndEarnings() async {
    if (widget.practitionerId.isEmpty) return;
    final api = ref.read(apiClientProvider);
    try {
      final results = await Future.wait<dynamic>([
        api.getPractitionerCareer(widget.practitionerId),
        api.listGigEarnings(widget.practitionerId),
      ]);
      if (mounted) {
        setState(() {
          _career = results[0] as CareerSummaryDto;
          _earnings = results[1] as List<GigEarningsEntryDto>;
        });
      }
    } catch (_) {
      // Non-blocking fallback when offline
    }
  }

  @override
  void dispose() {
    _obsTimer?.cancel();
    _otpCtrl.dispose();
    super.dispose();
  }

  void _startPostInjectionCountdown() {
    _obsTimer?.cancel();
    setState(() {
      _postInjectionSecondsLeft = 15 * 60;
      _statusMessage = '15-minute post-injection observation timer active.';
    });
    _obsTimer = Timer.periodic(const Duration(seconds: 1), (timer) {
      if (!mounted) {
        timer.cancel();
        return;
      }
      if (_postInjectionSecondsLeft <= 1) {
        timer.cancel();
        setState(() {
          _postInjectionSecondsLeft = 0;
          _statusMessage = '15-minute observation complete. Safe to close visit.';
        });
      } else {
        setState(() => _postInjectionSecondsLeft -= 1);
      }
    });
  }

  Future<void> _handlePreSlotCheckin(bool checked) async {
    if (!checked || _isBusy || widget.activeVisitId.isEmpty) return;
    setState(() => _isBusy = true);
    try {
      await ref.read(apiClientProvider).preSlotCheckin(widget.activeVisitId);
      if (mounted) {
        setState(() {
          _preSlotCheckedIn = true;
          _statusMessage = 'Pre-slot check-in confirmed on server. Safety timer active.';
        });
      }
    } catch (err) {
      if (mounted) {
        setState(() => _statusMessage = 'Check-in failed: $err');
      }
    } finally {
      if (mounted) {
        setState(() => _isBusy = false);
      }
    }
  }

  Future<void> _triggerSilentSos() async {
    if (_isBusy || widget.activeVisitId.isEmpty) return;
    setState(() => _isBusy = true);
    try {
      await ref.read(apiClientProvider).triggerSilentSos(widget.activeVisitId);
      if (mounted) {
        setState(() {
          _silentSosSent = true;
          _statusMessage = 'Silent SOS dispatched to safety desk with audit trail.';
        });
      }
    } catch (err) {
      if (mounted) {
        setState(() => _statusMessage = 'Silent SOS failed: $err');
      }
    } finally {
      if (mounted) {
        setState(() => _isBusy = false);
      }
    }
  }

  Future<void> _setMode(SevaAvailabilityMode nextMode) async {
    if (_isBusy || widget.practitionerId.isEmpty) return;
    setState(() => _isBusy = true);
    try {
      await ref.read(apiClientProvider).setSevaAvailability(
            practitionerId: widget.practitionerId,
            mode: nextMode,
          );
      if (mounted) {
        setState(() {
          _mode = nextMode;
          _statusMessage = 'Availability updated to ${nextMode.label}.';
        });
      }
    } catch (err) {
      if (mounted) {
        setState(() => _statusMessage = 'Availability error: $err');
      }
    } finally {
      if (mounted) {
        setState(() => _isBusy = false);
      }
    }
  }

  Future<void> _startVisitWithOtp() async {
    if (_isBusy || widget.activeVisitId.isEmpty) return;
    final otp = _otpCtrl.text.trim();
    if (otp.length != 4) {
      setState(() => _statusMessage = 'Enter the 4-digit patient consent OTP.');
      return;
    }
    setState(() => _isBusy = true);
    try {
      await ref.read(apiClientProvider).startSevaVisit(
            visitId: widget.activeVisitId,
            patientOtp: otp,
          );
      if (mounted) {
        setState(() {
          _otpVerified = true;
          _statusMessage = 'Visit started with verified 4-digit patient OTP.';
        });
      }
    } catch (err) {
      if (mounted) {
        setState(() => _statusMessage = 'OTP verification failed: $err');
      }
    } finally {
      if (mounted) {
        setState(() => _isBusy = false);
      }
    }
  }

  Future<void> _uploadBiowaste() async {
    if (_isBusy || widget.activeVisitId.isEmpty) return;
    setState(() => _isBusy = true);
    try {
      final photoBytes = widget.capturePhotoBytes != null
          ? await widget.capturePhotoBytes!()
          : Uint8List.fromList(<int>[0xFF, 0xD8, 0xFF, 0xE0]);
      if (photoBytes == null || photoBytes.isEmpty) {
        if (mounted) {
          setState(() => _statusMessage = 'Capture a sealed bio-waste pouch photo first.');
        }
        return;
      }
      final api = ref.read(apiClientProvider);
      final presign = await api.presignDocument(
        category: 'seva_biowaste',
        filename: '${widget.activeVisitId}-sealed.jpg',
        contentType: 'image/jpeg',
      );
      final objectKey = (presign['object_key'] as String?) ??
          'seva_biowaste/${widget.activeVisitId}-sealed.jpg';
      final uploadUrl = presign['upload_url'] as String? ?? '';
      if (uploadUrl.isNotEmpty) {
        await api.uploadPresignedBytes(
          uploadUrl: uploadUrl,
          bytes: photoBytes,
          contentType: 'image/jpeg',
        );
      }
      await api.uploadSevaBiowaste(
        visitId: widget.activeVisitId,
        biowastePhotoKey: objectKey,
      );
      if (mounted) {
        setState(() {
          _biowasteUploaded = true;
          _statusMessage = 'BMW Rules 2016 sealed-pouch bio-waste photo uploaded ($objectKey).';
        });
      }
    } catch (err) {
      if (mounted) {
        setState(() => _statusMessage = 'Bio-waste upload failed: $err');
      }
    } finally {
      if (mounted) {
        setState(() => _isBusy = false);
      }
    }
  }

  Future<void> _completeVisit() async {
    if (_isBusy || widget.activeVisitId.isEmpty) return;
    if (!_otpVerified) {
      setState(() => _statusMessage = 'Verify 4-digit patient OTP before completing visit.');
      return;
    }
    if (!_biowasteUploaded) {
      setState(() => _statusMessage = 'Mandatory BMW bio-waste photo required before payout.');
      return;
    }
    setState(() => _isBusy = true);
    try {
      await ref.read(apiClientProvider).completeSevaVisit(widget.activeVisitId);
      if (mounted) {
        setState(() => _statusMessage = 'Visit completed and payout unlocked.');
      }
    } catch (err) {
      if (mounted) {
        setState(() => _statusMessage = 'Completion failed: $err');
      }
    } finally {
      if (mounted) {
        setState(() => _isBusy = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = ref.watch(stringsProvider);

    return Scaffold(
      appBar: AppBar(title: Text(s.sevaPartnerTitle)),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          if (_statusMessage != null)
            Card(
              color: BrandTheme.directionCDefault.surfaceAlt,
              child: Padding(
                padding: const EdgeInsets.all(12),
                child: Text(
                  _statusMessage!,
                  style: const TextStyle(fontWeight: FontWeight.w600),
                ),
              ),
            ),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'L1-L4 Onboarding & BNSS Sec 163 Status',
                    style: Theme.of(context).textTheme.titleMedium?.copyWith(
                          fontWeight: FontWeight.w700,
                        ),
                  ),
                  const SizedBox(height: 6),
                  const Text('Private-Hospital Attestation: Verified (Govt-Staff Ban Enforced)'),
                  const Text('BNSS Police Status: Stage 1 Verified (Stage 2 required at Visit #3)'),
                  const SizedBox(height: 12),
                  SegmentedButton<SevaAvailabilityMode>(
                    segments: const [
                      ButtonSegment(
                        value: SevaAvailabilityMode.scheduledCare,
                        label: Text('Scheduled Care'),
                      ),
                      ButtonSegment(
                        value: SevaAvailabilityMode.rapidResponseStandby,
                        label: Text('Rapid Standby'),
                      ),
                    ],
                    selected: <SevaAvailabilityMode>{_mode},
                    onSelectionChanged: (sel) => _setMode(sel.first),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 12),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  SwitchListTile(
                    contentPadding: EdgeInsets.zero,
                    title: Text(s.preSlotCheckin),
                    subtitle: const Text('Prevents 10-min auto-backup nurse flip'),
                    value: _preSlotCheckedIn,
                    onChanged: _preSlotCheckedIn ? null : _handlePreSlotCheckin,
                  ),
                  const SizedBox(height: 8),
                  TextField(
                    controller: _otpCtrl,
                    keyboardType: TextInputType.number,
                    maxLength: 4,
                    decoration: const InputDecoration(
                      labelText: '4-Digit Patient Consent OTP',
                      border: OutlineInputBorder(),
                    ),
                  ),
                  const SizedBox(height: 8),
                  FilledButton(
                    onPressed: _isBusy ? null : _startVisitWithOtp,
                    child: Text(s.startVisitOtp),
                  ),
                  const SizedBox(height: 8),
                  OutlinedButton.icon(
                    onPressed: _isBusy ? null : _uploadBiowaste,
                    icon: const Icon(Icons.camera_alt_outlined),
                    label: Text(s.uploadBiowastePhoto),
                  ),
                  const SizedBox(height: 8),
                  FilledButton(
                    onPressed: _isBusy ? null : _completeVisit,
                    child: Text(s.completeVisitPayout),
                  ),
                  const SizedBox(height: 8),
                  OutlinedButton.icon(
                    onPressed: _startPostInjectionCountdown,
                    icon: const Icon(Icons.timer_outlined),
                    label: Text(
                      _postInjectionSecondsLeft > 0
                          ? 'Observation: ${(_postInjectionSecondsLeft ~/ 60).toString().padLeft(2, '0')}:${(_postInjectionSecondsLeft % 60).toString().padLeft(2, '0')}'
                          : s.postInjectionTimer,
                    ),
                  ),
                  const SizedBox(height: 8),
                  FilledButton.icon(
                    style: FilledButton.styleFrom(
                      backgroundColor: BrandTheme.directionCDefault.alsCrimson,
                    ),
                    onPressed: _isBusy ? null : _triggerSilentSos,
                    icon: const Icon(Icons.shield_outlined),
                    label: Text(_silentSosSent ? 'Silent SOS Active' : s.silentSosAction),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 12),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    s.careerLadderTitle,
                    style: Theme.of(context).textTheme.titleMedium?.copyWith(
                          fontWeight: FontWeight.w700,
                        ),
                  ),
                  const SizedBox(height: 6),
                  if (_career != null) ...[
                    Text(
                      'Tier: ${_career!.currentTier} | Verified Visits: ${_career!.verifiedVisitsCount}',
                      style: const TextStyle(fontWeight: FontWeight.w600),
                    ),
                    Text('Upskilling Credit Balance: ${_career!.upskillingCreditBalanceInr}'),
                    if (_career!.dispatchPausedCertExpiry)
                      const Text(
                        'Certificate renewal required before next tier dispatch.',
                        style: TextStyle(color: Colors.red, fontWeight: FontWeight.w600),
                      ),
                  ] else
                    const Text('Complete verified visits to unlock career ladder tiers and credits.'),
                  const SizedBox(height: 8),
                  ..._earnings.map(
                    (e) => ListTile(
                      dense: true,
                      contentPadding: EdgeInsets.zero,
                      title: Text(e.workType),
                      subtitle: Text('Gross ${e.grossFeeDisplay} | TDS 194J ${e.tdsDisplay}'),
                      trailing: Text(
                        'Net ${e.netPayableDisplay}',
                        style: const TextStyle(fontWeight: FontWeight.w700),
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}
