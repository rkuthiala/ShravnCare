import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../api/models.dart';
import '../../config/env.dart';
import '../../state/auth_state.dart';

class ShravanFamilyScreen extends ConsumerStatefulWidget {
  const ShravanFamilyScreen({
    super.key,
    this.activeVisitId = '',
    this.householdId = '',
    this.pickupLat,
    this.pickupLng,
  });

  final String activeVisitId;
  final String householdId;
  final double? pickupLat;
  final double? pickupLng;

  @override
  ConsumerState<ShravanFamilyScreen> createState() => _ShravanFamilyScreenState();
}

class _ShravanFamilyScreenState extends ConsumerState<ShravanFamilyScreen> {
  bool _whatsappOptIn = true;
  bool _isCouple = false;
  bool _isBusy = false;
  String _resolvedHouseholdId = '';
  List<ShravanPlanDto> _plans = const <ShravanPlanDto>[];
  List<SevaServiceItemDto> _catalog = const <SevaServiceItemDto>[];
  List<SevaSubscriptionDto> _subscriptions = const <SevaSubscriptionDto>[];
  EmergencyEscalationDto? _activeEscalation;
  String? _statusMessage;

  @override
  void initState() {
    super.initState();
    _resolvedHouseholdId = widget.householdId;
    _loadData();
  }

  Future<void> _loadData() async {
    final api = ref.read(apiClientProvider);
    try {
      final results = await Future.wait<dynamic>([
        api.getSevaPlans(),
        api.getSevaCatalog(),
        api.listSevaSubscriptions(),
      ]);
      if (mounted) {
        final subs = results[2] as List<SevaSubscriptionDto>;
        setState(() {
          _plans = results[0] as List<ShravanPlanDto>;
          _catalog = results[1] as List<SevaServiceItemDto>;
          _subscriptions = subs;
          if (_resolvedHouseholdId.isEmpty && subs.isNotEmpty) {
            _resolvedHouseholdId = subs.first.householdId;
          }
        });
      }
    } catch (_) {
      // Offline fallback keeps escalation UI usable.
    }
  }

  Future<void> _toggleWhatsapp(bool enabled) async {
    setState(() => _whatsappOptIn = enabled);
    if (!enabled) {
      try {
        await ref.read(apiClientProvider).revokeConsent(purpose: 'whatsapp_reports');
        if (mounted) {
          setState(() => _statusMessage = 'WhatsApp vitals report consent revoked.');
        }
      } catch (err) {
        if (mounted) {
          setState(() => _statusMessage = 'Consent update error: $err');
        }
      }
    }
  }

  Future<void> _subscribe(String tier) async {
    if (_isBusy) return;
    if (_resolvedHouseholdId.isEmpty) {
      setState(() => _statusMessage = 'Complete your family home profile before subscribing.');
      return;
    }
    setState(() => _isBusy = true);
    try {
      final res = await ref.read(apiClientProvider).createSevaSubscription(
            householdId: _resolvedHouseholdId,
            tier: tier,
            isCouple: _isCouple,
          );
      if (mounted) {
        setState(() {
          _subscriptions = <SevaSubscriptionDto>[res, ..._subscriptions];
          _statusMessage =
              'Subscribed to ${res.tier.toUpperCase()} (${res.billedAmountDisplay})';
        });
      }
    } catch (err) {
      if (mounted) {
        setState(() => _statusMessage = 'Subscription error: $err');
      }
    } finally {
      if (mounted) {
        setState(() => _isBusy = false);
      }
    }
  }

  Future<void> _updateSubscriptionStatus(String subId, String nextStatus) async {
    if (_isBusy) return;
    setState(() => _isBusy = true);
    try {
      await ref.read(apiClientProvider).updateSevaSubscriptionStatus(
            subscriptionId: subId,
            status: nextStatus,
            reason: 'Updated from Shravan Family app',
          );
      if (mounted) {
        setState(() {
          _subscriptions = _subscriptions
              .map((s) => s.id == subId
                  ? SevaSubscriptionDto(
                      id: s.id,
                      tier: s.tier,
                      billingCycle: s.billingCycle,
                      billedAmountPaise: s.billedAmountPaise,
                      billedAmountDisplay: s.billedAmountDisplay,
                      status: nextStatus,
                      householdId: s.householdId,
                    )
                  : s)
              .toList(growable: false);
          _statusMessage = 'Care plan updated to $nextStatus.';
        });
      }
    } catch (err) {
      if (mounted) {
        setState(() => _statusMessage = 'Plan update error: $err');
      }
    } finally {
      if (mounted) {
        setState(() => _isBusy = false);
      }
    }
  }

  Future<void> _openEmergencyConfirmationSheet() async {
    final confirmed = await showModalBottomSheet<bool>(
      context: context,
      builder: (ctx) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(20),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(
                'Confirm Emergency Partner Dispatch',
                style: Theme.of(ctx).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700),
              ),
              const SizedBox(height: 8),
              const Text(
                'For immediate life-threatening emergencies, always dial 108 or 112 first. Confirming dispatches our certified rapid-response medical transport partner with clinical handover.',
              ),
              const SizedBox(height: 16),
              FilledButton(
                style: FilledButton.styleFrom(
                  backgroundColor: BrandTheme.directionCDefault.alsCrimson,
                ),
                onPressed: () => Navigator.of(ctx).pop(true),
                child: const Text('Confirm Partner Dispatch'),
              ),
              const SizedBox(height: 8),
              OutlinedButton(
                onPressed: () => Navigator.of(ctx).pop(false),
                child: const Text('Cancel'),
              ),
            ],
          ),
        ),
      ),
    );
    if (confirmed == true) {
      await _triggerEmergencyEscalation();
    }
  }

  Future<void> _triggerEmergencyEscalation() async {
    if (_isBusy) return;
    setState(() => _isBusy = true);
    try {
      final res = await ref.read(apiClientProvider).triggerEmergencyEscalation(
            visitId: widget.activeVisitId.isEmpty ? null : widget.activeVisitId,
            householdId: _resolvedHouseholdId.isEmpty ? null : _resolvedHouseholdId,
            patientName: 'Registered Senior Member',
            pickupAddress: 'Registered Family Home Address',
            pickupLat: widget.pickupLat ?? 0.0,
            pickupLng: widget.pickupLng ?? 0.0,
            destinationHospital: 'Nearest Tertiary Emergency Hospital',
            clinicalSummary: 'Urgent clinical escalation requested from family app',
          );
      if (mounted) {
        setState(() {
          _activeEscalation = res;
          _statusMessage =
              'Partner ${res.assignedVendorCode ?? "108/112"} dispatched! Ref ${res.id} (ETA: ${res.reportedEtaMinutes ?? "--"} min)';
        });
      }
    } catch (err) {
      if (mounted) {
        setState(() => _statusMessage = 'Escalation error: $err');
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
      appBar: AppBar(title: Text(s.shravnCareTitle)),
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
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(
                    s.fixedNurseLabel,
                    style: Theme.of(context).textTheme.titleMedium?.copyWith(
                          fontWeight: FontWeight.w700,
                        ),
                  ),
                  const SizedBox(height: 6),
                  const Text(
                    'Fixed Primary & Backup nurse assigned per household (10-min auto-flip SLA).',
                  ),
                  SwitchListTile(
                    contentPadding: EdgeInsets.zero,
                    title: Text(s.whatsappVitalsToggle),
                    value: _whatsappOptIn,
                    onChanged: _toggleWhatsapp,
                  ),
                  const SizedBox(height: 8),
                  FilledButton.icon(
                    style: FilledButton.styleFrom(
                      backgroundColor: BrandTheme.directionCDefault.alsCrimson,
                    ),
                    onPressed: _isBusy ? null : _openEmergencyConfirmationSheet,
                    icon: const Icon(Icons.emergency),
                    label: Text(s.escalateEmergencyButton),
                  ),
                  if (_activeEscalation != null) ...[
                    const SizedBox(height: 10),
                    Text(
                      'Partner ETA: ${_activeEscalation!.reportedEtaMinutes ?? "--"} min | Tracking: ${_activeEscalation!.liveTrackingUrl ?? "Assigned"}',
                      style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
                    ),
                  ],
                ],
              ),
            ),
          ),
          if (_subscriptions.isNotEmpty) ...[
            const SizedBox(height: 12),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'Active Family Subscription',
                      style: Theme.of(context).textTheme.titleMedium?.copyWith(
                            fontWeight: FontWeight.w700,
                          ),
                    ),
                    const SizedBox(height: 8),
                    ..._subscriptions.map(
                      (sub) => Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            '${sub.tier.toUpperCase()} (${sub.billedAmountDisplay}) · Status: ${sub.status}',
                            style: const TextStyle(fontWeight: FontWeight.w600),
                          ),
                          const SizedBox(height: 6),
                          Wrap(
                            spacing: 8,
                            children: [
                              if (sub.status == 'active')
                                OutlinedButton(
                                  onPressed: _isBusy
                                      ? null
                                      : () => _updateSubscriptionStatus(sub.id, 'paused'),
                                  child: Text(s.pausePlan),
                                ),
                              if (sub.status == 'paused')
                                FilledButton(
                                  onPressed: _isBusy
                                      ? null
                                      : () => _updateSubscriptionStatus(sub.id, 'active'),
                                  child: Text(s.resumePlan),
                                ),
                              if (sub.status != 'cancelled')
                                OutlinedButton(
                                  onPressed: _isBusy
                                      ? null
                                      : () => _updateSubscriptionStatus(sub.id, 'cancelled'),
                                  child: Text(s.cancelPlan),
                                ),
                            ],
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ],
          const SizedBox(height: 12),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(
                    s.shravanPlansHeading,
                    style: Theme.of(context).textTheme.titleMedium?.copyWith(
                          fontWeight: FontWeight.w700,
                        ),
                  ),
                  SwitchListTile(
                    contentPadding: EdgeInsets.zero,
                    title: const Text('Couple coverage (both parents)'),
                    value: _isCouple,
                    onChanged: (v) => setState(() => _isCouple = v),
                  ),
                  if (_plans.isEmpty)
                    const Text('Loading live ShravnCare plans from server...')
                  else
                    ..._plans.map(
                      (p) => ListTile(
                        contentPadding: EdgeInsets.zero,
                        title: Text(
                          '${s.isHindi ? p.nameHi : p.nameEn} (${_isCouple ? p.coupleMonthlyDisplay : p.singleMonthlyDisplay}/mo)',
                        ),
                        subtitle: Text(
                          '${p.monthlyVisits} nurse visits/mo · ${p.monthlyLabCredits} lab credits',
                        ),
                        trailing: OutlinedButton(
                          onPressed: _isBusy ? null : () => _subscribe(p.tier),
                          child: const Text('Subscribe'),
                        ),
                      ),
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
                    '6-Pillar Clinical Home Services (${_catalog.isEmpty ? 6 : _catalog.length})',
                    style: Theme.of(context).textTheme.titleMedium?.copyWith(
                          fontWeight: FontWeight.w700,
                        ),
                  ),
                  const SizedBox(height: 8),
                  if (_catalog.isEmpty)
                    const Text(
                      'Skilled nursing, elder & neuro-geriatric care, post-op physiotherapy, and NABL diagnostics.',
                    )
                  else
                    ..._catalog.map(
                      (item) => ListTile(
                        dense: true,
                        contentPadding: EdgeInsets.zero,
                        title: Text(s.isHindi ? item.nameHi : item.nameEn),
                        subtitle: Text('Skill: ${item.minSkillLevel}'),
                        trailing: Text(item.singlePriceDisplay),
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
