class User {
  const User({
    required this.id,
    required this.username,
    required this.email,
    required this.firstName,
    required this.lastName,
    required this.role,
    required this.phoneNumber,
    required this.preferredLanguage,
    required this.organization,
  });

  factory User.fromJson(Map<String, dynamic> json) => User(
        id: json['id'] as int,
        username: json['username'] as String,
        email: json['email'] as String? ?? '',
        firstName: json['first_name'] as String? ?? '',
        lastName: json['last_name'] as String? ?? '',
        role: json['role'] as String,
        phoneNumber: json['phone_number'] as String? ?? '',
        preferredLanguage: json['preferred_language'] as String? ?? 'en',
        organization: json['organization'] as String? ?? '',
      );

  final int id;

  /// Same as [email] for farmers who registered in the app.
  final String username;
  final String email;
  final String firstName;
  final String lastName;
  final String role;
  final String phoneNumber;
  final String preferredLanguage;
  final String organization;

  /// "First Last", falling back to the username for accounts without names.
  String get displayName {
    final full = '$firstName $lastName'.trim();
    return full.isEmpty ? username : full;
  }
}
