import 'dart:async';
import 'dart:typed_data';

import 'package:flutter/material.dart';

import 'config/languages.dart';
import 'services/asset_installer.dart';
import 'services/auth_service.dart';
import 'services/language_pack_manager.dart';
import 'services/nllb_translator.dart';
import 'services/speech_service.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const PocketTranslatorApp());
}

class PocketTranslatorApp extends StatelessWidget {
  const PocketTranslatorApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Translator',
      debugShowCheckedModeBanner: false,
      theme: ThemeData.dark().copyWith(
        scaffoldBackgroundColor: const Color(0xFF0A101E),
        colorScheme: const ColorScheme.dark(
          primary: Color(0xFF38BDF8),
          secondary: Color(0xFFF97316),
          surface: Color(0xFF131C31),
        ),
      ),
      home: const PocketRootPage(),
    );
  }
}

enum _AppStage {
  booting,
  auth,
  setupWizard,
  loadingEngines,
  home,
  error,
}

class ConversationTurn {
  const ConversationTurn({
    required this.sourceText,
    required this.translatedText,
    required this.srcCode,
    required this.tgtCode,
    required this.elapsedMs,
    required this.backend,
  });

  final String sourceText;
  final String translatedText;
  final String srcCode;
  final String tgtCode;
  final int elapsedMs;
  final String backend;
}

class PocketRootPage extends StatefulWidget {
  const PocketRootPage({super.key});

  @override
  State<PocketRootPage> createState() => _PocketRootPageState();
}

class _PocketRootPageState extends State<PocketRootPage> {
  static const String _whisperPrefix = 'small';

  _AppStage _stage = _AppStage.booting;
  String? _bootError;
  String _statusLabel = 'ऐप तैयार हो रहा है...';
  double _progress = 0.0;

  late ModelPaths _paths;
  late AuthService _auth;
  late LanguagePackManager _packManager;
  NllbTranslator? _translator;
  SpeechService? _speech;
  UserAccount? _currentUser;

  String _langA = '';
  String _langB = '';
  double _speed = 1.0;
  bool _muted = false;
  int _activeTab = 0; // 0 = अनुवाद (Talk), 1 = वाक्य (Phrases)
  bool _busy = false;
  String _homeStatus = 'बोलने के लिए बटन दबाएँ या Listen ऑन करें';

  final Map<String, String> _voiceByLang = {};
  final Map<String, String> _phraseCache = {};
  final Set<String> _translatingPhrases = {};
  final List<ConversationTurn> _turns = [];
  final TextEditingController _textController = TextEditingController();

  @override
  void initState() {
    super.initState();
    _boot();
  }

  @override
  void dispose() {
    _textController.dispose();
    _speech?.dispose();
    _translator?.dispose();
    super.dispose();
  }

  Future<void> _boot() async {
    try {
      final paths = await AssetInstaller.prepareBaseDirs(
        (label, progress, {downloadedBytes = 0, totalBytes = 0}) {
          if (!mounted) return;
          setState(() {
            _statusLabel = label;
            _progress = progress;
          });
        },
      );
      _paths = paths;
      _auth = AuthService(
        accountsPath: paths.accountsPath,
        sessionPath: paths.sessionPath,
      );
      _packManager = LanguagePackManager(
        piperDir: paths.piperDir,
        enabledPacksPath: paths.enabledPacksPath,
      );

      final user = _auth.currentUser();
      if (!mounted) return;
      if (user == null) {
        setState(() => _stage = _AppStage.auth);
        return;
      }
      await _routeSignedInUser(user);
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _bootError = e.toString();
        _stage = _AppStage.error;
      });
    }
  }

  Future<void> _routeSignedInUser(UserAccount user) async {
    _currentUser = user;
    if (_needsSetupFor(user)) {
      setState(() => _stage = _AppStage.setupWizard);
      return;
    }
    await _startEnginesAndEnterHome(user);
  }

  bool _needsSetupFor(UserAccount user) {
    if (!AssetInstaller.isSharedEngineReady(_paths)) return true;
    if (user.baseLang == null || !_packManager.isInstalled(user.baseLang!)) {
      return true;
    }
    if (user.targetLang == null || !_packManager.isInstalled(user.targetLang!)) {
      return true;
    }
    if (user.baseLang == user.targetLang) return true;
    return false;
  }

  Future<void> _startEnginesAndEnterHome(UserAccount user) async {
    setState(() {
      _stage = _AppStage.loadingEngines;
      _statusLabel = 'ऑफ़लाइन अनुवाद और आवाज़ इंजन लोड हो रहा है...';
      _progress = 0.9;
    });

    try {
      final prefs = await AssetInstaller.loadPrefs(_paths.prefsPath);

      _translator ??= NllbTranslator(
        nllbDir: _paths.nllbDir,
        phrasebookPath: _paths.phrasebookPath,
      );
      _speech ??= SpeechService(
        paths: _paths,
        whisperPrefix: _whisperPrefix,
      );

      await Future.wait([_translator!.init(), _speech!.init()]);
      if (!mounted) return;

      final installed = _packManager.getInstalledLanguages();
      final installedCodes = installed.map((e) => e.code).toSet();

      var chosenA = user.baseLang ?? '';
      var chosenB = user.targetLang ?? '';
      final savedA = prefs['langA'] as String?;
      final savedB = prefs['langB'] as String?;
      if (savedA != null && installedCodes.contains(savedA)) {
        chosenA = savedA;
      }
      if (savedB != null && installedCodes.contains(savedB) && savedB != chosenA) {
        chosenB = savedB;
      }
      if (!installedCodes.contains(chosenA) && installed.isNotEmpty) {
        chosenA = installed.first.code;
      }
      if ((!installedCodes.contains(chosenB) || chosenB == chosenA) &&
          installed.length >= 2) {
        chosenB = installed.firstWhere((m) => m.code != chosenA).code;
      }

      final savedSpeed = (prefs['speed'] as num?)?.toDouble();
      final savedMuted = prefs['muted'] as bool?;
      final savedVoices = prefs['voices'] as Map<String, dynamic>?;

      setState(() {
        _langA = chosenA;
        _langB = chosenB;
        if (savedSpeed != null && speedOptions.contains(savedSpeed)) {
          _speed = savedSpeed;
        }
        if (savedMuted != null) _muted = savedMuted;
        if (savedVoices != null) {
          for (final e in savedVoices.entries) {
            if (e.value is String && voiceProfiles.containsKey(e.value)) {
              _voiceByLang[e.key] = e.value as String;
            }
          }
        }
        _stage = _AppStage.home;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _bootError = e.toString();
        _stage = _AppStage.error;
      });
    }
  }

  void _savePrefs() {
    AssetInstaller.savePrefs(_paths.prefsPath, {
      'langA': _langA,
      'langB': _langB,
      'speed': _speed,
      'muted': _muted,
      'voices': _voiceByLang,
    });
  }

  String _voiceFor(String langCode) => _voiceByLang[langCode] ?? 'female_1';

  Future<void> _logout() async {
    await _speech?.stopListenMode();
    await _speech?.stopSpeaking();
    _auth.logout();
    if (!mounted) return;
    setState(() {
      _currentUser = null;
      _turns.clear();
      _stage = _AppStage.auth;
    });
  }

  Future<void> _translateAndSpeak(
    String text, {
    required String srcCode,
    required String tgtCode,
  }) async {
    final clean = text.trim();
    if (clean.isEmpty || _translator == null || _speech == null) return;

    setState(() {
      _busy = true;
      _homeStatus = 'अनुवाद हो रहा है...';
    });

    try {
      final res = await _translator!.translate(
        clean,
        srcCode: srcCode,
        tgtCode: tgtCode,
      );
      if (!mounted) return;
      setState(() {
        _turns.insert(
          0,
          ConversationTurn(
            sourceText: clean,
            translatedText: res.translatedText,
            srcCode: srcCode,
            tgtCode: tgtCode,
            elapsedMs: res.elapsedMs,
            backend: res.backend,
          ),
        );
        _homeStatus = res.translatedText.isNotEmpty
            ? 'बोलकर सुना रहा है (${res.elapsedMs} ms)...'
            : 'अनुवाद तैयार';
      });

      await _speech!.speak(
        res.translatedText,
        langCode: tgtCode,
        profileId: _voiceFor(tgtCode),
        userSpeed: _speed,
        muted: _muted,
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('त्रुटि: $e')),
      );
    } finally {
      if (mounted) {
        setState(() {
          _busy = false;
          _homeStatus = _speech!.isListening
              ? 'सुन रहा है... (${languageCatalog[_langA]!.hindiName} ⇄ ${languageCatalog[_langB]!.hindiName})'
              : 'बोलने के लिए बटन दबाएँ या Listen ऑन करें';
        });
      }
    }
  }

  Future<void> _onHoldStart() async {
    if (_busy || _speech == null) return;
    try {
      await _speech!.stopSpeaking();
      await _speech!.startHoldRecording();
      if (mounted) {
        setState(() {
          _homeStatus =
              'सुन रहा है... (${languageCatalog[_langA]!.nativeName} बोलें)';
        });
      }
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('माइक त्रुटि: $e')),
      );
    }
  }

  Future<void> _onHoldStop() async {
    final speech = _speech;
    if (speech == null || !speech.isHoldRecording) return;
    setState(() {
      _busy = true;
      _homeStatus = 'आवाज़ पहचानी जा रही है...';
    });
    try {
      final stt = await speech.stopHoldRecording(expectedLang: _langA);
      if (stt.text.trim().isEmpty) {
        if (mounted) {
          setState(() {
            _busy = false;
            _homeStatus = 'कोई स्पष्ट आवाज़ नहीं सुनाई दी';
          });
        }
        return;
      }
      await _translateAndSpeak(stt.text, srcCode: _langA, tgtCode: _langB);
    } catch (_) {
      if (mounted) {
        setState(() {
          _busy = false;
          _homeStatus = 'माइक त्रुटि';
        });
      }
    }
  }

  Future<void> _toggleListenMode() async {
    final speech = _speech;
    if (speech == null) return;
    if (speech.isListening) {
      await speech.stopListenMode();
      if (mounted) {
        setState(() => _homeStatus = 'Listen बंद किया गया');
      }
      return;
    }

    try {
      await speech.stopSpeaking();
      await speech.startListenMode(
        onSpeechSegment: (Float32List samples) async {
          if (!mounted) return;
          setState(() {
            _busy = true;
            _homeStatus = 'भाषा और आवाज़ पहचान रहे हैं...';
          });
          try {
            final stt = speech.transcribeAutoBetween(
              samples,
              langA: _langA,
              langB: _langB,
            );
            if (stt.text.trim().isEmpty) {
              if (mounted) {
                setState(() {
                  _busy = false;
                  _homeStatus =
                      'सुन रहा है... (${languageCatalog[_langA]!.hindiName} ⇄ ${languageCatalog[_langB]!.hindiName})';
                });
              }
              return;
            }
            final srcCode = stt.detectedLang == _langB ? _langB : _langA;
            final tgtCode = srcCode == _langA ? _langB : _langA;
            await _translateAndSpeak(
              stt.text,
              srcCode: srcCode,
              tgtCode: tgtCode,
            );
          } catch (_) {
            if (mounted) setState(() => _busy = false);
          }
        },
      );
      if (mounted) {
        setState(() {
          _homeStatus =
              'Auto Listen चालू (${languageCatalog[_langA]!.hindiName} ⇄ ${languageCatalog[_langB]!.hindiName})';
        });
      }
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Listen त्रुटि: $e')),
      );
    }
  }

  void _swapLanguages() {
    if ((_speech?.isListening ?? false) || _busy) return;
    setState(() {
      final tmp = _langA;
      _langA = _langB;
      _langB = tmp;
    });
    _savePrefs();
  }

  void _openSettingsSheet() {
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: const Color(0xFF131C31),
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (ctx) => _SettingsSheet(
        user: _currentUser,
        langA: _langA,
        langB: _langB,
        voiceByLang: Map<String, String>.from(_voiceByLang),
        packManager: _packManager,
        onVoiceChanged: (code, profId) {
          setState(() => _voiceByLang[code] = profId);
          _savePrefs();
        },
        onPacksChanged: (uninstalledCode) {
          if (uninstalledCode != null) {
            final meta = languageCatalog[uninstalledCode];
            if (meta != null) {
              for (final v in meta.voices) {
                _speech?.unloadTtsIfMatching(v.modelName);
              }
            }
            final remaining = _packManager.getInstalledLanguages();
            if (remaining.length < 2 && _currentUser != null) {
              Navigator.pop(ctx);
              final updated = _auth.updateUserLanguages(
                _currentUser!.id,
                baseLang: remaining.isNotEmpty ? remaining.first.code : null,
                targetLang: null,
                clearLanguages: remaining.isEmpty,
              );
              _speech?.stopListenMode();
              setState(() {
                _currentUser = updated;
                _stage = _AppStage.setupWizard;
              });
              return;
            }
            setState(() {
              if (_langA == uninstalledCode) _langA = remaining.first.code;
              if (_langB == uninstalledCode || _langB == _langA) {
                _langB = remaining.firstWhere((m) => m.code != _langA).code;
              }
            });
            _savePrefs();
          } else {
            setState(() {});
          }
        },
        onLogout: () {
          Navigator.pop(ctx);
          _logout();
        },
      ),
    );
  }

  String _phraseTextForPrimary(TourismPhrase phrase) {
    final direct = phrase.translations[_langA];
    if (direct != null && direct.trim().isNotEmpty) return direct;

    final key = '${phrase.id}:$_langA';
    final cached = _phraseCache[key];
    if (cached != null) return cached;

    final english = phrase.translations['en'] ?? phrase.translations['hi'] ?? '';
    if (english.isNotEmpty &&
        _translator != null &&
        _translator!.isReady &&
        !_translatingPhrases.contains(key)) {
      _translatingPhrases.add(key);
      _translator!
          .translate(english, srcCode: 'en', tgtCode: _langA)
          .then((res) {
        if (mounted && res.translatedText.isNotEmpty) {
          setState(() => _phraseCache[key] = res.translatedText);
        }
      }).whenComplete(() => _translatingPhrases.remove(key));
    }
    return english;
  }

  @override
  Widget build(BuildContext context) {
    switch (_stage) {
      case _AppStage.booting:
      case _AppStage.loadingEngines:
        return Scaffold(
          body: Center(
            child: Padding(
              padding: const EdgeInsets.all(28),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const Icon(
                    Icons.translate_rounded,
                    size: 60,
                    color: Color(0xFF38BDF8),
                  ),
                  const SizedBox(height: 18),
                  const Text(
                    'Translator',
                    style: TextStyle(fontSize: 22, fontWeight: FontWeight.bold),
                  ),
                  const SizedBox(height: 10),
                  Text(
                    _statusLabel,
                    textAlign: TextAlign.center,
                    style: const TextStyle(color: Colors.white70, fontSize: 14),
                  ),
                  const SizedBox(height: 18),
                  LinearProgressIndicator(
                    value: _progress > 0 ? _progress : null,
                    minHeight: 8,
                    borderRadius: BorderRadius.circular(8),
                    color: const Color(0xFF38BDF8),
                    backgroundColor: Colors.white12,
                  ),
                ],
              ),
            ),
          ),
        );

      case _AppStage.error:
        return Scaffold(
          body: Center(
            child: Padding(
              padding: const EdgeInsets.all(24),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const Icon(Icons.error_outline,
                      size: 52, color: Colors.redAccent),
                  const SizedBox(height: 12),
                  const Text(
                    'इंजन शुरू करने में समस्या आई',
                    style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
                  ),
                  const SizedBox(height: 8),
                  Text(
                    _bootError ?? 'Unknown error',
                    textAlign: TextAlign.center,
                    style: const TextStyle(color: Colors.white70, fontSize: 13),
                  ),
                ],
              ),
            ),
          ),
        );

      case _AppStage.auth:
        return _AuthScreen(
          auth: _auth,
          onLoggedIn: (acc) => _routeSignedInUser(acc),
        );

      case _AppStage.setupWizard:
        return _LanguageSetupWizard(
          user: _currentUser!,
          paths: _paths,
          auth: _auth,
          packManager: _packManager,
          onCompleted: (updatedUser) => _routeSignedInUser(updatedUser),
          onLogout: _logout,
        );

      case _AppStage.home:
        return _buildHomeScaffold();
    }
  }

  Widget _buildHomeScaffold() {
    final installed = _packManager.getInstalledLanguages();
    final metaA = languageCatalog[_langA]!;
    final metaB = languageCatalog[_langB]!;

    return Scaffold(
      body: SafeArea(
        child: Column(
          children: [
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
              decoration: const BoxDecoration(
                color: Color(0xFF0F172A),
                border: Border(bottom: BorderSide(color: Colors.white10)),
              ),
              child: Row(
                children: [
                  Container(
                    width: 8,
                    height: 8,
                    decoration: const BoxDecoration(
                      color: Color(0xFF22C55E),
                      shape: BoxShape.circle,
                    ),
                  ),
                  const SizedBox(width: 6),
                  const Text(
                    '100% OFFLINE',
                    style: TextStyle(
                      fontSize: 11,
                      fontWeight: FontWeight.w700,
                      letterSpacing: 0.6,
                      color: Color(0xFF4ADE80),
                    ),
                  ),
                  const Spacer(),
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 8),
                    decoration: BoxDecoration(
                      color: const Color(0xFF1E293B),
                      borderRadius: BorderRadius.circular(18),
                      border: Border.all(color: Colors.white12),
                    ),
                    child: DropdownButtonHideUnderline(
                      child: DropdownButton<double>(
                        value: _speed,
                        isDense: true,
                        dropdownColor: const Color(0xFF1E293B),
                        style: const TextStyle(
                          fontSize: 12,
                          fontWeight: FontWeight.w700,
                          color: Colors.white,
                        ),
                        items: speedOptions
                            .map(
                              (s) => DropdownMenuItem<double>(
                                value: s,
                                child: Text('${s}x'),
                              ),
                            )
                            .toList(),
                        onChanged: (v) {
                          if (v == null) return;
                          setState(() => _speed = v);
                          _savePrefs();
                        },
                      ),
                    ),
                  ),
                  const SizedBox(width: 6),
                  IconButton(
                    icon: Icon(
                      _muted ? Icons.volume_off_rounded : Icons.volume_up_rounded,
                      color: _muted ? Colors.redAccent : Colors.white,
                      size: 20,
                    ),
                    onPressed: () {
                      setState(() => _muted = !_muted);
                      if (_muted) _speech?.stopSpeaking();
                      _savePrefs();
                    },
                    padding: const EdgeInsets.all(6),
                    constraints: const BoxConstraints(),
                  ),
                  const SizedBox(width: 4),
                  IconButton(
                    icon: const Icon(Icons.settings_rounded, size: 20),
                    onPressed: _openSettingsSheet,
                    padding: const EdgeInsets.all(6),
                    constraints: const BoxConstraints(),
                  ),
                ],
              ),
            ),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
              color: const Color(0xFF131C31),
              child: Row(
                children: [
                  Expanded(
                    child: _LangDropdown(
                      value: _langA,
                      items: installed,
                      onChanged: (code) {
                        if (code == null || code == _langA) return;
                        setState(() {
                          if (code == _langB) _langB = _langA;
                          _langA = code;
                        });
                        _savePrefs();
                      },
                    ),
                  ),
                  IconButton(
                    icon: const Icon(
                      Icons.swap_horiz_rounded,
                      color: Color(0xFF38BDF8),
                    ),
                    onPressed: _swapLanguages,
                  ),
                  Expanded(
                    child: _LangDropdown(
                      value: _langB,
                      items: installed,
                      onChanged: (code) {
                        if (code == null || code == _langB) return;
                        setState(() {
                          if (code == _langA) _langA = _langB;
                          _langB = code;
                        });
                        _savePrefs();
                      },
                    ),
                  ),
                ],
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(12, 8, 12, 4),
              child: Row(
                children: [
                  Expanded(
                    child: _TabButton(
                      label: 'अनुवाद (Talk)',
                      selected: _activeTab == 0,
                      onTap: () => setState(() => _activeTab = 0),
                    ),
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: _TabButton(
                      label: 'वाक्य (Phrases)',
                      selected: _activeTab == 1,
                      onTap: () => setState(() => _activeTab = 1),
                    ),
                  ),
                ],
              ),
            ),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 4),
              child: Row(
                children: [
                  if (_busy ||
                      (_speech?.isListening ?? false) ||
                      (_speech?.isHoldRecording ?? false))
                    Container(
                      width: 8,
                      height: 8,
                      margin: const EdgeInsets.only(right: 8),
                      decoration: BoxDecoration(
                        color: (_speech?.isHoldRecording ?? false)
                            ? Colors.redAccent
                            : const Color(0xFF38BDF8),
                        shape: BoxShape.circle,
                      ),
                    ),
                  Expanded(
                    child: Text(
                      _homeStatus,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(fontSize: 12, color: Colors.white70),
                    ),
                  ),
                ],
              ),
            ),
            Expanded(
              child: _activeTab == 0
                  ? _buildTalkTab(metaA)
                  : _buildPhrasesTab(metaA),
            ),
            Container(
              padding: const EdgeInsets.fromLTRB(12, 8, 12, 12),
              decoration: const BoxDecoration(
                color: Color(0xFF0F172A),
                border: Border(top: BorderSide(color: Colors.white10)),
              ),
              child: Row(
                children: [
                  Expanded(
                    child: GestureDetector(
                      onTapDown: (_) => _onHoldStart(),
                      onTapUp: (_) => _onHoldStop(),
                      onTapCancel: () => _onHoldStop(),
                      child: AnimatedContainer(
                        duration: const Duration(milliseconds: 120),
                        padding: const EdgeInsets.symmetric(vertical: 14),
                        decoration: BoxDecoration(
                          gradient: LinearGradient(
                            colors: (_speech?.isHoldRecording ?? false)
                                ? [const Color(0xFFEF4444), const Color(0xFFB91C1C)]
                                : [const Color(0xFFF97316), const Color(0xFFEA580C)],
                          ),
                          borderRadius: BorderRadius.circular(14),
                        ),
                        child: Column(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Text(
                              (_speech?.isHoldRecording ?? false)
                                  ? 'सुन रहा है...'
                                  : 'Speak ${metaA.name}',
                              style: const TextStyle(
                                fontSize: 15,
                                fontWeight: FontWeight.bold,
                                color: Colors.white,
                              ),
                            ),
                            const SizedBox(height: 2),
                            Text(
                              'Hold → ${metaB.hindiName}',
                              style: const TextStyle(
                                fontSize: 11,
                                color: Colors.white70,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: GestureDetector(
                      onTap: _toggleListenMode,
                      child: AnimatedContainer(
                        duration: const Duration(milliseconds: 150),
                        padding: const EdgeInsets.symmetric(vertical: 14),
                        decoration: BoxDecoration(
                          gradient: LinearGradient(
                            colors: (_speech?.isListening ?? false)
                                ? [const Color(0xFF10B981), const Color(0xFF059669)]
                                : [const Color(0xFF0EA5E9), const Color(0xFF0284C7)],
                          ),
                          borderRadius: BorderRadius.circular(14),
                        ),
                        child: Column(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Row(
                              mainAxisAlignment: MainAxisAlignment.center,
                              children: [
                                Icon(
                                  (_speech?.isListening ?? false)
                                      ? Icons.graphic_eq_rounded
                                      : Icons.headphones_rounded,
                                  size: 17,
                                  color: Colors.white,
                                ),
                                const SizedBox(width: 5),
                                Text(
                                  (_speech?.isListening ?? false)
                                      ? 'Listening'
                                      : 'Listen',
                                  style: const TextStyle(
                                    fontSize: 15,
                                    fontWeight: FontWeight.bold,
                                    color: Colors.white,
                                  ),
                                ),
                              ],
                            ),
                            const SizedBox(height: 2),
                            Text(
                              'Auto (${metaA.hindiName} ⇄ ${metaB.hindiName})',
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              style: const TextStyle(
                                fontSize: 11,
                                color: Colors.white70,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildTalkTab(LanguageMeta metaA) {
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(12, 4, 12, 6),
          child: Row(
            children: [
              Expanded(
                child: TextField(
                  controller: _textController,
                  style: const TextStyle(fontSize: 14),
                  decoration: InputDecoration(
                    hintText: '${metaA.nativeName} में लिखें...',
                    hintStyle: const TextStyle(color: Colors.white38, fontSize: 13),
                    isDense: true,
                    contentPadding: const EdgeInsets.symmetric(
                      horizontal: 12,
                      vertical: 10,
                    ),
                    filled: true,
                    fillColor: const Color(0xFF131C31),
                    border: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(12),
                      borderSide: const BorderSide(color: Colors.white12),
                    ),
                    enabledBorder: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(12),
                      borderSide: const BorderSide(color: Colors.white12),
                    ),
                  ),
                  onSubmitted: (val) {
                    _textController.clear();
                    _translateAndSpeak(val, srcCode: _langA, tgtCode: _langB);
                  },
                ),
              ),
              const SizedBox(width: 8),
              ElevatedButton(
                onPressed: _busy
                    ? null
                    : () {
                        final val = _textController.text;
                        _textController.clear();
                        _translateAndSpeak(val, srcCode: _langA, tgtCode: _langB);
                      },
                style: ElevatedButton.styleFrom(
                  backgroundColor: const Color(0xFF38BDF8),
                  foregroundColor: Colors.black,
                  padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 11),
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(12),
                  ),
                ),
                child: const Icon(Icons.send_rounded, size: 18),
              ),
            ],
          ),
        ),
        Expanded(
          child: _turns.isEmpty
              ? const Center(
                  child: Text(
                    'नीचे Speak बटन दबाकर बोलें,\nListen ऑन करें, या ऊपर लिखें',
                    textAlign: TextAlign.center,
                    style: TextStyle(color: Colors.white38, fontSize: 14),
                  ),
                )
              : ListView.builder(
                  padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
                  itemCount: _turns.length,
                  itemBuilder: (ctx, idx) {
                    final t = _turns[idx];
                    final sMeta = languageCatalog[t.srcCode]!;
                    final dMeta = languageCatalog[t.tgtCode]!;
                    return Container(
                      margin: const EdgeInsets.only(bottom: 10),
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(
                        color: const Color(0xFF131C31),
                        borderRadius: BorderRadius.circular(14),
                        border: Border.all(
                          color: idx == 0
                              ? const Color(0xFF38BDF8).withValues(alpha: 0.4)
                              : Colors.white10,
                        ),
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            children: [
                              Text(
                                '${sMeta.hindiName} → ${dMeta.hindiName}',
                                style: const TextStyle(
                                  fontSize: 11,
                                  color: Color(0xFF38BDF8),
                                  fontWeight: FontWeight.w600,
                                ),
                              ),
                              const Spacer(),
                              Text(
                                '${t.elapsedMs} ms',
                                style: const TextStyle(
                                  fontSize: 11,
                                  color: Colors.white38,
                                ),
                              ),
                            ],
                          ),
                          const SizedBox(height: 6),
                          Text(
                            t.sourceText,
                            style: const TextStyle(
                              fontSize: 14,
                              color: Colors.white70,
                            ),
                          ),
                          const Divider(height: 14, color: Colors.white10),
                          Row(
                            children: [
                              Expanded(
                                child: Text(
                                  t.translatedText,
                                  style: const TextStyle(
                                    fontSize: 17,
                                    fontWeight: FontWeight.w600,
                                    color: Colors.white,
                                  ),
                                ),
                              ),
                              IconButton(
                                icon: const Icon(
                                  Icons.play_circle_fill_rounded,
                                  color: Color(0xFF38BDF8),
                                  size: 30,
                                ),
                                onPressed: () => _speech?.speak(
                                  t.translatedText,
                                  langCode: t.tgtCode,
                                  profileId: _voiceFor(t.tgtCode),
                                  userSpeed: _speed,
                                  muted: _muted,
                                ),
                              ),
                            ],
                          ),
                        ],
                      ),
                    );
                  },
                ),
        ),
      ],
    );
  }

  Widget _buildPhrasesTab(LanguageMeta primaryMeta) {
    final phrases = _translator?.phrases ?? const [];
    if (phrases.isEmpty) {
      return const Center(
        child: Text('कोई वाक्य उपलब्ध नहीं है', style: TextStyle(color: Colors.white54)),
      );
    }
    return ListView.builder(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
      itemCount: phrases.length,
      itemBuilder: (ctx, idx) {
        final phrase = phrases[idx];
        final line = _phraseTextForPrimary(phrase);
        return Container(
          margin: const EdgeInsets.only(bottom: 8),
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
          decoration: BoxDecoration(
            color: const Color(0xFF131C31),
            borderRadius: BorderRadius.circular(12),
            border: Border.all(color: Colors.white10),
          ),
          child: Row(
            children: [
              Expanded(
                child: InkWell(
                  onTap: () => _translateAndSpeak(
                    line,
                    srcCode: _langA,
                    tgtCode: _langB,
                  ),
                  child: Text(
                    line,
                    style: const TextStyle(
                      fontSize: 15,
                      color: Color(0xFF60A5FA),
                      fontWeight: FontWeight.w500,
                    ),
                  ),
                ),
              ),
              const SizedBox(width: 8),
              IconButton(
                icon: const Icon(
                  Icons.play_arrow_rounded,
                  color: Color(0xFF38BDF8),
                  size: 28,
                ),
                onPressed: primaryMeta.hasTts
                    ? () => _speech?.speak(
                          line,
                          langCode: _langA,
                          profileId: _voiceFor(_langA),
                          userSpeed: _speed,
                          muted: _muted,
                        )
                    : null,
              ),
            ],
          ),
        );
      },
    );
  }
}

class _AuthScreen extends StatefulWidget {
  const _AuthScreen({
    required this.auth,
    required this.onLoggedIn,
  });

  final AuthService auth;
  final ValueChanged<UserAccount> onLoggedIn;

  @override
  State<_AuthScreen> createState() => _AuthScreenState();
}

class _AuthScreenState extends State<_AuthScreen> {
  bool _isRegisterMode = false;
  final _nameCtrl = TextEditingController();
  final _userCtrl = TextEditingController();
  final _passCtrl = TextEditingController();
  final _confirmCtrl = TextEditingController();
  String? _error;
  String? _info;

  @override
  void dispose() {
    _nameCtrl.dispose();
    _userCtrl.dispose();
    _passCtrl.dispose();
    _confirmCtrl.dispose();
    super.dispose();
  }

  void _submit() {
    setState(() {
      _error = null;
      _info = null;
    });
    try {
      if (_isRegisterMode) {
        if (_passCtrl.text != _confirmCtrl.text) {
          setState(() => _error = 'दोनों पासवर्ड मेल नहीं खाते।');
          return;
        }
        final created = widget.auth.register(
          name: _nameCtrl.text,
          username: _userCtrl.text,
          password: _passCtrl.text,
        );
        setState(() {
          _isRegisterMode = false;
          _userCtrl.text = created.username;
          _passCtrl.clear();
          _confirmCtrl.clear();
          _info = 'रजिस्ट्रेशन सफल! अब कृपया पहली बार लॉगिन करें।';
        });
      } else {
        final acc = widget.auth.login(
          username: _userCtrl.text,
          password: _passCtrl.text,
        );
        widget.onLoggedIn(acc);
      }
    } catch (e) {
      setState(() {
        _error = e.toString().replaceFirst('Bad state: ', '').replaceFirst('Invalid argument(s): ', '');
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(24),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 420),
              child: Container(
                padding: const EdgeInsets.all(22),
                decoration: BoxDecoration(
                  color: const Color(0xFF131C31),
                  borderRadius: BorderRadius.circular(20),
                  border: Border.all(color: Colors.white12),
                ),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    const Icon(
                      Icons.translate_rounded,
                      size: 48,
                      color: Color(0xFF38BDF8),
                    ),
                    const SizedBox(height: 10),
                    Text(
                      _isRegisterMode ? 'नया अकाउंट (Register)' : 'Translator लॉगिन',
                      textAlign: TextAlign.center,
                      style: const TextStyle(
                        fontSize: 22,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                    const SizedBox(height: 6),
                    Text(
                      _isRegisterMode
                          ? 'रजिस्ट्रेशन के बाद अपनी भाषा सेटअप करने के लिए लॉगिन करें'
                          : 'जारी रखने के लिए लॉगिन करें या नया अकाउंट बनाएँ',
                      textAlign: TextAlign.center,
                      style: const TextStyle(color: Colors.white60, fontSize: 13),
                    ),
                    const SizedBox(height: 18),
                    if (_info != null)
                      Container(
                        margin: const EdgeInsets.only(bottom: 12),
                        padding: const EdgeInsets.all(10),
                        decoration: BoxDecoration(
                          color: const Color(0xFF065F46).withValues(alpha: 0.4),
                          borderRadius: BorderRadius.circular(10),
                          border: Border.all(color: const Color(0xFF10B981)),
                        ),
                        child: Text(
                          _info!,
                          style: const TextStyle(color: Color(0xFF6EE7B7), fontSize: 13),
                        ),
                      ),
                    if (_error != null)
                      Container(
                        margin: const EdgeInsets.only(bottom: 12),
                        padding: const EdgeInsets.all(10),
                        decoration: BoxDecoration(
                          color: const Color(0xFF7F1D1D).withValues(alpha: 0.45),
                          borderRadius: BorderRadius.circular(10),
                          border: Border.all(color: Colors.redAccent),
                        ),
                        child: Text(
                          _error!,
                          style: const TextStyle(color: Color(0xFFFCA5A5), fontSize: 13),
                        ),
                      ),
                    if (_isRegisterMode) ...[
                      TextField(
                        controller: _nameCtrl,
                        decoration: _inputDeco('पूरा नाम (Full Name)', Icons.person_outline),
                      ),
                      const SizedBox(height: 12),
                    ],
                    TextField(
                      controller: _userCtrl,
                      decoration: _inputDeco(
                        'मोबाइल नंबर / ईमेल / यूज़रनेम',
                        Icons.account_circle_outlined,
                      ),
                    ),
                    const SizedBox(height: 12),
                    TextField(
                      controller: _passCtrl,
                      obscureText: true,
                      decoration: _inputDeco('पासवर्ड (Password)', Icons.lock_outline),
                      onSubmitted: (_) {
                        if (!_isRegisterMode) _submit();
                      },
                    ),
                    if (_isRegisterMode) ...[
                      const SizedBox(height: 12),
                      TextField(
                        controller: _confirmCtrl,
                        obscureText: true,
                        decoration: _inputDeco(
                          'पासवर्ड दोबारा लिखें',
                          Icons.lock_reset_outlined,
                        ),
                        onSubmitted: (_) => _submit(),
                      ),
                    ],
                    const SizedBox(height: 18),
                    ElevatedButton(
                      onPressed: _submit,
                      style: ElevatedButton.styleFrom(
                        backgroundColor: const Color(0xFF38BDF8),
                        foregroundColor: Colors.black,
                        padding: const EdgeInsets.symmetric(vertical: 14),
                        shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(12),
                        ),
                      ),
                      child: Text(
                        _isRegisterMode ? 'रजिस्ट्रेशन करें (Register)' : 'लॉगिन करें (Login)',
                        style: const TextStyle(
                          fontSize: 15,
                          fontWeight: FontWeight.bold,
                        ),
                      ),
                    ),
                    const SizedBox(height: 12),
                    TextButton(
                      onPressed: () {
                        setState(() {
                          _isRegisterMode = !_isRegisterMode;
                          _error = null;
                          _info = null;
                        });
                      },
                      child: Text(
                        _isRegisterMode
                            ? 'पहले से अकाउंट है? लॉगिन करें'
                            : 'नया यूज़र? रजिस्ट्रेशन (Register) करें',
                        style: const TextStyle(color: Color(0xFF38BDF8)),
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }

  InputDecoration _inputDeco(String label, IconData icon) {
    return InputDecoration(
      labelText: label,
      prefixIcon: Icon(icon, size: 20),
      filled: true,
      fillColor: const Color(0xFF0A101E),
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
        borderSide: const BorderSide(color: Colors.white12),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
        borderSide: const BorderSide(color: Colors.white12),
      ),
    );
  }
}

class _LanguageSetupWizard extends StatefulWidget {
  const _LanguageSetupWizard({
    required this.user,
    required this.paths,
    required this.auth,
    required this.packManager,
    required this.onCompleted,
    required this.onLogout,
  });

  final UserAccount user;
  final ModelPaths paths;
  final AuthService auth;
  final LanguagePackManager packManager;
  final ValueChanged<UserAccount> onCompleted;
  final VoidCallback onLogout;

  @override
  State<_LanguageSetupWizard> createState() => _LanguageSetupWizardState();
}

class _LanguageSetupWizardState extends State<_LanguageSetupWizard> {
  late UserAccount _user;
  String? _selectedCode;
  bool _installing = false;
  double _progress = 0.0;
  String _statusText = '';
  int _doneMb = 0;
  int _totalMb = 0;
  String? _error;

  @override
  void initState() {
    super.initState();
    _user = widget.user;
  }

  bool get _isBaseStep {
    if (!AssetInstaller.isSharedEngineReady(widget.paths)) return true;
    return _user.baseLang == null || !widget.packManager.isInstalled(_user.baseLang!);
  }

  Future<void> _installSelected() async {
    final code = _selectedCode;
    if (code == null || _installing) return;
    final meta = languageCatalog[code]!;
    final isBase = _isBaseStep;

    setState(() {
      _installing = true;
      _error = null;
      _progress = 0.02;
      _statusText = '${meta.hindiName} इंस्टॉलेशन शुरू हो रहा है...';
    });

    try {
      if (isBase && !AssetInstaller.isSharedEngineReady(widget.paths)) {
        final sharedBytes = AssetInstaller.sharedEngineApproxBytes(widget.paths);
        final packBytes = meta.sizeMb * 1024 * 1024;
        final combinedBytes = sharedBytes + packBytes;

        await AssetInstaller.downloadSharedEngine(
          widget.paths,
          onProgress: (label, _, {downloadedBytes = 0, totalBytes = 0}) {
            if (!mounted) return;
            setState(() {
              _statusText = 'साझा ऑफलाइन AI इंजन: $label';
              _progress = (downloadedBytes / combinedBytes).clamp(0.0, 1.0);
              _doneMb = downloadedBytes ~/ (1024 * 1024);
              _totalMb = (combinedBytes / (1024 * 1024)).ceil();
            });
          },
        );
      }

      await widget.packManager.install(
        code,
        onProgress: (p, status, doneBytes, totBytes) {
          if (!mounted) return;
          setState(() {
            _statusText = status;
            _progress = p;
            _doneMb = doneBytes ~/ (1024 * 1024);
            _totalMb = (totBytes / (1024 * 1024)).ceil();
          });
        },
      );

      final updated = isBase
          ? widget.auth.updateUserLanguages(_user.id, baseLang: code)
          : widget.auth.updateUserLanguages(_user.id, targetLang: code);

      if (!mounted) return;
      setState(() {
        _user = updated;
        _selectedCode = null;
        _installing = false;
      });

      if (!isBase ||
          (updated.baseLang != null &&
              updated.targetLang != null &&
              widget.packManager.isInstalled(updated.baseLang!) &&
              widget.packManager.isInstalled(updated.targetLang!))) {
        widget.onCompleted(updated);
      }
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _installing = false;
        _error = 'इंटरनेट कनेक्शन जाँचें। रुका हुआ डाउनलोड पुनः शुरू होगा।\n($e)';
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final isBase = _isBaseStep;
    final excludedCode = isBase ? null : _user.baseLang;
    final choices = languageCatalog.values
        .where((m) => m.code != excludedCode)
        .toList();
    final needShared = isBase && !AssetInstaller.isSharedEngineReady(widget.paths);
    final baseName = _user.baseLang != null
        ? languageCatalog[_user.baseLang!]?.hindiName ?? ''
        : '';

    return Scaffold(
      appBar: AppBar(
        backgroundColor: const Color(0xFF0F172A),
        title: Text(
          'नमस्ते, ${_user.name}',
          style: const TextStyle(fontSize: 16),
        ),
        actions: [
          TextButton.icon(
            onPressed: _installing ? null : widget.onLogout,
            icon: const Icon(Icons.logout_rounded, size: 18),
            label: const Text('लॉगआउट'),
          ),
        ],
      ),
      body: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Container(
              padding: const EdgeInsets.all(14),
              decoration: BoxDecoration(
                color: const Color(0xFF131C31),
                borderRadius: BorderRadius.circular(14),
                border: Border.all(color: const Color(0xFF38BDF8).withValues(alpha: 0.35)),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    isBase
                        ? 'चरण 1/2: आपकी अपनी भाषा (Base Language)'
                        : 'चरण 2/2: अनुवाद के लिए दूसरी भाषा (Target Language)',
                    style: const TextStyle(
                      fontSize: 16,
                      fontWeight: FontWeight.bold,
                      color: Color(0xFF38BDF8),
                    ),
                  ),
                  const SizedBox(height: 6),
                  Text(
                    isBase
                        ? 'आप कौन-सी भाषा जानते हैं? उसे चुनकर इंस्टॉल करें${needShared ? " (पहली बार साझा AI इंजन ~969 MB भी साथ इंस्टॉल होगा)" : ""}।'
                        : 'किस दूसरी भाषा को आप अपनी भाषा ($baseName) में अनुवाद करवाना व सुनना चाहते हैं?',
                    style: const TextStyle(color: Colors.white70, fontSize: 13),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 12),
            if (_installing) ...[
              LinearProgressIndicator(
                value: _progress > 0 ? _progress : null,
                minHeight: 8,
                borderRadius: BorderRadius.circular(8),
                color: const Color(0xFF38BDF8),
                backgroundColor: Colors.white12,
              ),
              const SizedBox(height: 8),
              Text(
                _totalMb > 0
                    ? '$_statusText ($_doneMb MB / $_totalMb MB)'
                    : _statusText,
                style: const TextStyle(color: Colors.white70, fontSize: 13),
              ),
              const SizedBox(height: 10),
            ],
            if (_error != null) ...[
              Container(
                padding: const EdgeInsets.all(10),
                decoration: BoxDecoration(
                  color: const Color(0xFF7F1D1D).withValues(alpha: 0.4),
                  borderRadius: BorderRadius.circular(10),
                ),
                child: Text(
                  _error!,
                  style: const TextStyle(color: Color(0xFFFCA5A5), fontSize: 12),
                ),
              ),
              const SizedBox(height: 10),
            ],
            Expanded(
              child: ListView.builder(
                itemCount: choices.length,
                itemBuilder: (ctx, idx) {
                  final m = choices[idx];
                  final selected = _selectedCode == m.code;
                  final alreadyInstalled = widget.packManager.isInstalled(m.code);
                  return Container(
                    margin: const EdgeInsets.only(bottom: 8),
                    decoration: BoxDecoration(
                      color: selected
                          ? const Color(0xFF1E3A5F)
                          : const Color(0xFF131C31),
                      borderRadius: BorderRadius.circular(12),
                      border: Border.all(
                        color: selected
                            ? const Color(0xFF38BDF8)
                            : Colors.white10,
                      ),
                    ),
                    child: ListTile(
                      onTap: _installing
                          ? null
                          : () => setState(() => _selectedCode = m.code),
                      title: Text(
                        '${m.hindiName} (${m.nativeName})',
                        style: const TextStyle(fontWeight: FontWeight.w600),
                      ),
                      subtitle: Text(
                        alreadyInstalled
                            ? 'पहले से इंस्टॉल है'
                            : (m.hasTts
                                ? 'बोलने + सुनने + अनुवाद पैक (~${m.sizeMb} MB)'
                                : 'टेक्स्ट + स्पीच अनुवाद पैक (साझा इंजन)'),
                        style: const TextStyle(fontSize: 12, color: Colors.white60),
                      ),
                      trailing: Icon(
                        selected
                            ? Icons.radio_button_checked
                            : Icons.radio_button_off,
                        color: selected
                            ? const Color(0xFF38BDF8)
                            : Colors.white38,
                      ),
                    ),
                  );
                },
              ),
            ),
            const SizedBox(height: 8),
            ElevatedButton.icon(
              onPressed:
                  (_selectedCode == null || _installing) ? null : _installSelected,
              icon: const Icon(Icons.download_done_rounded),
              style: ElevatedButton.styleFrom(
                backgroundColor: const Color(0xFF38BDF8),
                foregroundColor: Colors.black,
                padding: const EdgeInsets.symmetric(vertical: 14),
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(12),
                ),
              ),
              label: Text(
                isBase
                    ? 'यह मेरी भाषा है — इंस्टॉल करें'
                    : 'दूसरी भाषा इंस्टॉल करें और ऐप शुरू करें',
                style: const TextStyle(fontSize: 15, fontWeight: FontWeight.bold),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _LangDropdown extends StatelessWidget {
  const _LangDropdown({
    required this.value,
    required this.items,
    required this.onChanged,
  });

  final String value;
  final List<LanguageMeta> items;
  final ValueChanged<String?> onChanged;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 2),
      decoration: BoxDecoration(
        color: const Color(0xFF1E293B),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: Colors.white12),
      ),
      child: DropdownButtonHideUnderline(
        child: DropdownButton<String>(
          value: items.any((m) => m.code == value) ? value : items.first.code,
          isExpanded: true,
          dropdownColor: const Color(0xFF1E293B),
          style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600),
          items: items
              .map(
                (m) => DropdownMenuItem<String>(
                  value: m.code,
                  child: Text('${m.nativeName} (${m.hindiName})',
                      overflow: TextOverflow.ellipsis),
                ),
              )
              .toList(),
          onChanged: onChanged,
        ),
      ),
    );
  }
}

class _TabButton extends StatelessWidget {
  const _TabButton({
    required this.label,
    required this.selected,
    required this.onTap,
  });

  final String label;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      onTap: onTap,
      child: Container(
        padding: const EdgeInsets.symmetric(vertical: 9),
        alignment: Alignment.center,
        decoration: BoxDecoration(
          color: selected ? const Color(0xFF1E3A5F) : const Color(0xFF131C31),
          borderRadius: BorderRadius.circular(10),
          border: Border.all(
            color: selected ? const Color(0xFF38BDF8) : Colors.white10,
          ),
        ),
        child: Text(
          label,
          style: TextStyle(
            fontSize: 13,
            fontWeight: FontWeight.w700,
            color: selected ? const Color(0xFF38BDF8) : Colors.white60,
          ),
        ),
      ),
    );
  }
}

class _SettingsSheet extends StatefulWidget {
  const _SettingsSheet({
    required this.user,
    required this.langA,
    required this.langB,
    required this.voiceByLang,
    required this.packManager,
    required this.onVoiceChanged,
    required this.onPacksChanged,
    required this.onLogout,
  });

  final UserAccount? user;
  final String langA;
  final String langB;
  final Map<String, String> voiceByLang;
  final LanguagePackManager packManager;
  final void Function(String langCode, String profileId) onVoiceChanged;
  final void Function(String? uninstalledCode) onPacksChanged;
  final VoidCallback onLogout;

  @override
  State<_SettingsSheet> createState() => _SettingsSheetState();
}

class _SettingsSheetState extends State<_SettingsSheet> {
  int _tab = 0; // 0 = Voice, 1 = Add Languages
  String? _busyCode;
  double _dlProgress = 0.0;
  String _dlStatus = '';

  @override
  Widget build(BuildContext context) {
    final activeLangs = [widget.langA, widget.langB];
    final catalog = widget.packManager.listCatalog();

    return DraggableScrollableSheet(
      initialChildSize: 0.78,
      minChildSize: 0.5,
      maxChildSize: 0.92,
      expand: false,
      builder: (ctx, scrollCtrl) {
        return Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 16),
          child: Column(
            children: [
              Container(
                width: 40,
                height: 4,
                decoration: BoxDecoration(
                  color: Colors.white24,
                  borderRadius: BorderRadius.circular(2),
                ),
              ),
              if (widget.user != null) ...[
                const SizedBox(height: 10),
                Row(
                  children: [
                    const Icon(Icons.person_outline, size: 18, color: Colors.white70),
                    const SizedBox(width: 6),
                    Expanded(
                      child: Text(
                        '${widget.user!.name} (@${widget.user!.username})',
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(fontSize: 13, color: Colors.white70),
                      ),
                    ),
                    TextButton.icon(
                      onPressed: widget.onLogout,
                      icon: const Icon(Icons.logout_rounded, size: 16),
                      label: const Text('लॉगआउट'),
                    ),
                  ],
                ),
              ],
              const SizedBox(height: 8),
              Row(
                children: [
                  Expanded(
                    child: _TabButton(
                      label: '🔊 Voice (1F + 1M)',
                      selected: _tab == 0,
                      onTap: () => setState(() => _tab = 0),
                    ),
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: _TabButton(
                      label: '➕ Add Languages',
                      selected: _tab == 1,
                      onTap: () => setState(() => _tab = 1),
                    ),
                  ),
                ],
              ),
              if (_busyCode != null) ...[
                const SizedBox(height: 10),
                LinearProgressIndicator(value: _dlProgress),
                const SizedBox(height: 4),
                Text(
                  _dlStatus,
                  style: const TextStyle(fontSize: 12, color: Colors.white70),
                ),
              ],
              const SizedBox(height: 12),
              Expanded(
                child: _tab == 0
                    ? ListView(
                        controller: scrollCtrl,
                        children: activeLangs.map((code) {
                          final meta = languageCatalog[code]!;
                          final current = widget.voiceByLang[code] ?? 'female_1';
                          return Container(
                            margin: const EdgeInsets.only(bottom: 12),
                            padding: const EdgeInsets.all(12),
                            decoration: BoxDecoration(
                              color: const Color(0xFF0F172A),
                              borderRadius: BorderRadius.circular(12),
                              border: Border.all(color: Colors.white10),
                            ),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  '${meta.hindiName} (${meta.nativeName})',
                                  style: const TextStyle(
                                    fontWeight: FontWeight.bold,
                                    color: Color(0xFF38BDF8),
                                  ),
                                ),
                                const SizedBox(height: 8),
                                Wrap(
                                  spacing: 8,
                                  runSpacing: 8,
                                  children: voiceProfiles.values.map((vp) {
                                    final selected = current == vp.id;
                                    return ChoiceChip(
                                      label: Text(vp.label),
                                      selected: selected,
                                      onSelected: (_) {
                                        setState(() {
                                          widget.voiceByLang[code] = vp.id;
                                        });
                                        widget.onVoiceChanged(code, vp.id);
                                      },
                                    );
                                  }).toList(),
                                ),
                              ],
                            ),
                          );
                        }).toList(),
                      )
                    : ListView.builder(
                        controller: scrollCtrl,
                        itemCount: catalog.length,
                        itemBuilder: (c, i) {
                          final item = catalog[i];
                          final meta = item.meta;
                          return ListTile(
                            dense: true,
                            contentPadding:
                                const EdgeInsets.symmetric(horizontal: 4),
                            title: Text(
                              '${meta.hindiName} (${meta.nativeName})',
                              style: const TextStyle(fontWeight: FontWeight.w600),
                            ),
                            subtitle: Text(
                              meta.hasTts
                                  ? 'Speech + Text (~${meta.sizeMb} MB)'
                                  : 'Speech/Text via NLLB',
                              style: const TextStyle(
                                fontSize: 12,
                                color: Colors.white54,
                              ),
                            ),
                            trailing: item.installed
                                ? OutlinedButton(
                                    onPressed: _busyCode != null
                                        ? null
                                        : () {
                                            widget.packManager.uninstall(meta.code);
                                            setState(() {});
                                            widget.onPacksChanged(meta.code);
                                          },
                                    child: const Text('Uninstall'),
                                  )
                                : ElevatedButton(
                                    onPressed: _busyCode != null
                                        ? null
                                        : () => _confirmAndInstall(meta),
                                    child: const Text('Install'),
                                  ),
                          );
                        },
                      ),
              ),
            ],
          ),
        );
      },
    );
  }

  Future<void> _confirmAndInstall(LanguageMeta meta) async {
    final sizeLabel = meta.sizeMb > 0 ? '~${meta.sizeMb} MB' : 'ऑफ़लाइन पैक';
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dCtx) => AlertDialog(
        title: const Text('भाषा इंस्टॉल करें'),
        content: Text(
          'क्या आप ${meta.hindiName} (${meta.nativeName}) इंस्टॉल करना चाहते हैं ($sizeLabel)?',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dCtx, false),
            child: const Text('नहीं'),
          ),
          ElevatedButton(
            onPressed: () => Navigator.pop(dCtx, true),
            child: const Text('हाँ, इंस्टॉल करें'),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;

    setState(() {
      _busyCode = meta.code;
      _dlProgress = 0.05;
      _dlStatus = '${meta.hindiName} डाउनलोड हो रहा है...';
    });
    try {
      await widget.packManager.install(
        meta.code,
        onProgress: (p, msg, _, _) {
          if (!mounted) return;
          setState(() {
            _dlProgress = p;
            _dlStatus = msg;
          });
        },
      );
      if (!mounted) return;
      setState(() => _busyCode = null);
      widget.onPacksChanged(null);
    } catch (e) {
      if (!mounted) return;
      setState(() => _busyCode = null);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('$e')),
      );
    }
  }
}
