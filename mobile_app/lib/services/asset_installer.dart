import 'dart:convert';
import 'dart:io';

import 'package:flutter/services.dart';
import 'package:http/http.dart' as http;
import 'package:path_provider/path_provider.dart';
import 'package:piper_phonemize/piper_phonemize.dart' as piper;

typedef SetupProgressCallback = void Function(
  String label,
  double progress, {
  int downloadedBytes,
  int totalBytes,
});

class ModelPaths {
  const ModelPaths({
    required this.baseDir,
    required this.nllbDir,
    required this.whisperDir,
    required this.vadDir,
    required this.piperDir,
    required this.espeakDir,
    required this.phrasebookPath,
    required this.enabledPacksPath,
    required this.prefsPath,
    required this.accountsPath,
    required this.sessionPath,
  });

  final String baseDir;
  final String nllbDir;
  final String whisperDir;
  final String vadDir;
  final String piperDir;
  final String espeakDir;
  final String phrasebookPath;
  final String enabledPacksPath;
  final String prefsPath;
  final String accountsPath;
  final String sessionPath;
}

class _DownloadItem {
  const _DownloadItem({
    required this.label,
    required this.url,
    required this.destPath,
    required this.approxBytes,
  });

  final String label;
  final String url;
  final String destPath;
  final int approxBytes;
}

class AssetInstaller {
  static const MethodChannel _channel = MethodChannel(
    'com.vyomweb.offline_translator/assets',
  );

  static const List<String> _bundledAssets = [
    'models/nllb/nllb_tok.bin',
    'models/vad/silero_vad.onnx',
    'data/tourism_phrasebook.json',
  ];

  static Future<ModelPaths> prepareBaseDirs(
    SetupProgressCallback? onProgress,
  ) async {
    final supportDir = await getApplicationSupportDirectory();
    final root = '${supportDir.path}/offline_translator';

    onProgress?.call('ऑफ़लाइन डिक्शनरी तैयार हो रही है...', 0.05);
    final espeakDir = await piper.extractEspeakNgData();

    for (final rel in _bundledAssets) {
      final destPath = '$root/$rel';
      final file = File(destPath);
      if (!file.existsSync() || file.lengthSync() == 0) {
        await file.parent.create(recursive: true);
        if (Platform.isAndroid) {
          await _channel.invokeMethod<int>('copyAssetToFile', {
            'assetPath': 'assets/$rel',
            'destPath': destPath,
          });
        } else {
          final data = await rootBundle.load('assets/$rel');
          await file.writeAsBytes(
            data.buffer.asUint8List(data.offsetInBytes, data.lengthInBytes),
            flush: true,
          );
        }
      }
    }

    await Directory('$root/models/piper').create(recursive: true);
    await Directory('$root/models/nllb').create(recursive: true);
    await Directory('$root/models/whisper').create(recursive: true);

    final accountsPath = '$root/accounts.json';
    final sessionPath = '$root/session.json';
    // Ensure a clean zero-preinstalled-languages state on fresh installs or
    // upgrades from pre-auth builds where no account store exists yet.
    if (!File(accountsPath).existsSync() && !File(sessionPath).existsSync()) {
      final piperDir = Directory('$root/models/piper');
      if (piperDir.existsSync()) {
        for (final ent in piperDir.listSync()) {
          if (ent is File) ent.deleteSync();
        }
      }
      final enabledFile = File('$root/enabled_packs.json');
      if (enabledFile.existsSync()) enabledFile.deleteSync();
    }

    return ModelPaths(
      baseDir: root,
      nllbDir: '$root/models/nllb',
      whisperDir: '$root/models/whisper',
      vadDir: '$root/models/vad',
      piperDir: '$root/models/piper',
      espeakDir: espeakDir,
      phrasebookPath: '$root/data/tourism_phrasebook.json',
      enabledPacksPath: '$root/enabled_packs.json',
      prefsPath: '$root/user_prefs.json',
      accountsPath: accountsPath,
      sessionPath: sessionPath,
    );
  }

  static List<_DownloadItem> _sharedEngineManifest(ModelPaths p) {
    const nllbBase =
        'https://huggingface.co/boat1603/nllb-200-distilled-600M-mobile/resolve/main';
    const whisperBase =
        'https://huggingface.co/csukuangfj/sherpa-onnx-whisper-small/resolve/main';

    return [
      _DownloadItem(
        label: 'NLLB Encoder Graph',
        url: '$nllbBase/encoder.onnx',
        destPath: '${p.nllbDir}/encoder.onnx',
        approxBytes: 4590467,
      ),
      _DownloadItem(
        label: 'NLLB Encoder Weights',
        url: '$nllbBase/encoder.bin',
        destPath: '${p.nllbDir}/encoder.bin',
        approxBytes: 155353088,
      ),
      _DownloadItem(
        label: 'NLLB Decoder Graph',
        url: '$nllbBase/decoder.onnx',
        destPath: '${p.nllbDir}/decoder.onnx',
        approxBytes: 10115640,
      ),
      _DownloadItem(
        label: 'NLLB Decoder Weights',
        url: '$nllbBase/decoder.bin',
        destPath: '${p.nllbDir}/decoder.bin',
        approxBytes: 208437248,
      ),
      _DownloadItem(
        label: 'NLLB Vocabulary Table',
        url: '$nllbBase/shared.bin',
        destPath: '${p.nllbDir}/shared.bin',
        approxBytes: 262354944,
      ),
      _DownloadItem(
        label: 'Whisper Speech Tokens',
        url: '$whisperBase/small-tokens.txt',
        destPath: '${p.whisperDir}/small-tokens.txt',
        approxBytes: 816730,
      ),
      _DownloadItem(
        label: 'Whisper Speech Encoder',
        url: '$whisperBase/small-encoder.int8.onnx',
        destPath: '${p.whisperDir}/small-encoder.int8.onnx',
        approxBytes: 112442483,
      ),
      _DownloadItem(
        label: 'Whisper Speech Decoder',
        url: '$whisperBase/small-decoder.int8.onnx',
        destPath: '${p.whisperDir}/small-decoder.int8.onnx',
        approxBytes: 262226114,
      ),
    ];
  }

  static int sharedEngineApproxBytes(ModelPaths paths) {
    return _sharedEngineManifest(paths).fold<int>(0, (s, e) => s + e.approxBytes);
  }

  static bool isSharedEngineReady(ModelPaths paths) {
    for (final item in _sharedEngineManifest(paths)) {
      final f = File(item.destPath);
      if (!f.existsSync() || f.lengthSync() < 1024) return false;
    }
    return true;
  }

  /// Streams [url] directly to [destPath] via `.part` with HTTP Range resume
  /// support and optional ONNX protobuf [trailerBytes] appended before rename.
  static Future<void> downloadResumableFile({
    required http.Client client,
    required String url,
    required String destPath,
    required int expectedBytes,
    Uint8List? trailerBytes,
    void Function(int currentBytes, int totalBytes)? onChunk,
  }) async {
    final destFile = File(destPath);
    if (destFile.existsSync() && destFile.lengthSync() > 1024) {
      onChunk?.call(expectedBytes, expectedBytes);
      return;
    }

    await destFile.parent.create(recursive: true);
    final partFile = File('$destPath.part');
    final existingBytes = partFile.existsSync() ? partFile.lengthSync() : 0;

    final req = http.Request('GET', Uri.parse(url))
      ..headers['User-Agent'] = 'OfflineTranslator/1.0';
    if (existingBytes > 0) {
      req.headers['Range'] = 'bytes=$existingBytes-';
    }

    final resp = await client.send(req).timeout(const Duration(seconds: 60));
    if (resp.statusCode != 200 && resp.statusCode != 206) {
      if (resp.statusCode == 416 && partFile.existsSync()) {
        partFile.deleteSync();
      }
      throw Exception('HTTP ${resp.statusCode} while downloading $url');
    }

    final isResume = resp.statusCode == 206 && existingBytes > 0;
    var received = isResume ? existingBytes : 0;
    final total = isResume
        ? existingBytes + (resp.contentLength ?? (expectedBytes - existingBytes))
        : (resp.contentLength ?? expectedBytes);

    final sink = partFile.openWrite(
      mode: isResume ? FileMode.append : FileMode.write,
    );
    try {
      await for (final chunk in resp.stream) {
        sink.add(chunk);
        received += chunk.length;
        onChunk?.call(received, total > 0 ? total : expectedBytes);
      }
      if (trailerBytes != null && trailerBytes.isNotEmpty) {
        sink.add(trailerBytes);
      }
      await sink.flush();
    } finally {
      await sink.close();
    }

    if (destFile.existsSync()) destFile.deleteSync();
    await partFile.rename(destFile.path);
  }

  static Future<void> downloadSharedEngine(
    ModelPaths paths, {
    SetupProgressCallback? onProgress,
  }) async {
    final items = _sharedEngineManifest(paths);
    final totalBytes = items.fold<int>(0, (s, e) => s + e.approxBytes);
    var completedBefore = 0;

    final client = http.Client();
    try {
      for (var i = 0; i < items.length; i++) {
        final item = items[i];
        await downloadResumableFile(
          client: client,
          url: item.url,
          destPath: item.destPath,
          expectedBytes: item.approxBytes,
          onChunk: (cur, tot) {
            final done = completedBefore + cur.clamp(0, item.approxBytes);
            onProgress?.call(
              '${item.label} (${i + 1}/${items.length})',
              (done / totalBytes).clamp(0.0, 1.0),
              downloadedBytes: done,
              totalBytes: totalBytes,
            );
          },
        );
        completedBefore += item.approxBytes;
      }
    } finally {
      client.close();
    }
  }

  static Future<Map<String, dynamic>> loadPrefs(String path) async {
    final f = File(path);
    if (!f.existsSync()) return {};
    try {
      return jsonDecode(await f.readAsString()) as Map<String, dynamic>;
    } catch (_) {
      return {};
    }
  }

  static Future<void> savePrefs(String path, Map<String, dynamic> prefs) async {
    final tmp = File('$path.tmp');
    await tmp.writeAsString(jsonEncode(prefs), flush: true);
    await tmp.rename(path);
  }
}
