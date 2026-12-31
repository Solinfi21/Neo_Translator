import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:offline_translator/config/languages.dart';
import 'package:offline_translator/main.dart' show PocketTranslatorApp;
import 'package:offline_translator/services/auth_service.dart';
import 'package:offline_translator/services/language_pack_manager.dart';

void main() {
  test('No languages preinstalled initially and only 1F+1M voice profiles exist', () {
    final tmpDir = Directory.systemTemp.createTempSync('ot_pack_test_');
    addTearDown(() => tmpDir.deleteSync(recursive: true));

    final mgr = LanguagePackManager(
      piperDir: '${tmpDir.path}/piper',
      enabledPacksPath: '${tmpDir.path}/enabled_packs.json',
    );
    expect(mgr.getInstalledLanguages(), isEmpty);
    expect(mgr.isInstalled('hi'), isFalse);
    expect(mgr.isInstalled('en'), isFalse);
    expect(languageCatalog.length, equals(14));
    expect(voiceProfiles.keys, unorderedEquals(['female_1', 'male_1']));
  });

  test('AuthService registration, first-login onboarding state, and logout flow', () {
    final tmpDir = Directory.systemTemp.createTempSync('ot_auth_test_');
    addTearDown(() => tmpDir.deleteSync(recursive: true));

    final auth = AuthService(
      accountsPath: '${tmpDir.path}/accounts.json',
      sessionPath: '${tmpDir.path}/session.json',
    );
    expect(auth.currentUser(), isNull);

    final registered = auth.register(
      name: 'Ravi Kumar',
      username: 'ravi123',
      password: 'secret',
    );
    expect(registered.needsLanguageSetup, isTrue);
    expect(auth.currentUser(), isNull);

    expect(
      () => auth.login(username: 'ravi123', password: 'wrong'),
      throwsStateError,
    );

    final loggedIn = auth.login(username: 'ravi123', password: 'secret');
    expect(loggedIn.needsLanguageSetup, isTrue);
    expect(auth.currentUser()?.id, equals(loggedIn.id));

    final withBase = auth.updateUserLanguages(loggedIn.id, baseLang: 'hi');
    expect(withBase.needsLanguageSetup, isTrue);
    final complete = auth.updateUserLanguages(loggedIn.id, targetLang: 'mr');
    expect(complete.needsLanguageSetup, isFalse);
    expect(complete.baseLang, equals('hi'));
    expect(complete.targetLang, equals('mr'));

    auth.logout();
    expect(auth.currentUser(), isNull);
  });

  testWidgets('Boot screen renders cleanly without crashing', (tester) async {
    await tester.pumpWidget(const PocketTranslatorApp());
    expect(find.byType(MaterialApp), findsOneWidget);
    expect(find.text('Translator'), findsOneWidget);
  });
}
