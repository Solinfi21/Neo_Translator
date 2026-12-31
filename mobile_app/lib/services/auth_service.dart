import 'dart:convert';
import 'dart:io';
import 'dart:math';

import 'package:crypto/crypto.dart';

class UserAccount {
  const UserAccount({
    required this.id,
    required this.name,
    required this.username,
    required this.salt,
    required this.passwordHash,
    this.baseLang,
    this.targetLang,
  });

  final String id;
  final String name;
  final String username;
  final String salt;
  final String passwordHash;
  final String? baseLang;
  final String? targetLang;

  bool get needsLanguageSetup =>
      baseLang == null ||
      baseLang!.isEmpty ||
      targetLang == null ||
      targetLang!.isEmpty;

  UserAccount copyWith({
    String? baseLang,
    String? targetLang,
    bool clearLanguages = false,
  }) {
    return UserAccount(
      id: id,
      name: name,
      username: username,
      salt: salt,
      passwordHash: passwordHash,
      baseLang: clearLanguages ? null : (baseLang ?? this.baseLang),
      targetLang: clearLanguages ? null : (targetLang ?? this.targetLang),
    );
  }

  Map<String, dynamic> toJson() => {
        'id': id,
        'name': name,
        'username': username,
        'salt': salt,
        'passwordHash': passwordHash,
        'baseLang': baseLang,
        'targetLang': targetLang,
      };

  factory UserAccount.fromJson(Map<String, dynamic> json) {
    return UserAccount(
      id: json['id']?.toString() ?? '',
      name: json['name']?.toString() ?? '',
      username: json['username']?.toString() ?? '',
      salt: json['salt']?.toString() ?? '',
      passwordHash: json['passwordHash']?.toString() ?? '',
      baseLang: json['baseLang'] as String?,
      targetLang: json['targetLang'] as String?,
    );
  }
}

/// Offline account store keeping registered users, salted password hashes,
/// active login session, and each user's chosen Base & Target languages.
class AuthService {
  AuthService({
    required this.accountsPath,
    required this.sessionPath,
  });

  final String accountsPath;
  final String sessionPath;

  static String _randomHex(int bytes) {
    final rng = Random.secure();
    final list = List<int>.generate(bytes, (_) => rng.nextInt(256));
    return list.map((b) => b.toRadixString(16).padLeft(2, '0')).join();
  }

  static String _hashPassword(String salt, String password) {
    final bytes = utf8.encode('$salt:$password');
    return sha256.convert(bytes).toString();
  }

  static String _normalizeUsername(String raw) => raw.trim().toLowerCase();

  List<UserAccount> _readAccounts() {
    final f = File(accountsPath);
    if (!f.existsSync()) return [];
    try {
      final list = jsonDecode(f.readAsStringSync()) as List<dynamic>;
      return list
          .whereType<Map<String, dynamic>>()
          .map(UserAccount.fromJson)
          .toList();
    } catch (_) {
      return [];
    }
  }

  void _writeAccounts(List<UserAccount> accounts) {
    final f = File(accountsPath);
    f.parent.createSync(recursive: true);
    final tmp = File('$accountsPath.tmp');
    tmp.writeAsStringSync(
      jsonEncode(accounts.map((a) => a.toJson()).toList()),
      flush: true,
    );
    tmp.renameSync(accountsPath);
  }

  String? _readSessionUserId() {
    final f = File(sessionPath);
    if (!f.existsSync()) return null;
    try {
      final map = jsonDecode(f.readAsStringSync()) as Map<String, dynamic>;
      final id = map['userId'] as String?;
      return (id == null || id.isEmpty) ? null : id;
    } catch (_) {
      return null;
    }
  }

  void _writeSessionUserId(String? userId) {
    final f = File(sessionPath);
    f.parent.createSync(recursive: true);
    final tmp = File('$sessionPath.tmp');
    tmp.writeAsStringSync(
      jsonEncode({'userId': userId}),
      flush: true,
    );
    tmp.renameSync(sessionPath);
  }

  bool get hasAnyAccount => _readAccounts().isNotEmpty;

  UserAccount? currentUser() {
    final uid = _readSessionUserId();
    if (uid == null) return null;
    for (final acc in _readAccounts()) {
      if (acc.id == uid) return acc;
    }
    return null;
  }

  UserAccount register({
    required String name,
    required String username,
    required String password,
  }) {
    final cleanName = name.trim();
    final cleanUser = _normalizeUsername(username);
    if (cleanName.length < 2) {
      throw ArgumentError('कृपया कम से कम 2 अक्षरों का नाम लिखें।');
    }
    if (cleanUser.length < 3) {
      throw ArgumentError('कृपया कम से कम 3 अक्षरों का यूज़रनेम / मोबाइल / ईमेल लिखें।');
    }
    if (password.length < 4) {
      throw ArgumentError('पासवर्ड कम से कम 4 अक्षरों का होना चाहिए।');
    }

    final accounts = _readAccounts();
    if (accounts.any((a) => a.username == cleanUser)) {
      throw StateError('यह यूज़रनेम पहले से रजिस्टर्ड है। कृपया लॉगिन करें।');
    }

    final salt = _randomHex(16);
    final acc = UserAccount(
      id: _randomHex(12),
      name: cleanName,
      username: cleanUser,
      salt: salt,
      passwordHash: _hashPassword(salt, password),
    );
    accounts.add(acc);
    _writeAccounts(accounts);
    return acc;
  }

  UserAccount login({
    required String username,
    required String password,
  }) {
    final cleanUser = _normalizeUsername(username);
    final accounts = _readAccounts();
    for (final acc in accounts) {
      if (acc.username == cleanUser) {
        final expected = _hashPassword(acc.salt, password);
        if (acc.passwordHash == expected) {
          _writeSessionUserId(acc.id);
          return acc;
        }
        throw StateError('पासवर्ड गलत है। कृपया पुनः प्रयास करें।');
      }
    }
    throw StateError('यह यूज़रनेम रजिस्टर्ड नहीं है। कृपया पहले Registration करें।');
  }

  UserAccount updateUserLanguages(
    String userId, {
    String? baseLang,
    String? targetLang,
    bool clearLanguages = false,
  }) {
    final accounts = _readAccounts();
    UserAccount? updated;
    for (var i = 0; i < accounts.length; i++) {
      if (accounts[i].id == userId) {
        updated = accounts[i].copyWith(
          baseLang: baseLang,
          targetLang: targetLang,
          clearLanguages: clearLanguages,
        );
        accounts[i] = updated;
        break;
      }
    }
    if (updated == null) {
      throw StateError('Account not found');
    }
    _writeAccounts(accounts);
    return updated;
  }

  void logout() {
    _writeSessionUserId(null);
  }
}
