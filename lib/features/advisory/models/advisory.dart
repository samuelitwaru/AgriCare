class Advisory {
  const Advisory({
    required this.id,
    required this.farmId,
    required this.advisoryType,
    required this.title,
    required this.message,
    required this.riskLevel,
    required this.source,
    required this.generatedAt,
    this.dataAsOf,
    this.validUntil,
    this.isActive = true,
  });

  factory Advisory.fromJson(Map<String, dynamic> json) => Advisory(
        id: json['id'] as int,
        farmId: json['farm'] as int,
        advisoryType: json['advisory_type'] as String,
        title: json['title'] as String,
        message: json['message'] as String,
        riskLevel: json['risk_level'] as String,
        source: json['source'] as String,
        generatedAt: DateTime.parse(json['generated_at'] as String),
        dataAsOf: _parseDate(json['data_as_of']),
        validUntil: _parseDate(json['valid_until']),
        isActive: json['is_active'] as bool? ?? true,
      );

  static DateTime? _parseDate(Object? value) => value == null ? null : DateTime.parse(value as String);

  final int id;
  final int farmId;
  final String advisoryType;
  final String title;
  final String message;
  final String riskLevel; // low | medium | high
  final String source; // rule_based | ml_model | gen_ai
  final DateTime generatedAt;

  /// Last date of the weather/satellite data this advisory was computed from.
  final DateTime? dataAsOf;

  /// End of the period the advisory applies to (counted from [dataAsOf]).
  final DateTime? validUntil;

  /// False once [validUntil] has passed (as decided by the server).
  final bool isActive;
}
