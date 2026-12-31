import 'dart:async';
import 'dart:convert';

import 'package:web_socket_channel/web_socket_channel.dart';

/// Authenticated WebSocket client using first-frame auth (zero `?token=` in URLs).
class RealtimeClient {
  RealtimeClient({required this.wsUrl});

  final String wsUrl;
  WebSocketChannel? _channel;
  StreamSubscription<dynamic>? _sub;
  final StreamController<Map<String, dynamic>> _events =
      StreamController<Map<String, dynamic>>.broadcast();

  Stream<Map<String, dynamic>> get events => _events.stream;

  void connect({required String accessToken, required String channelName}) {
    disconnect();
    final uri = Uri.parse(wsUrl);
    assert(!uri.queryParameters.containsKey('token'), 'Never place JWT tokens in WebSocket URLs');
    final ch = WebSocketChannel.connect(uri);
    _channel = ch;
    // First-frame authentication + channel subscription
    ch.sink.add(
      jsonEncode(<String, dynamic>{
        'type': 'auth',
        'token': accessToken,
        'channel': channelName,
      }),
    );
    _sub = ch.stream.listen(
      (dynamic raw) {
        if (raw is String) {
          final decoded = jsonDecode(raw);
          if (decoded is Map<String, dynamic>) {
            _events.add(decoded);
          }
        }
      },
      onError: (_) {},
      cancelOnError: false,
    );
  }

  void disconnect() {
    unawaited(_sub?.cancel());
    _sub = null;
    unawaited(_channel?.sink.close());
    _channel = null;
  }

  Future<void> dispose() async {
    disconnect();
    await _events.close();
  }
}
