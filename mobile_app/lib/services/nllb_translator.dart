import 'dart:async';
import 'dart:convert';
import 'dart:ffi';
import 'dart:io';
import 'dart:isolate';

import 'package:ffi/ffi.dart';

import '../config/languages.dart';
import 'nllb_tokenizer.dart';

typedef _NllbCreateNative = Pointer<Void> Function(
  Pointer<Utf8> modelDir,
  Int32 numThreads,
  Pointer<Utf8> errBuf,
  Int32 errLen,
);
typedef _NllbCreateDart = Pointer<Void> Function(
  Pointer<Utf8> modelDir,
  int numThreads,
  Pointer<Utf8> errBuf,
  int errLen,
);

typedef _NllbTranslateNative = Int32 Function(
  Pointer<Void> handle,
  Pointer<Int64> inputIds,
  Int32 inputLen,
  Int64 tgtLangId,
  Int32 maxLen,
  Pointer<Int64> outIds,
  Pointer<Int32> outLen,
  Pointer<Utf8> errBuf,
  Int32 errLen,
);
typedef _NllbTranslateDart = int Function(
  Pointer<Void> handle,
  Pointer<Int64> inputIds,
  int inputLen,
  int tgtLangId,
  int maxLen,
  Pointer<Int64> outIds,
  Pointer<Int32> outLen,
  Pointer<Utf8> errBuf,
  int errLen,
);

typedef _NllbDestroyNative = Void Function(Pointer<Void> handle);
typedef _NllbDestroyDart = void Function(Pointer<Void> handle);

class TranslationResult {
  const TranslationResult({
    required this.translatedText,
    required this.elapsedMs,
    required this.backend,
  });

  final String translatedText;
  final int elapsedMs;
  final String backend;
}

class NllbTranslator {
  NllbTranslator({
    required this.nllbDir,
    required this.phrasebookPath,
  });

  final String nllbDir;
  final String phrasebookPath;

  SendPort? _workerPort;
  Isolate? _isolate;
  bool _ready = false;
  int _nextReqId = 1;
  final Map<int, Completer<TranslationResult>> _pending = {};
  final List<TourismPhrase> _phrases = [];

  bool get isReady => _ready;
  List<TourismPhrase> get phrases => List.unmodifiable(_phrases);

  Future<void> init() async {
    if (_ready) return;
    await _loadPhrasebook();

    final initPort = ReceivePort();
    final eventsPort = ReceivePort();

    eventsPort.listen((msg) {
      if (msg is Map<String, dynamic>) {
        final id = msg['id'] as int?;
        if (id == null) return;
        final completer = _pending.remove(id);
        if (completer == null) return;
        final err = msg['error'] as String?;
        if (err != null) {
          completer.completeError(Exception(err));
        } else {
          completer.complete(
            TranslationResult(
              translatedText: msg['text'] as String? ?? '',
              elapsedMs: msg['ms'] as int? ?? 0,
              backend: 'NLLB-200 Mobile INT8',
            ),
          );
        }
      }
    });

    _isolate = await Isolate.spawn(_workerMain, {
      'replyInit': initPort.sendPort,
      'replyEvents': eventsPort.sendPort,
      'nllbDir': nllbDir,
    });

    final initResult = await initPort.first as Map<String, dynamic>;
    initPort.close();
    if (initResult['error'] != null) {
      throw Exception('NLLB Engine Init Failed: ${initResult['error']}');
    }
    _workerPort = initResult['port'] as SendPort;
    _ready = true;
  }

  Future<void> _loadPhrasebook() async {
    _phrases.clear();
    final f = File(phrasebookPath);
    if (!f.existsSync()) return;
    try {
      final raw = jsonDecode(await f.readAsString()) as Map<String, dynamic>;
      final list = (raw['phrases'] as List<dynamic>?) ?? const [];
      for (final item in list) {
        if (item is! Map<String, dynamic>) continue;
        final map = <String, String>{};
        for (final e in item.entries) {
          if (e.key != 'id' && e.key != 'category' && e.value is String) {
            map[e.key] = e.value as String;
          }
        }
        _phrases.add(
          TourismPhrase(
            id: item['id']?.toString() ?? '',
            category: item['category']?.toString() ?? 'general',
            translations: map,
          ),
        );
      }
    } catch (_) {}
  }

  String _normKey(String text) {
    return text
        .trim()
        .toLowerCase()
        .replaceAll(RegExp(r'[।\.!?,\-\u2014\u2013¿¡"\x27]+'), '')
        .replaceAll(RegExp(r'\s+'), ' ');
  }

  String? _lookupPhrasebook(String text, String srcCode, String tgtCode) {
    final norm = _normKey(text);
    if (norm.isEmpty) return null;
    for (final p in _phrases) {
      final srcText = p.translations[srcCode];
      final tgtText = p.translations[tgtCode];
      if (srcText != null && tgtText != null && _normKey(srcText) == norm) {
        return tgtText;
      }
    }
    return null;
  }

  List<String> _splitSentences(String text) {
    final trimmed = text.trim();
    if (trimmed.length <= 180) return [trimmed];
    final parts = trimmed
        .split(RegExp(r'(?<=[.!?।])\s+'))
        .where((s) => s.trim().isNotEmpty)
        .toList();
    return parts.isEmpty ? [trimmed] : parts;
  }

  Future<TranslationResult> translate(
    String text, {
    required String srcCode,
    required String tgtCode,
  }) async {
    final clean = text.trim();
    if (clean.isEmpty) {
      return const TranslationResult(
        translatedText: '',
        elapsedMs: 0,
        backend: 'None',
      );
    }
    if (srcCode == tgtCode) {
      return TranslationResult(
        translatedText: clean,
        elapsedMs: 0,
        backend: 'Identity',
      );
    }

    final hit = _lookupPhrasebook(clean, srcCode, tgtCode);
    if (hit != null) {
      return TranslationResult(
        translatedText: hit,
        elapsedMs: 0,
        backend: 'Phrasebook Fast-Path',
      );
    }

    if (!_ready || _workerPort == null) {
      throw StateError('Translation engine is not initialized yet.');
    }

    final srcMeta = languageCatalog[srcCode];
    final tgtMeta = languageCatalog[tgtCode];
    if (srcMeta == null || tgtMeta == null) {
      throw ArgumentError('Unsupported language pair: $srcCode -> $tgtCode');
    }

    final sw = Stopwatch()..start();
    final sentences = _splitSentences(clean);
    final translatedParts = <String>[];
    for (final s in sentences) {
      final reqId = _nextReqId++;
      final c = Completer<TranslationResult>();
      _pending[reqId] = c;
      _workerPort!.send({
        'id': reqId,
        'text': s,
        'srcNllb': srcMeta.nllbCode,
        'tgtNllb': tgtMeta.nllbCode,
      });
      final res = await c.future;
      if (res.translatedText.isNotEmpty) {
        translatedParts.add(res.translatedText);
      }
    }
    sw.stop();

    return TranslationResult(
      translatedText: translatedParts.join(' ').trim(),
      elapsedMs: sw.elapsedMilliseconds,
      backend: 'NLLB-200 Mobile INT8',
    );
  }

  void dispose() {
    _workerPort?.send({'cmd': 'shutdown'});
    _isolate?.kill(priority: Isolate.immediate);
    _isolate = null;
    _workerPort = null;
    _ready = false;
  }

  static void _workerMain(Map<String, dynamic> initArgs) {
    final replyInit = initArgs['replyInit'] as SendPort;
    final replyEvents = initArgs['replyEvents'] as SendPort;
    final nllbDir = initArgs['nllbDir'] as String;

    final cmdPort = ReceivePort();
    DynamicLibrary? lib;
    Pointer<Void>? handle;
    NllbTokenizer? tok;
    _NllbTranslateDart? fnTranslate;
    _NllbDestroyDart? fnDestroy;

    try {
      final tokBytes = File('$nllbDir/nllb_tok.bin').readAsBytesSync();
      tok = NllbTokenizer.fromBytes(tokBytes);

      lib = DynamicLibrary.open('libnllb_ort.so');
      final fnCreate = lib
          .lookup<NativeFunction<_NllbCreateNative>>('nllb_create')
          .asFunction<_NllbCreateDart>();
      fnTranslate = lib
          .lookup<NativeFunction<_NllbTranslateNative>>('nllb_translate')
          .asFunction<_NllbTranslateDart>();
      fnDestroy = lib
          .lookup<NativeFunction<_NllbDestroyNative>>('nllb_destroy')
          .asFunction<_NllbDestroyDart>();

      final dirPtr = nllbDir.toNativeUtf8();
      final errPtr = calloc<Uint8>(512).cast<Utf8>();
      try {
        handle = fnCreate(dirPtr, 4, errPtr, 512);
        if (handle == nullptr) {
          throw Exception(errPtr.toDartString());
        }
      } finally {
        calloc.free(dirPtr);
        calloc.free(errPtr);
      }

      replyInit.send({'port': cmdPort.sendPort});
    } catch (e) {
      replyInit.send({'error': e.toString()});
      cmdPort.close();
      return;
    }

    cmdPort.listen((msg) {
      if (msg is! Map<String, dynamic>) return;
      if (msg['cmd'] == 'shutdown') {
        final h = handle;
        if (h != null && h != nullptr && fnDestroy != null) {
          fnDestroy(h);
          handle = nullptr;
        }
        cmdPort.close();
        return;
      }

      final id = msg['id'] as int;
      final text = msg['text'] as String;
      final srcNllb = msg['srcNllb'] as String;
      final tgtNllb = msg['tgtNllb'] as String;

      final sw = Stopwatch()..start();
      try {
        final inputIds = tok!.encode(text, srcNllb);
        final tgtLangId = tok.langTokenId(tgtNllb);
        const maxOut = 96;

        final inPtr = calloc<Int64>(inputIds.length);
        final outPtr = calloc<Int64>(maxOut);
        final outLenPtr = calloc<Int32>(1);
        final errPtr = calloc<Uint8>(512).cast<Utf8>();

        try {
          inPtr.asTypedList(inputIds.length).setAll(0, inputIds);
          final rc = fnTranslate!(
            handle!,
            inPtr,
            inputIds.length,
            tgtLangId,
            maxOut,
            outPtr,
            outLenPtr,
            errPtr,
            512,
          );
          if (rc != 0) {
            throw Exception(errPtr.toDartString());
          }
          final outLen = outLenPtr.value;
          final outIds = outPtr.asTypedList(outLen).toList();
          final decoded = tok.decode(outIds);
          sw.stop();
          replyEvents.send({
            'id': id,
            'text': decoded,
            'ms': sw.elapsedMilliseconds,
          });
        } finally {
          calloc.free(inPtr);
          calloc.free(outPtr);
          calloc.free(outLenPtr);
          calloc.free(errPtr);
        }
      } catch (e) {
        replyEvents.send({
          'id': id,
          'error': e.toString(),
        });
      }
    });
  }
}
