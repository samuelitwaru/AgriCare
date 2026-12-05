import 'package:dio/dio.dart';

/// Turns an error from the API into a message a user can read.
///
/// DRF validation errors come back as `{"field": ["msg", ...]}` or
/// `{"non_field_errors": ["msg"]}` (or `{"detail": "msg"}`); this pulls the
/// messages out instead of showing the raw DioException text.
String describeApiError(Object error, {String fallback = 'Something went wrong. Please try again.'}) {
  if (error is! DioException) return fallback;

  final response = error.response;
  if (response == null) {
    return 'Could not reach the server. Check your connection and try again.';
  }

  final data = response.data;
  final messages = <String>[];
  if (data is Map) {
    for (final value in data.values) {
      if (value is List) {
        messages.addAll(value.map((e) => e.toString()));
      } else if (value is String) {
        messages.add(value);
      }
    }
  } else if (data is String && data.isNotEmpty && data.length < 200) {
    messages.add(data);
  }

  return messages.isEmpty ? fallback : messages.join('\n');
}
