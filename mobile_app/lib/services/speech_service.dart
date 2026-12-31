import 'dart:async';
import 'dart:io';
import 'dart:math' as math;
import 'dart:typed_data';

import 'package:audioplayers/audioplayers.dart';
import 'package:path_provider/path_provider.dart';
import 'package:piper_phonemize/piper_phonemize.dart' as piper;
import 'package:record/record.dart';
import 'package:sherpa_onnx/sherpa_onnx.dart' as sherpa;

import '../config/languages.dart';
import 'asset_installer.dart';

typedef ListenSegmentCallback = Future<void> Function(Float32List samples);

class SpeechRecognitionResult {
  const SpeechRecognitionResult({
    required this.text,
    required this.detectedLang,
  });

  final String text;
  final String detectedLang;
}

class SpeechService {
  SpeechService({
    required this.paths,
    required this.whisperPrefix,
  });

  final ModelPaths paths;
  final String whisperPrefix; // e.g. 'base' or 'small'

  final AudioRecorder _recorder = AudioRecorder();
  final AudioPlayer _player = AudioPlayer();

  bool _initialized = false;
  sherpa.OfflineTts? _activeTts;
  String? _activeTtsModelName;
  sherpa.OfflineRecognizer? _whisper;
  String _whisperLang = '__unloaded__';
  sherpa.VoiceActivityDetector? _vad;

  StreamSubscription<Uint8List>? _micSub;
  final List<double> _holdSamples = [];
  bool _isHoldRecording = false;
  bool _isListenActive = false;
  bool _isSpeaking = false;
  DateTime _echoGuardUntil = DateTime.fromMillisecondsSinceEpoch(0);
  int _wavCounter = 0;

  bool get isListening => _isListenActive;
  bool get isHoldRecording => _isHoldRecording;
  bool get isSpeaking => _isSpeaking;

  Future<void> init() async {
    if (_initialized) return;
    await sherpa.initBindingsAsync();
    await piper.initBindingsAsync();
    final rc = piper.PiperPhonemize.initialize(paths.espeakDir);
    if (rc < 0) {
      throw Exception('Failed to initialize Piper phonemizer at ${paths.espeakDir}');
    }

    _vad = sherpa.VoiceActivityDetector(
      config: sherpa.VadModelConfig(
        sileroVad: sherpa.SileroVadModelConfig(
          model: '${paths.vadDir}/silero_vad.onnx',
          threshold: 0.45,
          minSilenceDuration: 0.45,
          minSpeechDuration: 0.25,
          maxSpeechDuration: 15.0,
        ),
        sampleRate: 16000,
        numThreads: 1,
      ),
      bufferSizeInSeconds: 20.0,
    );

    _ensureWhisper('');
    _initialized = true;
  }

  void _ensureWhisper(String whisperLangCode) {
    if (_whisper != null && _whisperLang == whisperLangCode) return;
    _whisper?.free();
    _whisper = sherpa.OfflineRecognizer(
      sherpa.OfflineRecognizerConfig(
        model: sherpa.OfflineModelConfig(
          whisper: sherpa.OfflineWhisperModelConfig(
            encoder: '${paths.whisperDir}/$whisperPrefix-encoder.int8.onnx',
            decoder: '${paths.whisperDir}/$whisperPrefix-decoder.int8.onnx',
            language: whisperLangCode,
            task: 'transcribe',
          ),
          tokens: '${paths.whisperDir}/$whisperPrefix-tokens.txt',
          modelType: 'whisper',
          numThreads: 2,
          provider: 'cpu',
        ),
      ),
    );
    _whisperLang = whisperLangCode;
  }

  void _ensureTts(String modelName) {
    if (_activeTts != null && _activeTtsModelName == modelName) return;
    _activeTts?.free();
    _activeTts = sherpa.OfflineTts(
      sherpa.OfflineTtsConfig(
        model: sherpa.OfflineTtsModelConfig(
          vits: sherpa.OfflineTtsVitsModelConfig(
            model: '${paths.piperDir}/$modelName.onnx',
            tokens: '${paths.piperDir}/$modelName.tokens.txt',
          ),
          numThreads: 2,
          provider: 'cpu',
        ),
        maxNumSentences: 1,
      ),
    );
    _activeTtsModelName = modelName;
  }

  void unloadTtsIfMatching(String modelName) {
    if (_activeTtsModelName == modelName) {
      _activeTts?.free();
      _activeTts = null;
      _activeTtsModelName = null;
    }
  }

  Future<bool> ensureMicPermission() async {
    if (!Platform.isAndroid) return true;
    return _recorder.hasPermission(request: true);
  }

  static Float32List pcm16ToFloat32(Uint8List bytes) {
    final len = bytes.lengthInBytes ~/ 2;
    final out = Float32List(len);
    final bd = ByteData.sublistView(bytes);
    for (var i = 0; i < len; i++) {
      out[i] = bd.getInt16(i * 2, Endian.little) / 32768.0;
    }
    return out;
  }

  static bool hasMeaningfulAudio(Float32List samples) {
    if (samples.length < 2400) return false; // < 0.15s @ 16 kHz
    double sumSq = 0;
    double peak = 0;
    for (final s in samples) {
      final a = s.abs();
      if (a > peak) peak = a;
      sumSq += s * s;
    }
    final rms = math.sqrt(sumSq / samples.length);
    return peak > 0.012 && rms > 0.0025;
  }

  SpeechRecognitionResult transcribeExplicit(
    Float32List samples, {
    required String langCode,
  }) {
    if (!hasMeaningfulAudio(samples)) {
      return SpeechRecognitionResult(text: '', detectedLang: langCode);
    }
    final meta = languageCatalog[langCode];
    final whisperLang = meta?.whisperCode ?? '';
    _ensureWhisper(whisperLang);
    final stream = _whisper!.createStream();
    try {
      stream.setOption(key: 'max_tokens_per_second', value: '30');
      stream.acceptWaveform(samples: samples, sampleRate: 16000);
      _whisper!.decode(stream);
      final res = _whisper!.getResult(stream);
      return SpeechRecognitionResult(
        text: res.text.trim(),
        detectedLang: res.lang.isNotEmpty ? res.lang : langCode,
      );
    } finally {
      stream.free();
    }
  }

  static bool _containsDevanagari(String s) {
    return RegExp(r'[\u0900-\u097F]').hasMatch(s);
  }

  static bool _isPureAsciiWords(String s) {
    return s.isNotEmpty && !RegExp(r'[^\x00-\x7F]').hasMatch(s);
  }

  SpeechRecognitionResult transcribeAutoBetween(
    Float32List samples, {
    required String langA,
    required String langB,
  }) {
    if (!hasMeaningfulAudio(samples)) {
      return SpeechRecognitionResult(text: '', detectedLang: langA);
    }

    _ensureWhisper('');
    final stream = _whisper!.createStream();
    String firstText;
    String detectedWhisperLang;
    try {
      stream.setOption(key: 'max_tokens_per_second', value: '30');
      stream.acceptWaveform(samples: samples, sampleRate: 16000);
      _whisper!.decode(stream);
      final res = _whisper!.getResult(stream);
      firstText = res.text.trim();
      detectedWhisperLang = res.lang.trim().toLowerCase();
    } finally {
      stream.free();
    }

    final metaA = languageCatalog[langA];
    final metaB = languageCatalog[langB];
    String chosenCode;
    if (detectedWhisperLang == metaA?.whisperCode) {
      chosenCode = langA;
    } else if (detectedWhisperLang == metaB?.whisperCode) {
      chosenCode = langB;
    } else if ((detectedWhisperLang == 'ur' || detectedWhisperLang == 'ne' || detectedWhisperLang == 'sa') &&
        (langA == 'hi' || langB == 'hi')) {
      chosenCode = 'hi';
    } else if (_containsDevanagari(firstText) && (langA == 'hi' || langB == 'hi')) {
      chosenCode = langA == 'hi' ? langA : langB;
    } else if (detectedWhisperLang == 'en' && (langA == 'en' || langB == 'en')) {
      chosenCode = 'en';
    } else {
      chosenCode = langA;
    }

    // Re-decode explicitly in the detected non-English script if auto mode Romanized it
    final chosenMeta = languageCatalog[chosenCode];
    if (chosenCode != 'en' &&
        chosenMeta?.whisperCode != null &&
        (_isPureAsciiWords(firstText) || detectedWhisperLang != chosenMeta!.whisperCode)) {
      final refined = transcribeExplicit(samples, langCode: chosenCode);
      if (refined.text.isNotEmpty) {
        return SpeechRecognitionResult(
          text: refined.text,
          detectedLang: chosenCode,
        );
      }
    }

    return SpeechRecognitionResult(
      text: firstText,
      detectedLang: chosenCode,
    );
  }

  Future<void> startHoldRecording() async {
    if (_isHoldRecording) return;
    if (_isListenActive) {
      await stopListenMode();
    }
    final ok = await ensureMicPermission();
    if (!ok) {
      throw Exception('Microphone permission denied');
    }
    _holdSamples.clear();
    _isHoldRecording = true;

    final stream = await _recorder.startStream(
      const RecordConfig(
        encoder: AudioEncoder.pcm16bits,
        sampleRate: 16000,
        numChannels: 1,
        echoCancel: true,
        noiseSuppress: true,
        autoGain: true,
      ),
    );
    _micSub = stream.listen((bytes) {
      if (!_isHoldRecording) return;
      final floats = pcm16ToFloat32(bytes);
      for (final f in floats) {
        _holdSamples.add(f);
      }
    });
  }

  Future<SpeechRecognitionResult> stopHoldRecording({
    required String expectedLang,
  }) async {
    if (!_isHoldRecording) {
      return SpeechRecognitionResult(text: '', detectedLang: expectedLang);
    }
    _isHoldRecording = false;
    await _micSub?.cancel();
    _micSub = null;
    await _recorder.stop();

    final samples = Float32List.fromList(_holdSamples);
    _holdSamples.clear();
    return transcribeExplicit(samples, langCode: expectedLang);
  }

  Future<void> startListenMode({
    required ListenSegmentCallback onSpeechSegment,
  }) async {
    if (_isListenActive) return;
    final ok = await ensureMicPermission();
    if (!ok) {
      throw Exception('Microphone permission denied');
    }
    _vad?.clear();
    _isListenActive = true;

    var handlingSegment = false;
    final stream = await _recorder.startStream(
      const RecordConfig(
        encoder: AudioEncoder.pcm16bits,
        sampleRate: 16000,
        numChannels: 1,
        echoCancel: true,
        noiseSuppress: true,
        autoGain: true,
      ),
    );

    _micSub = stream.listen((bytes) async {
      if (!_isListenActive || _vad == null) return;
      if (_isSpeaking || DateTime.now().isBefore(_echoGuardUntil)) {
        return;
      }

      final floats = pcm16ToFloat32(bytes);
      _vad!.acceptWaveform(floats);

      if (!handlingSegment && !_vad!.isEmpty()) {
        handlingSegment = true;
        try {
          while (_isListenActive && !_vad!.isEmpty()) {
            final seg = _vad!.front();
            _vad!.pop();
            if (hasMeaningfulAudio(seg.samples)) {
              await onSpeechSegment(seg.samples);
            }
          }
        } finally {
          handlingSegment = false;
        }
      }
    });
  }

  Future<void> stopListenMode() async {
    _isListenActive = false;
    await _micSub?.cancel();
    _micSub = null;
    try {
      await _recorder.stop();
    } catch (_) {}
    _vad?.clear();
  }

  Future<void> speak(
    String text, {
    required String langCode,
    required String profileId,
    required double userSpeed,
    bool muted = false,
  }) async {
    final clean = text.trim();
    if (clean.isEmpty || muted) return;
    final meta = languageCatalog[langCode];
    if (meta == null || !meta.hasTts || meta.espeakVoice == null) return;

    final modelName = meta.modelForProfile(profileId);
    if (modelName.isEmpty) return;

    final profile = voiceProfiles[profileId] ?? voiceProfiles['female_1']!;
    final effectiveSpeed =
        (userSpeed * profile.speedFactor).clamp(0.25, 2.2).toDouble();
    final sid = meta.speakerIdForProfile(profileId);

    _ensureTts(modelName);
    final phones = piper.PiperPhonemize.phonemize(
      clean,
      voice: meta.espeakVoice!,
    ).where((s) => s.isNotEmpty).toList();
    if (phones.isEmpty) return;

    final audio = _activeTts!.generateWithConfig(
      text: '',
      config: sherpa.OfflineTtsGenerationConfig(
        sid: sid,
        speed: effectiveSpeed,
        silenceScale: 0.2,
        phonemeCodepoints: phones,
      ),
    );
    if (audio.samples.isEmpty) return;

    final tmpDir = await getTemporaryDirectory();
    _wavCounter = (_wavCounter + 1) % 6;
    final wavPath = '${tmpDir.path}/tts_out_$_wavCounter.wav';
    sherpa.writeWave(
      filename: wavPath,
      samples: audio.samples,
      sampleRate: audio.sampleRate,
    );

    _isSpeaking = true;
    try {
      await _player.stop();
      final done = _player.onPlayerComplete.first.timeout(
        Duration(
          milliseconds:
              ((audio.samples.length / audio.sampleRate) * 1000).round() + 2500,
        ),
        onTimeout: () {},
      );
      await _player.play(DeviceFileSource(wavPath));
      await done;
    } finally {
      _echoGuardUntil = DateTime.now().add(const Duration(milliseconds: 350));
      _isSpeaking = false;
      _vad?.clear();
    }
  }

  Future<void> stopSpeaking() async {
    try {
      await _player.stop();
    } finally {
      _isSpeaking = false;
    }
  }

  void dispose() {
    _micSub?.cancel();
    _recorder.dispose();
    _player.dispose();
    _vad?.free();
    _whisper?.free();
    _activeTts?.free();
  }
}
