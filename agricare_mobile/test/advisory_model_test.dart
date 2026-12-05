import 'package:agricare_mobile/features/advisory/models/advisory.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('parses an advisory as returned by /api/v1/advisories/', () {
    final advisory = Advisory.fromJson({
      'id': 3,
      'farm': 6,
      'advisory_type': 'drought_risk',
      'title': 'Low rainfall in your area',
      'message': 'Only 2.1mm of rain fell in your district between 16 Sep 2026 and 30 Sep 2026.',
      'risk_level': 'high',
      'source': 'rule_based',
      'generated_at': '2026-12-05T15:10:19.293668+03:00',
      'data_as_of': '2026-09-30',
      'valid_until': '2026-10-07T23:59:59+03:00',
      'is_active': false,
    });

    expect(advisory.dataAsOf, DateTime(2026, 9, 30));
    expect(advisory.validUntil!.toUtc(), DateTime.utc(2026, 10, 7, 20, 59, 59));
    expect(advisory.isActive, isFalse);
  });

  test('older payloads without the new date fields still parse', () {
    final advisory = Advisory.fromJson({
      'id': 1,
      'farm': 1,
      'advisory_type': 'x',
      'title': 't',
      'message': 'm',
      'risk_level': 'low',
      'source': 'rule_based',
      'generated_at': '2026-12-05T15:10:19+03:00',
    });
    expect(advisory.dataAsOf, isNull);
    expect(advisory.isActive, isTrue);
  });
}
