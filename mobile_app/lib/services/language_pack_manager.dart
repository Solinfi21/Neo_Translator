import 'dart:convert';
import 'dart:io';

import 'package:http/http.dart' as http;

import '../config/languages.dart';
import 'asset_installer.dart';
import 'onnx_metadata_patcher.dart';

class LanguagePackStatus {
  const LanguagePackStatus({
    required this.meta,
    required this.installed,
  });

  final LanguageMeta meta;
  final bool installed;
}

class LanguagePackManager {
  LanguagePackManager({
    required this.piperDir,
    required this.enabledPacksPath,
  });

  final String piperDir;
  final String enabledPacksPath;

  Set<String> _readEnabledPacks() {
    final f = File(enabledPacksPath);
    if (!f.existsSync()) return {};
    try {
      return (jsonDecode(f.readAsStringSync()) as List<dynamic>)
          .map((e) => e.toString())
          .where(languageCatalog.containsKey)
          .toSet();
    } catch (_) {
      return {};
    }
  }

  void _writeEnabledPacks(Set<String> codes) {
    final f = File(enabledPacksPath);
    f.parent.createSync(recursive: true);
    final tmp = File('$enabledPacksPath.tmp');
    tmp.writeAsStringSync(jsonEncode(codes.toList()..sort()), flush: true);
    tmp.renameSync(enabledPacksPath);
  }

  bool isInstalled(String code) {
    final meta = languageCatalog[code];
    if (meta == null) return false;
    if (meta.voices.isEmpty) {
      return _readEnabledPacks().contains(code);
    }
    for (final v in meta.voices) {
      final onnx = File('$piperDir/${v.modelName}.onnx');
      final tokens = File('$piperDir/${v.modelName}.tokens.txt');
      if (!onnx.existsSync() ||
          onnx.lengthSync() < 1024 ||
          !tokens.existsSync() ||
          tokens.lengthSync() < 10) {
        return false;
      }
    }
    return true;
  }

  List<LanguagePackStatus> listCatalog() {
    return languageCatalog.values
        .map((m) => LanguagePackStatus(meta: m, installed: isInstalled(m.code)))
        .toList();
  }

  List<LanguageMeta> getInstalledLanguages() {
    return listCatalog()
        .where((s) => s.installed)
        .map((s) => s.meta)
        .toList();
  }

  Future<void> install(
    String code, {
    void Function(double progress, String status, int doneBytes, int totalBytes)?
        onProgress,
  }) async {
    final meta = languageCatalog[code];
    if (meta == null) {
      throw ArgumentError('Unsupported language: $code');
    }
    if (isInstalled(code)) return;

    if (meta.voices.isEmpty) {
      onProgress?.call(0.5, '${meta.hindiName} पैक सक्रिय हो रहा है...', 0, 1);
      final enabled = _readEnabledPacks()..add(code);
      _writeEnabledPacks(enabled);
      onProgress?.call(1.0, 'तैयार!', 1, 1);
      return;
    }

    final totalBytes = meta.voices.fold<int>(0, (s, v) => s + v.approxBytes);
    var completedBefore = 0;
    final client = http.Client();

    try {
      for (var i = 0; i < meta.voices.length; i++) {
        final v = meta.voices[i];
        final onnxPath = '$piperDir/${v.modelName}.onnx';
        final tokensPath = '$piperDir/${v.modelName}.tokens.txt';
        final cfgPath = '$piperDir/${v.modelName}.onnx.json';

        if (File(onnxPath).existsSync() &&
            File(onnxPath).lengthSync() > 1024 &&
            File(tokensPath).existsSync() &&
            File(tokensPath).lengthSync() > 10) {
          completedBefore += v.approxBytes;
          continue;
        }

        final onnxUrl = '$piperVoicesBaseUrl${v.repoPath}';
        final jsonUrl = '$onnxUrl.json';

        onProgress?.call(
          (completedBefore / totalBytes).clamp(0.0, 1.0),
          '${meta.hindiName} कॉन्फ़िगरेशन (${i + 1}/${meta.voices.length})...',
          completedBefore,
          totalBytes,
        );

        final jr = await client
            .get(Uri.parse(jsonUrl),
                headers: {'User-Agent': 'OfflineTranslator/1.0'})
            .timeout(const Duration(seconds: 30));
        if (jr.statusCode != 200) {
          throw Exception(
            '${meta.hindiName} कॉन्फ़िगरेशन डाउनलोड विफल (HTTP ${jr.statusCode})',
          );
        }
        final piperJson = jsonDecode(jr.body) as Map<String, dynamic>;
        final trailer = OnnxMetadataPatcher.buildPiperMetadataTrailer(
          piperJson,
          meta.name,
        );

        await AssetInstaller.downloadResumableFile(
          client: client,
          url: onnxUrl,
          destPath: onnxPath,
          expectedBytes: v.approxBytes,
          trailerBytes: trailer,
          onChunk: (cur, tot) {
            final done = completedBefore + cur.clamp(0, v.approxBytes);
            onProgress?.call(
              (done / totalBytes).clamp(0.0, 1.0),
              '${meta.hindiName} आवाज़ ${i + 1}/${meta.voices.length}...',
              done,
              totalBytes,
            );
          },
        );

        final tokens = OnnxMetadataPatcher.generateTokensTxt(piperJson);
        await File(tokensPath).writeAsString(tokens, flush: true);
        await File(cfgPath).writeAsString(jr.body, flush: true);
        completedBefore += v.approxBytes;
      }

      onProgress?.call(1.0, '${meta.hindiName} इंस्टॉल हो गई!', totalBytes, totalBytes);
    } finally {
      client.close();
    }
  }

  void uninstall(String code) {
    final meta = languageCatalog[code];
    if (meta == null) throw ArgumentError('Unsupported language: $code');

    for (final v in meta.voices) {
      for (final suffix in ['.onnx', '.tokens.txt', '.onnx.json', '.onnx.part']) {
        final f = File('$piperDir/${v.modelName}$suffix');
        if (f.existsSync()) f.deleteSync();
      }
    }
    final enabled = _readEnabledPacks();
    if (enabled.remove(code)) {
      _writeEnabledPacks(enabled);
    }
  }
}
